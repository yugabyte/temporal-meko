"""Meko memory for Temporal workflows.

Worker side: ``MekoPlugin``. Workflow side: ``temporal_meko.workflow``.

The plugin is loaded on first use, so importing the input types or the workflow
helpers inside Temporal's workflow sandbox never imports the HTTP client."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .types import AddTurnInput, OpenConversationInput, RecallInput, RememberInput

if TYPE_CHECKING:
    from .activities import MekoActivities
    from .plugin import MekoPlugin

__all__ = [
    "MekoPlugin",
    "MekoActivities",
    "OpenConversationInput",
    "RecallInput",
    "AddTurnInput",
    "RememberInput",
]


def __getattr__(name: str) -> Any:
    if name == "MekoPlugin":
        from .plugin import MekoPlugin

        return MekoPlugin
    if name == "MekoActivities":
        from .activities import MekoActivities

        return MekoActivities
    raise AttributeError(name)
