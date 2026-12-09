# Tiny helper for the read-only scripts (meko_check.py, meko_memories.py): one
# Meko MCP tool call through the temporal-meko client. The API key is read from
# MEKO_API_KEY; it is never written to a file or printed.
from temporal_meko.client import MekoClient, resolve_api_key


async def call(tool: str, args: dict) -> object:
    return await MekoClient(resolve_api_key(None)).call(tool, args)
