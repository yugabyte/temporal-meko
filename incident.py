# The WORKFLOW: the recipe that runs the incident steps in order. It does no
# network calls itself; the activities in activities.py do the real work.
import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

# Activities talk to the network, so Temporal's workflow sandbox is told to
# import them as-is instead of re-checking them.
with workflow.unsafe.imports_passed_through():
    from activities import (
        Alert,
        apply_fix,
        diagnose,
        open_conversation,
        recall_context,
        save_conversation,
        save_lesson,
    )

# How long a person has to approve before the workflow gives up.
APPROVAL_TIMEOUT = timedelta(minutes=10)


@workflow.defn
class IncidentWorkflow:
    def __init__(self) -> None:
        self._status = "starting"
        self._decision: str | None = None   # "approved" or "rejected"
        self._decided_by: str | None = None

    # A SIGNAL is a message sent INTO a running workflow from outside.
    @workflow.signal
    def approve(self, person: str) -> None:
        self._decision, self._decided_by = "approved", person

    @workflow.signal
    def reject(self, person: str) -> None:
        self._decision, self._decided_by = "rejected", person

    # A QUERY reads the workflow's state from outside, without changing it.
    @workflow.query
    def status(self) -> str:
        return self._status

    @workflow.run
    async def run(self, alert: Alert) -> str:
        opts = dict(
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RetryPolicy(maximum_attempts=5),
        )
        self._status = "step 0: opening Meko conversation"
        conv = await workflow.execute_activity(open_conversation, alert, **opts)
        self._status = "step 1: recalling past incidents from Meko"
        context = await workflow.execute_activity(recall_context, args=[alert, conv], **opts)
        self._status = "step 2: diagnosing"
        fix = await workflow.execute_activity(diagnose, args=[alert, context], **opts)

        # Step 3: wait for a person (signal), or give up after APPROVAL_TIMEOUT.
        self._status = f"step 3: WAITING FOR APPROVAL of '{fix}'"
        try:
            await workflow.wait_condition(
                lambda: self._decision is not None, timeout=APPROVAL_TIMEOUT
            )
        except asyncio.TimeoutError:
            self._status = "done: nobody approved in time"
            return f"{alert.id} NOT fixed: nobody approved within {APPROVAL_TIMEOUT}"
        if self._decision == "rejected":
            self._status = f"done: rejected by {self._decided_by}"
            return f"{alert.id} NOT fixed: {self._decided_by} rejected '{fix}'"

        self._status = f"step 4: applying fix (approved by {self._decided_by})"
        outcome = await workflow.execute_activity(apply_fix, args=[alert, fix], **opts)
        self._status = "step 5: saving conversation to Meko"
        await workflow.execute_activity(
            save_conversation, args=[alert, conv, fix, outcome, self._decided_by], **opts
        )
        self._status = "step 6: saving lesson to Meko"
        await workflow.execute_activity(save_lesson, args=[alert, conv, fix, context], **opts)
        self._status = "done: resolved"
        return f"{alert.id} resolved by {self._decided_by}: {fix} -> {outcome}"
