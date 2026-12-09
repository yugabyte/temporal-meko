"""The four Meko activities. Each is safe under Temporal's retries by default."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from temporalio import activity

from .types import (
    ADD_TURN,
    OPEN_CONVERSATION,
    RECALL,
    REMEMBER,
    AddTurnInput,
    OpenConversationInput,
    RecallInput,
    RememberInput,
)

Caller = Callable[[str, dict[str, Any]], Awaitable[Any]]


def texts(found: Any) -> list[str]:
    """The readable text in a Meko answer, whatever its shape, in order and
    without duplicates (context_search can return one text from several places)."""
    out: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("memory", "text", "content") and isinstance(v, str):
                    out.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(found)
    return list(dict.fromkeys(out))


def _normalise(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(". ")


class MekoActivities:
    """Activities bound to one datapack and agent. Settings live on the instance,
    not in globals, so one worker process can serve several datapacks."""

    def __init__(self, call: Caller, datapack_id: str, agent_id: str) -> None:
        if not datapack_id:
            raise ValueError("datapack_id is required: copy it from https://cloud.mekodata.ai")
        if not agent_id:
            raise ValueError("agent_id is required: it records which agent wrote each memory and conversation")
        self._call = call
        self.datapack_id = datapack_id
        self.agent_id = agent_id

    def _scope(self, conversation_id: str | None) -> dict[str, Any]:
        args: dict[str, Any] = {"datapack_id": self.datapack_id, "agent_id": self.agent_id}
        if conversation_id:
            args["conversation_id"] = conversation_id
        return args

    @activity.defn(name=OPEN_CONVERSATION)
    async def open_conversation(self, req: OpenConversationInput) -> str:
        created = await self._call("conversation_create", {
            **self._scope(None),
            "title": req.title,
            "session_id": req.session_id or activity.info().workflow_id,
        })
        conv_id = None
        if isinstance(created, dict):
            conv_id = created.get("id") or created.get("conversation_id")
        if not conv_id:
            raise RuntimeError(f"Meko conversation_create returned no id: {created!r}")
        return str(conv_id)

    @activity.defn(name=RECALL)
    async def recall(self, req: RecallInput) -> list[str]:
        found = await self._call("context_search", {**self._scope(req.conversation_id), "query": req.query})
        return texts(found)[: max(req.limit, 0)]

    @activity.defn(name=ADD_TURN)
    async def add_turn(self, req: AddTurnInput) -> None:
        info = activity.info()
        await self._call("conversation_add_message", {
            **self._scope(req.conversation_id),
            "input": req.input,
            "output": req.output,
            "seed": req.seed or f"{info.workflow_id}:{info.activity_id}",
        })

    @activity.defn(name=REMEMBER)
    async def remember(self, req: RememberInput) -> bool:
        if req.skip_if_known:
            found = await self._call("memory_search", {**self._scope(req.conversation_id), "query": req.text})
            wanted = _normalise(req.text)
            if any(_normalise(t) == wanted for t in texts(found)):
                return False
        await self._call("memory_add", {**self._scope(req.conversation_id), "text": req.text})
        return True

    def all(self) -> list[Callable[..., Any]]:
        return [self.open_conversation, self.recall, self.add_turn, self.remember]
