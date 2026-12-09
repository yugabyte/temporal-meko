"""MekoPlugin: registers the four Meko activities on a Temporal worker."""
from __future__ import annotations

from temporalio.plugin import SimplePlugin

from .activities import MekoActivities
from .client import DEFAULT_URL, MekoClient, resolve_api_key

try:
    from importlib.metadata import version as _version

    _VERSION = _version("temporal-meko")
except Exception:  # noqa: BLE001 - running from a source checkout
    _VERSION = "0.0.0"


class MekoPlugin(SimplePlugin):
    """Add to a worker: ``Worker(..., plugins=[MekoPlugin(datapack_id=..., agent_id=...)])``.

    The API key comes from ``api_key`` or ``MEKO_API_KEY``. It is checked here,
    so a worker without one fails at start instead of on the first workflow."""

    def __init__(
        self,
        datapack_id: str,
        agent_id: str,
        *,
        api_key: str | None = None,
        url: str = DEFAULT_URL,
    ) -> None:
        client = MekoClient(resolve_api_key(api_key), url)
        # Not self.activities: SimplePlugin keeps its own attribute by that name.
        self.meko = MekoActivities(client.call, datapack_id, agent_id)
        registered = self.meko.all()
        super().__init__(
            "temporal-meko",
            version=_VERSION,
            activities=lambda existing: [*(existing or []), *registered],
        )
