"""Activity inputs. Plain dataclasses with no imports beyond the standard library,
so workflow code can import them inside Temporal's sandbox.

Each activity takes one dataclass, so a field can be added later without
breaking workflows that are already running."""
from __future__ import annotations

from dataclasses import dataclass

OPEN_CONVERSATION = "meko_open_conversation"
RECALL = "meko_recall"
ADD_TURN = "meko_add_turn"
REMEMBER = "meko_remember"


@dataclass
class OpenConversationInput:
    title: str
    # Defaults to the workflow ID, so a retry reuses the same conversation.
    session_id: str | None = None


@dataclass
class RecallInput:
    query: str
    conversation_id: str | None = None
    limit: int = 5


@dataclass
class AddTurnInput:
    conversation_id: str
    input: str
    output: str
    # Defaults to "<workflow id>:<activity id>", which a retry keeps, so the
    # message is stored once.
    seed: str | None = None


@dataclass
class RememberInput:
    text: str
    conversation_id: str | None = None
    # Meko does not merge near-duplicate memories, so by default an exact
    # (normalised) match already in the datapack is not saved again.
    skip_if_known: bool = True
