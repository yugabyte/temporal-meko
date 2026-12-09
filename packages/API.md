# temporal-meko: package API (draft for review)

The demo's four Meko calls, made generic and shipped as a package, so adding Meko
memory to a Temporal worker is one line:

```python
worker = Worker(client, task_queue="agents", workflows=[MyAgent],
                plugins=[MekoPlugin(datapack_id="...", agent_id="my-agent")])
```

- PyPI: `temporal-meko` (import `temporal_meko`), in `packages/python/`
- npm: `@yugabytedb/temporal-meko`, in `packages/typescript/`, same API in TS naming

Small on purpose: we maintain it on every Meko and Temporal release.

## How a new user finds out they need a Meko account

Someone who runs `pip install temporal-meko` never sees the demo README, so the
package itself has to tell them, in two places.

**1. The package page on PyPI and npm.** Both show the package README, which opens
with "Before you start", ahead of any code:

1. Create a free account at https://cloud.mekodata.ai (no credit card).
2. Create a datapack and copy its ID.
3. Generate an API key under *Settings → API Keys*, then
   `export MEKO_API_KEY=<your key>`.

The package metadata also carries a "Get an API key" link, which PyPI shows in the
sidebar.

**2. Errors that point the way**, for whoever skipped the README:

| When | Where | Message |
|---|---|---|
| No key | `MekoPlugin(...)`, so the worker fails at start, before any workflow runs | `MEKO_API_KEY is not set. Create a free account at https://cloud.mekodata.ai, then generate a key under Settings → API Keys.` |
| Key rejected (401) | any activity | `Meko rejected the API key. Generate a new one at https://cloud.mekodata.ai (Settings → API Keys).` |
| Unknown datapack | any activity | `Datapack <id> was not found for this API key. Create one, or copy its ID, at https://cloud.mekodata.ai.` |

The last two are raised as non-retryable errors, so a workflow fails once with the
message instead of retrying an activity that cannot succeed.

The Meko docs page and the Temporal integrations listing say the same once they
exist.

## Configuration

`MekoPlugin(datapack_id, agent_id, api_key=None, url="https://mcp.mekodata.ai/mcp")`

- `api_key` defaults to `MEKO_API_KEY` from the worker's environment. It is never
  logged, and never passed through workflow history.
- `agent_id` records which agent wrote each memory and conversation. It doesn't
  filter what `recall` returns: a recall searches every agent under the same API key.
- The plugin registers the activities below on the worker. Settings live on the
  plugin instance, not in globals, so two workers in one process can use two
  datapacks.

## Activities

Each takes one dataclass, as Temporal recommends, so fields can be added later
without breaking running workflows.

| Activity | Input | Returns | Meko call | Safe to retry because |
|---|---|---|---|---|
| `meko_open_conversation` | `title`, `session_id=None` | conversation id | `conversation_create` | `session_id` defaults to the workflow ID, so a retry gets the same conversation |
| `meko_recall` | `query`, `conversation_id=None`, `limit=5` | list of texts, duplicates removed | `context_search` | read-only |
| `meko_add_turn` | `conversation_id`, `input`, `output`, `seed=None` | nothing | `conversation_add_message` | `seed` defaults to `<workflow id>:<activity id>`, which a retry keeps, so the message is not added twice |
| `meko_remember` | `text`, `conversation_id=None`, `skip_if_known=True` | `True` if saved, `False` if skipped | `memory_add` | see "Open questions" 1 |

Names carry the `meko_` prefix so they cannot collide with a worker's own
activities.

Workflow side, plus thin helpers with sensible timeouts and retries:

```python
from temporal_meko import workflow as meko

conv = await meko.open_conversation(title=f"{alert.id}: {alert.summary}")
context = await meko.recall(f"What fixed {alert.service} before?", conversation_id=conv)
await meko.add_turn(conv, input=alert_text, output=answer)
await meko.remember(f"{alert.service}: {cause} was fixed by {fix}", conversation_id=conv)
```

Each helper is `workflow.execute_activity(...)` with defaults the caller can
override; they hold no state, so workflows stay deterministic.

## What stays in the demo, not the package

The LLM call (`diagnose`), the simulated `apply_fix`, the approval signal, and the
incident wording. The demo keeps those and calls the package for the Meko steps,
which is the package's end-to-end test.

## Open questions

1. **`meko_remember` and duplicates.** Meko does not merge near-duplicate
   memories, and stores new ones asynchronously, so a retry can add a memory twice
   if the first attempt saved it but failed before returning. `skip_if_known`
   searches for the text first and skips an exact (normalised) match, which covers
   the common case but not a retry within seconds. Fine for v0.1, or should Meko
   get an idempotency key on `memory_add` first?
2. **Transport.** MCP over HTTP, as the demo uses, so the package depends on the
   `mcp` library. Meko's REST API would drop that dependency. MCP for v0.1?
3. **Version floor.** `SimplePlugin` is in `temporalio` 1.37 (the demo's pin). I
   will check which release introduced it and set the floor there.
4. **Workflow helpers.** In v0.1, or activities only and helpers later?
