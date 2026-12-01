# Lists the memories stored in the demo datapack (read-only, changes nothing).
# Usage: python meko_memories.py
import asyncio

import meko
from activities import AGENT_ID, DATAPACK_ID


async def main() -> None:
    if not DATAPACK_ID:
        raise SystemExit("MEKO_DATAPACK_ID is not set in this terminal (see README)")
    found = await meko.call("memory_get_all", {
        "datapack_id": DATAPACK_ID, "agent_id": AGENT_ID, "conversation_id": "7e3d0a1c" * 4,
    })
    items = found.get("memories", found.get("results", found)) if isinstance(found, dict) else found
    if not isinstance(items, list):
        print(found)
        return
    print(f"{len(items)} memories:")
    for m in items:
        if not isinstance(m, dict):
            print(f"  - {m}")
            continue
        text = next(
            (m[k] for k in ("memory", "text", "content", "data", "fact")
             if isinstance(m.get(k), str)),
            None,
        )
        # Unknown shape: show the field names so we can see where the text is.
        print(f"  - {text}" if text else f"  - (fields: {sorted(m)}) {m}")


if __name__ == "__main__":
    asyncio.run(main())
