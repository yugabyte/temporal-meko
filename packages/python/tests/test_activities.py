"""Activity behaviour against a fake Meko: what is sent, and what stays safe on retry."""
from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from temporalio.testing import ActivityEnvironment

from temporal_meko.activities import MekoActivities
from temporal_meko.types import AddTurnInput, OpenConversationInput, RecallInput, RememberInput


class FakeMeko:
    def __init__(self, answers: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.answers = answers or {}

    async def __call__(self, tool: str, args: dict[str, Any]) -> Any:
        self.calls.append((tool, args))
        return self.answers.get(tool, {})


def env() -> ActivityEnvironment:
    e = ActivityEnvironment()
    e.info = dataclasses.replace(e.info, workflow_id="incident-INC-1", activity_id="7")
    return e


async def test_open_conversation_is_keyed_to_the_workflow() -> None:
    meko = FakeMeko({"conversation_create": {"id": "c-1"}})
    acts = MekoActivities(meko, "dp-1", "my-agent")
    got = await env().run(acts.open_conversation, OpenConversationInput("INC-1"))
    assert got == "c-1"
    tool, args = meko.calls[0]
    assert tool == "conversation_create"
    assert args["session_id"] == "incident-INC-1"
    assert args["datapack_id"] == "dp-1" and args["agent_id"] == "my-agent"


async def test_open_conversation_without_an_id_fails() -> None:
    acts = MekoActivities(FakeMeko({"conversation_create": {}}), "dp-1", "a")
    with pytest.raises(RuntimeError, match="no id"):
        await env().run(acts.open_conversation, OpenConversationInput("t"))


async def test_add_turn_seed_survives_a_retry() -> None:
    meko = FakeMeko()
    acts = MekoActivities(meko, "dp-1", "a")
    req = AddTurnInput("c-1", "alert", "fix")
    await env().run(acts.add_turn, req)
    await env().run(acts.add_turn, req)  # a retry: same workflow and activity ID
    seeds = [args["seed"] for _, args in meko.calls]
    assert seeds == ["incident-INC-1:7", "incident-INC-1:7"]
    assert meko.calls[0][1]["conversation_id"] == "c-1"


async def test_recall_dedupes_and_limits() -> None:
    found = {"memory": [{"memory": "a"}, {"memory": "b"}], "knowledge": [{"text": "a"}, {"content": "c"}]}
    acts = MekoActivities(FakeMeko({"context_search": found}), "dp-1", "a")
    assert await env().run(acts.recall, RecallInput("q", limit=5)) == ["a", "b", "c"]
    assert await env().run(acts.recall, RecallInput("q", limit=2)) == ["a", "b"]


async def test_recall_without_a_conversation_sends_none() -> None:
    meko = FakeMeko({"context_search": {}})
    acts = MekoActivities(meko, "dp-1", "a")
    assert await env().run(acts.recall, RecallInput("q")) == []
    assert "conversation_id" not in meko.calls[0][1]


async def test_remember_skips_a_known_lesson() -> None:
    meko = FakeMeko({"memory_search": [{"memory": "Redis pool was exhausted. "}]})
    acts = MekoActivities(meko, "dp-1", "a")
    assert await env().run(acts.remember, RememberInput("redis  pool was exhausted")) is False
    assert [t for t, _ in meko.calls] == ["memory_search"]


async def test_remember_saves_a_new_lesson() -> None:
    meko = FakeMeko({"memory_search": [{"memory": "something else"}]})
    acts = MekoActivities(meko, "dp-1", "a")
    assert await env().run(acts.remember, RememberInput("new lesson")) is True
    assert [t for t, _ in meko.calls] == ["memory_search", "memory_add"]
    assert meko.calls[1][1]["text"] == "new lesson"


async def test_remember_can_skip_the_check() -> None:
    meko = FakeMeko()
    acts = MekoActivities(meko, "dp-1", "a")
    assert await env().run(acts.remember, RememberInput("x", skip_if_known=False)) is True
    assert [t for t, _ in meko.calls] == ["memory_add"]


def test_settings_are_required() -> None:
    with pytest.raises(ValueError, match="cloud.mekodata.ai"):
        MekoActivities(FakeMeko(), "", "a")
    with pytest.raises(ValueError, match="agent_id"):
        MekoActivities(FakeMeko(), "dp-1", "")
