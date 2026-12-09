"""Workflow-side helpers: each runs one Meko activity with sensible defaults.

Safe to import in workflow code. They hold no state and only call
``workflow.execute_activity``, so workflows stay deterministic. Any keyword
argument of ``execute_activity`` (timeouts, retry_policy, task_queue) overrides
the defaults."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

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

DEFAULTS: dict[str, Any] = {
    "start_to_close_timeout": timedelta(seconds=60),
    "retry_policy": RetryPolicy(maximum_attempts=5, maximum_interval=timedelta(seconds=30)),
}


def _opts(overrides: dict[str, Any]) -> dict[str, Any]:
    return {**DEFAULTS, **overrides}


async def open_conversation(title: str, *, session_id: str | None = None, **opts: Any) -> str:
    return await workflow.execute_activity(
        OPEN_CONVERSATION, OpenConversationInput(title, session_id), result_type=str, **_opts(opts)
    )


async def recall(query: str, *, conversation_id: str | None = None, limit: int = 5, **opts: Any) -> list[str]:
    return await workflow.execute_activity(
        RECALL, RecallInput(query, conversation_id, limit), result_type=list[str], **_opts(opts)
    )


async def add_turn(conversation_id: str, *, input: str, output: str, seed: str | None = None, **opts: Any) -> None:
    await workflow.execute_activity(
        ADD_TURN, AddTurnInput(conversation_id, input, output, seed), **_opts(opts)
    )


async def remember(text: str, *, conversation_id: str | None = None, skip_if_known: bool = True, **opts: Any) -> bool:
    return await workflow.execute_activity(
        REMEMBER, RememberInput(text, conversation_id, skip_if_known), result_type=bool, **_opts(opts)
    )
