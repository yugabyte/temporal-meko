# Checks the Meko connection: lists your datapacks (read-only, changes nothing).
# Usage: python meko_check.py
import asyncio
import json

import meko


async def main() -> None:
    # Meko asks every call for a conversation_id (32 hex chars, used for
    # tracing). Listing doesn't write anything, so any fixed one will do.
    args = {"conversation_id": "7e3d0a1c" * 4}
    print(json.dumps(await meko.call("datapack_list", args), indent=2)[:3000])


if __name__ == "__main__":
    asyncio.run(main())
