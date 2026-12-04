# The incident-resolution agent: the Temporal worker that runs the incident workflow on "incident-queue".
# Needs MEKO_API_KEY and MEKO_DATAPACK_ID set in this terminal (the activities call Meko).
import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from activities import (
    apply_fix,
    diagnose,
    open_conversation,
    recall_context,
    save_conversation,
    save_lesson,
)
from incident import IncidentWorkflow
import llm


async def main() -> None:
    for var in ("MEKO_API_KEY", "MEKO_DATAPACK_ID"):
        if not os.environ.get(var):
            raise SystemExit(f"{var} is not set in this terminal (see README)")
    if not llm.provider():
        raise SystemExit("set OPENAI_API_KEY or ANTHROPIC_API_KEY in this terminal (see README)")
    client = await Client.connect("localhost:7233")
    worker = Worker(
        client,
        task_queue="incident-queue",
        workflows=[IncidentWorkflow],
        activities=[
            open_conversation, recall_context, diagnose,
            apply_fix, save_conversation, save_lesson,
        ],
    )
    print(f"Incident resolution agent started (LLM: {llm.provider()}). Waiting for alerts... (Ctrl+C to stop)")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
