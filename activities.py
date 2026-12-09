# The ACTIVITIES: the steps that do real work. Meko holds the memory (open,
# recall, save conversation, save lesson), an LLM diagnoses (llm.py), and
# apply_fix stays simulated on purpose.
import asyncio
import os
from dataclasses import dataclass

from temporalio import activity

from temporal_meko.activities import MekoActivities
from temporal_meko.client import MekoClient, resolve_api_key
from temporal_meko.types import AddTurnInput, OpenConversationInput, RecallInput, RememberInput

import llm

# The Meko datapack this agent reads and writes (see README, "Set up Meko").
DATAPACK_ID = os.environ.get("MEKO_DATAPACK_ID", "")
# Labels which agent wrote each Meko record. It doesn't filter recall, which searches
# every agent under the same API key.
AGENT_ID = "temporal-incident-agent"


@dataclass
class Alert:
    id: str        # e.g. "INC-1"
    service: str   # e.g. "checkout-api"
    summary: str   # e.g. "p99 latency above 2s"


_meko: MekoActivities | None = None


def meko() -> MekoActivities:
    """The temporal-meko activities for this demo's datapack and agent. The Meko
    steps below call them directly, so the steps keep their names and output."""
    global _meko
    if _meko is None:
        client = MekoClient(resolve_api_key(None))
        _meko = MekoActivities(client.call, DATAPACK_ID, AGENT_ID)
    return _meko


@activity.defn
async def open_conversation(alert: Alert) -> str:
    # temporal-meko keys the conversation to the workflow ID, so a retry of this
    # step reuses the same conversation instead of creating a second one.
    print(f"[step 0] open_conversation: creating Meko conversation for {alert.id}")
    conv_id = await meko().open_conversation(
        OpenConversationInput(title=f"{alert.id}: {alert.service} {alert.summary}")
    )
    print(f"[step 0] open_conversation: conversation {conv_id}")
    return conv_id


@activity.defn
async def recall_context(alert: Alert, conversation_id: str) -> str:
    query = f"{alert.service}: {alert.summary}. What caused it before and what fixed it?"
    print(f"[step 1] recall_context: asking Meko: {query}")
    # Duplicates removed: Meko searches several places, so one text can come back twice.
    found = await meko().recall(RecallInput(query=query, conversation_id=conversation_id, limit=5))
    if not found:
        print("[step 1] recall_context: Meko found nothing")
        return "no past incidents found"
    print(f"[step 1] recall_context: Meko found {len(found)} item(s):")
    for t in found:
        print(f"           - {t[:150]}")
    return "\n".join(found)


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
    await meko().add_turn(AddTurnInput(
        conversation_id=conversation_id,
        input=f"ALERT {alert.id} on {alert.service}: {alert.summary}",
        output=f"Diagnosis and fix: {fix}. Approved by {approver}. Outcome: {outcome}.",
        # A fixed seed, so a retry doesn't add the message twice. Kept as the
        # demo's original value so earlier runs' messages stay deduplicated.
        seed=f"{activity.info().workflow_id}:turn-1",
    ))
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
    if not await meko().remember(RememberInput(text=lesson, conversation_id=conversation_id)):
        print("[step 6] save_lesson: lesson already known, not saving again")
        return
    print("[step 6] save_lesson: saved")
