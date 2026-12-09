# temporal-meko

[Meko](https://mekodata.ai), the context engine for AI agents, for Temporal
workflows. Temporal coordinates the work; Meko coordinates what the agent knows.
Add one plugin to a worker, and your workflows start from the context earlier runs
built up and add what this run learns: facts, conversations and lessons, in a
datapack every worker can share.

This package calls only Meko. It needs no OpenAI or Anthropic key: bring your own
LLM, in your own activities.

## Before you start

You need a Meko account, a datapack and an API key:

1. Create a free account at **https://cloud.mekodata.ai**. The free plan needs no
   credit card.
2. Create a datapack and copy its ID.
3. Generate an API key under *Settings → API Keys*, then set it in the worker's
   environment:

   ```bash
   export MEKO_API_KEY=<your key>
   ```

## Install

```bash
pip install temporal-meko
```

## Worker: one line

```python
from temporalio.worker import Worker
from temporal_meko import MekoPlugin

worker = Worker(
    client,
    task_queue="agents",
    workflows=[MyAgent],
    plugins=[MekoPlugin(datapack_id="<datapack id>", agent_id="my-agent")],
)
```

Pass the datapack ID from step 2 as `datapack_id`; the package does not read it from
the environment. `agent_id` records which agent wrote each memory and conversation.
It doesn't filter what `recall` returns: a recall searches every agent under the
same API key. Memories are private to the user whose key wrote them, so workers that
share a key and datapack share memories; to share a lesson with other members of the
datapack, [promote it](https://docs.mekodata.ai/concepts/how-meko-learns/learnings/). The key is read from `MEKO_API_KEY` (or pass
`api_key=`). It is never logged and never enters workflow history.

## Workflow: four calls

```python
from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from temporal_meko import workflow as meko


@workflow.defn
class MyAgent:
    @workflow.run
    async def run(self, alert: str) -> str:
        conv = await meko.open_conversation(f"Incident: {alert}")
        context = await meko.recall(f"What fixed {alert} before?", conversation_id=conv)
        answer = ...  # your LLM call, in your own activity
        await meko.add_turn(conv, input=alert, output=answer)
        await meko.remember(f"{alert} was fixed by: {answer}", conversation_id=conv)
        return answer
```

Each helper runs one activity with a 60-second timeout and up to 5 attempts. Pass
any `execute_activity` option (`start_to_close_timeout`, `retry_policy`,
`task_queue`) to override.

| Helper | Meko call | Returns | Safe to retry because |
|---|---|---|---|
| `open_conversation(title, session_id=None)` | `conversation_create` | conversation ID | `session_id` defaults to the workflow ID, so a retry gets the same conversation |
| `recall(query, conversation_id=None, limit=5)` | `context_search` | list of texts, duplicates removed | read-only |
| `add_turn(conversation_id, input=, output=, seed=None)` | `conversation_add_message` | nothing | `seed` defaults to `<workflow id>:<activity id>`, which a retry keeps |
| `remember(text, conversation_id=None, skip_if_known=True)` | `memory_add` | `True` if saved, `False` if already known | skips an exact match already in the datapack (see below) |

The activities are registered as `meko_open_conversation`, `meko_recall`,
`meko_add_turn` and `meko_remember`, so they cannot collide with your own.

## When something is wrong

| Problem | What happens |
|---|---|
| No API key | `MekoPlugin(...)` raises at worker start: *MEKO_API_KEY is not set. Create a free account at https://cloud.mekodata.ai, then generate a key under Settings → API Keys.* |
| Key rejected | The activity fails once, without retrying: *Meko rejected the API key. Generate a new one at https://cloud.mekodata.ai (Settings → API Keys).* |
| Unknown datapack | The activity fails once, without retrying, naming the datapack and where to create one. |
| Anything else | The activity retries, as Temporal normally does. |

## Limits

- `remember` checks for an exact (case- and whitespace-insensitive) match before
  saving, because Meko does not merge near-duplicate memories. Meko stores new
  memories asynchronously, so a retry seconds after a save that succeeded but
  failed to return can still add the memory twice.
- Workflow code must not call the network. Keep LLM calls and other I/O in your own
  activities, as the helpers above do for Meko.

## Example

A full incident-response agent that uses this package:
[github.com/yugabyte/temporal-meko](https://github.com/yugabyte/temporal-meko).

## License

Apache 2.0.
