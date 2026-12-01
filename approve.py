# Talks to a RUNNING incident workflow from outside.
# Usage:
#   python approve.py INC-2 status    # ask what it is doing (a query)
#   python approve.py INC-2 approve   # approve the fix (a signal)
#   python approve.py INC-2 reject    # reject the fix (a signal)
import asyncio
import getpass
import sys

from temporalio.client import Client

from incident import IncidentWorkflow


async def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in ("status", "approve", "reject"):
        sys.exit("usage: python approve.py INC-2 status|approve|reject")
    incident_id, action = sys.argv[1], sys.argv[2]
    client = await Client.connect("localhost:7233")
    handle = client.get_workflow_handle(f"incident-{incident_id}")
    person = getpass.getuser()

    if action == "status":
        print("Status:", await handle.query(IncidentWorkflow.status))
    elif action == "approve":
        await handle.signal(IncidentWorkflow.approve, person)
        print(f"Sent: approved by {person}")
    else:
        await handle.signal(IncidentWorkflow.reject, person)
        print(f"Sent: rejected by {person}")


if __name__ == "__main__":
    asyncio.run(main())
