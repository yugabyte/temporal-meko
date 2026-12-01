# The WORKER: the "cook". It connects to the server, waits for work on a task
# queue, and runs the workflow and activity code when the server hands it a job.
import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from hello import HelloWorkflow, say_hello


async def main() -> None:
    client = await Client.connect("localhost:7233")
    worker = Worker(
        client,
        task_queue="hello-queue",
        workflows=[HelloWorkflow],
        activities=[say_hello],
    )
    print("Worker started. Waiting for work... (Ctrl+C to stop)")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
