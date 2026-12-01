# Tiny helper for calling Meko's MCP tools from Python.
# Reads the API key from the MEKO_API_KEY environment variable; it is never
# written to a file or printed.
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

MEKO_URL = "https://mcp.mekodata.ai/mcp"


async def call(tool: str, args: dict) -> object:
    key = os.environ.get("MEKO_API_KEY")
    if not key:
        raise RuntimeError("MEKO_API_KEY is not set in this terminal")
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {key}"})
    async with http, streamable_http_client(MEKO_URL, http_client=http) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, args)
    text = "".join(getattr(c, "text", "") for c in getattr(result, "content", []))
    if getattr(result, "isError", False):
        raise RuntimeError(f"Meko {tool} failed: {text}")
    try:
        return json.loads(text)
    except ValueError:
        return text
