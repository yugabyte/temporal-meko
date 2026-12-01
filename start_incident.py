# Raises one alert: starts an IncidentWorkflow and waits for it to finish.
# Usage: python start_incident.py INC-1
import asyncio
import sys

from temporalio.client import Client

from activities import Alert
from incident import IncidentWorkflow


async def main() -> None:
    incident_id = sys.argv[1] if len(sys.argv) > 1 else "INC-1"
    alert = Alert(id=incident_id, service="checkout-api", summary="p99 latency above 2s")
    client = await Client.connect("localhost:7233")
    result = await client.execute_workflow(
        IncidentWorkflow.run,
        alert,
        id=f"incident-{incident_id}",
        task_queue="incident-queue",
    )
    print("Result:", result)


if __name__ == "__main__":
    asyncio.run(main())
