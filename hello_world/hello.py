# A one-step workflow for learning the pieces of Temporal. No Meko yet.
import asyncio
from datetime import timedelta

from temporalio import activity, workflow


# An ACTIVITY is one step that does real work (calls an API, a database, an LLM).
# Temporal retries it if it fails.
@activity.defn
async def say_hello(name: str) -> str:
    print(f"[activity] say_hello started for {name}, taking 10 seconds...")
    await asyncio.sleep(10)  # slow on purpose, so we can kill the worker mid-step later
    print(f"[activity] say_hello finished for {name}")
    return f"Hello, {name}!"


# A WORKFLOW is the recipe: which steps run, in what order.
# Temporal remembers how far it got, so a crash resumes it instead of restarting.
@workflow.defn
class HelloWorkflow:
    @workflow.run
    async def run(self, name: str) -> str:
        return await workflow.execute_activity(
            say_hello,
            name,
            start_to_close_timeout=timedelta(seconds=30),
        )
