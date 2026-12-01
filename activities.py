# The ACTIVITIES: the steps that do real work. Meko holds the memory (open,
# recall, save conversation, save lesson), an LLM diagnoses (llm.py), and
# apply_fix stays simulated on purpose.
import asyncio
import os
from dataclasses import dataclass

from temporalio import activity

import llm
import meko

# The Meko datapack this agent reads and writes (see README, "Set up Meko").
DATAPACK_ID = os.environ.get("MEKO_DATAPACK_ID", "")
# Every Meko read/write is tagged with this, so the demo's memories stay together.
AGENT_ID = "temporal-incident-agent"


@dataclass
class Alert:
    id: str        # e.g. "INC-1"
    service: str   # e.g. "checkout-api"
    summary: str   # e.g. "p99 latency above 2s"


def _common(conversation_id: str) -> dict:
    return {"datapack_id": DATAPACK_ID, "agent_id": AGENT_ID, "conversation_id": conversation_id}


def _texts(found: object) -> list[str]:
    """Pull the readable text out of a Meko search answer, whatever its shape."""
    out: list[str] = []
    if isinstance(found, dict):
        for k, v in found.items():
            if k in ("memory", "text", "content") and isinstance(v, str):
                out.append(v)
            else:
                out.extend(_texts(v))
    elif isinstance(found, list):
        for v in found:
            out.extend(_texts(v))
    return out


@activity.defn
async def open_conversation(alert: Alert) -> str:
    # session_id = the workflow ID, so a retry of this step reuses the same
    # conversation instead of creating a second one.
    session = activity.info().workflow_id
    print(f"[step 0] open_conversation: creating Meko conversation for {alert.id}")
    created = await meko.call("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": AGENT_ID,
        "title": f"{alert.id}: {alert.service} {alert.summary}", "session_id": session,
    })
    conv_id = created.get("id") or created.get("conversation_id") if isinstance(created, dict) else None
    if not conv_id:
        raise RuntimeError(f"conversation_create gave no id: {created}")
    print(f"[step 0] open_conversation: conversation {conv_id}")
    return conv_id


@activity.defn
async def recall_context(alert: Alert, conversation_id: str) -> str:
    query = f"{alert.service}: {alert.summary}. What caused it before and what fixed it?"
    print(f"[step 1] recall_context: asking Meko: {query}")
    found = await meko.call("context_search", {**_common(conversation_id), "query": query})
    # Meko searches several places, so the same text can come back twice.
    texts = list(dict.fromkeys(_texts(found)))
    if not texts:
        print("[step 1] recall_context: Meko found nothing")
        return "no past incidents found"
    print(f"[step 1] recall_context: Meko found {len(texts)} item(s):")
    for t in texts[:5]:
        print(f"           - {t[:150]}")
    return "\n".join(texts[:5])


@activity.defn
async def diagnose(alert: Alert, context: str) -> str:
    # The one LLM call. Temporal stores its answer once this activity finishes,
    # so a crash later in the incident never calls the LLM again.
    print(f"[step 2] diagnose: asking the LLM ({llm.provider()}) about '{alert.summary}'")
    fix = await llm.diagnose(alert.service, alert.summary, context)
    print(f"[step 2] diagnose: {fix}")
    return fix


@activity.defn
async def apply_fix(alert: Alert, fix: str) -> str:
    print(f"[step 4] apply_fix: applying '{fix}' (simulated, takes 10 seconds)")
    await asyncio.sleep(10)
    print("[step 4] apply_fix: done")
    return "latency back to normal"


@activity.defn
async def save_conversation(
    alert: Alert, conversation_id: str, fix: str, outcome: str, approver: str
) -> None:
    print(f"[step 5] save_conversation: logging {alert.id} to Meko")
    await meko.call("conversation_add_message", {
        **_common(conversation_id),
        "input": f"ALERT {alert.id} on {alert.service}: {alert.summary}",
        "output": f"Diagnosis and fix: {fix}. Approved by {approver}. Outcome: {outcome}.",
        # seed makes the message ID fixed, so a retry doesn't add it twice.
        "seed": f"{activity.info().workflow_id}:turn-1",
    })
    print("[step 5] save_conversation: saved")


def _clean(fix: str) -> str:
    """The fix without the LLM's label, e.g. 'Redis connection pool ...'."""
    return fix.removeprefix(llm.SEEN_BEFORE).removeprefix(llm.NEW)


@activity.defn
async def save_lesson(alert: Alert, conversation_id: str, fix: str, context: str) -> None:
    # Meko does not merge near-duplicate memories, so only save a lesson that
    # step 1 didn't already find. The conversation (step 5) still records
    # that this incident happened.
    cause = _clean(fix).rstrip(". ")
    # The LLM says when a past incident matched; its wording varies, so trust
    # that label rather than comparing text against what step 1 recalled.
    if fix.startswith(llm.SEEN_BEFORE) or any(
        "That fix resolved it" in line and cause in line for line in context.splitlines()
    ):
        print("[step 6] save_lesson: lesson already known, not saving again")
        return
    lesson = (
        f"Incident {alert.id} on {alert.service} ({alert.summary}) was caused by: "
        f"{cause}. That fix resolved it."
    )
    print(f"[step 6] save_lesson: remembering: {lesson}")
    await meko.call("memory_add", {**_common(conversation_id), "text": lesson})
    print("[step 6] save_lesson: saved")
