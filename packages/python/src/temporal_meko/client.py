"""The Meko MCP client the activities use: one call per tool, and errors that say
what to do about them."""
from __future__ import annotations

import json
import os
from typing import Any

from temporalio.exceptions import ApplicationError

DEFAULT_URL = "https://mcp.mekodata.ai/mcp"
SIGNUP_URL = "https://cloud.mekodata.ai"

MISSING_KEY = (
    "MEKO_API_KEY is not set. Create a free account at https://cloud.mekodata.ai, "
    "then generate a key under Settings → API Keys."
)
REJECTED_KEY = (
    "Meko rejected the API key. Generate a new one at https://cloud.mekodata.ai "
    "(Settings → API Keys)."
)


def resolve_api_key(api_key: str | None) -> str:
    key = api_key or os.environ.get("MEKO_API_KEY", "")
    if not key:
        raise ValueError(MISSING_KEY)
    return key


def _status_of(err: BaseException) -> int | None:
    """The HTTP status somewhere in an exception or exception group, if any."""
    response = getattr(err, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    for sub in getattr(err, "exceptions", ()) or ():
        found = _status_of(sub)
        if found is not None:
            return found
    cause = err.__cause__ or err.__context__
    return _status_of(cause) if cause is not None else None


def _tool_error(tool: str, text: str, datapack_id: str) -> ApplicationError:
    lowered = text.lower()
    if "datapack" in lowered and ("not found" in lowered or "does not exist" in lowered):
        return ApplicationError(
            f"Datapack {datapack_id} was not found for this API key. Create one, or "
            f"copy its ID, at {SIGNUP_URL}. (Meko {tool}: {text})",
            type="MekoDatapackNotFound",
            non_retryable=True,
        )
    return ApplicationError(f"Meko {tool} failed: {text}", type="MekoToolError")


class MekoClient:
    """Calls Meko's MCP tools over streamable HTTP. The key never leaves this
    object: it is not logged, and it never enters workflow history."""

    def __init__(self, api_key: str, url: str = DEFAULT_URL) -> None:
        self._key = api_key
        self._url = url

    async def call(self, tool: str, args: dict[str, Any]) -> Any:
        # Imported here, not at module level, so workflow code that imports the
        # package's types never pulls the HTTP stack into Temporal's sandbox.
        from mcp import ClientSession
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

        http = create_mcp_http_client(headers={"Authorization": f"Bearer {self._key}"})
        # The MCP client turns an HTTP 401 into a generic JSON-RPC error and drops
        # the status, so note it here to tell a rejected key from a transient failure.
        refused: list[int] = []

        async def note_refusal(response: Any) -> None:
            if response.status_code in (401, 403):
                refused.append(response.status_code)

        hooks = dict(http.event_hooks)
        hooks["response"] = [*hooks.get("response", []), note_refusal]
        http.event_hooks = hooks
        try:
            async with http, streamable_http_client(self._url, http_client=http) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, args)
        except Exception as err:  # noqa: BLE001 - mapped to an actionable error
            if refused or _status_of(err) in (401, 403):
                raise ApplicationError(REJECTED_KEY, type="MekoUnauthorized", non_retryable=True) from err
            raise
        text = "".join(getattr(c, "text", "") for c in getattr(result, "content", []) or [])
        if getattr(result, "isError", False):
            raise _tool_error(tool, text, str(args.get("datapack_id", "")))
        try:
            return json.loads(text)
        except ValueError:
            return text
