"""End to end on Temporal's test server: a workflow that uses only the helpers, on a
worker that has only the plugin, against a fake Meko."""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from temporalio import workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

with workflow.unsafe.imports_passed_through():
    from temporal_meko import MekoPlugin
    from temporal_meko import workflow as meko


@workflow.defn
class Agent:
    @workflow.run
    async def run(self, alert: str) -> dict[str, Any]:
        conv = await meko.open_conversation(f"alert: {alert}")
        context = await meko.recall(f"What fixed {alert} before?", conversation_id=conv)
        await meko.add_turn(conv, input=alert, output="restarted the pool")
        saved = await meko.remember(f"{alert} was fixed by restarting the pool", conversation_id=conv)
        return {"conv": conv, "context": context, "saved": saved}


@pytest.fixture
async def env():
    try:
        e = await WorkflowEnvironment.start_time_skipping()
    except Exception as err:  # noqa: BLE001 - the test server is downloaded on first use
        pytest.skip(f"Temporal test server unavailable: {err}")
    async with e:
        yield e


async def test_plugin_runs_a_workflow(env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "test-key")
    calls: list[str] = []

    async def fake(tool: str, args: dict[str, Any]) -> Any:
        calls.append(tool)
        return {
            "conversation_create": {"id": "c-1"},
            "context_search": [{"memory": "seen before"}],
            "memory_search": [],
        }.get(tool, {})

    plugin = MekoPlugin(datapack_id="dp-1", agent_id="test-agent")
    plugin.meko._call = fake
    queue = f"q-{uuid.uuid4()}"
    async with Worker(env.client, task_queue=queue, workflows=[Agent], plugins=[plugin]):
        got = await env.client.execute_workflow(Agent.run, "checkout-api p99", id=f"wf-{uuid.uuid4()}", task_queue=queue)

    assert got == {"conv": "c-1", "context": ["seen before"], "saved": True}
    assert calls == ["conversation_create", "context_search", "conversation_add_message", "memory_search", "memory_add"]
