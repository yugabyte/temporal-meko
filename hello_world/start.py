# The STARTER: the "waiter". It puts one order on the board ("run HelloWorkflow
# for this name") and waits for the result.
import asyncio
import sys

from temporalio.client import Client

from hello import HelloWorkflow


async def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "World"
    client = await Client.connect("localhost:7233")
    result = await client.execute_workflow(
        HelloWorkflow.run,
        name,
        id=f"hello-{name}",
        task_queue="hello-queue",
    )
    print("Result:", result)


if __name__ == "__main__":
    asyncio.run(main())
