# @yugabytedb/temporal-meko

[Meko](https://mekodata.ai), the context engine for AI agents, for Temporal
workflows. Temporal coordinates the work; Meko coordinates what the agent knows.
Add one plugin to a worker, and your workflows start from the context earlier runs
built up and add what this run learns: facts, conversations and lessons, in a
datapack every worker can share.

This package calls only Meko. It needs no OpenAI or Anthropic key: bring your own
LLM, in your own activities.

The TypeScript twin of [`temporal-meko` on PyPI](https://pypi.org/project/temporal-meko/):
same activities, same behaviour.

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
npm install @yugabytedb/temporal-meko
```

It works with the Temporal TypeScript SDK 1.28 or newer, which your app already
depends on, and Node 20.3 or newer (the SDK's own minimum).

## Worker: one line

```ts
import { Worker } from '@temporalio/worker';
import { MekoPlugin } from '@yugabytedb/temporal-meko';

const worker = await Worker.create({
  taskQueue: 'agents',
  workflowsPath: require.resolve('./workflows'),
  plugins: [new MekoPlugin({ datapackId: '<datapack id>', agentId: 'my-agent' })],
});
```

Pass the datapack ID from step 2 as `datapackId`; the package does not read it from
the environment. `agentId` records which agent wrote each memory and conversation.
It doesn't filter what `recall` returns: a recall searches every agent under the
same API key. Memories are private to the user whose key wrote them, so workers that
share a key and datapack share memories; to share a lesson with other members of the
datapack, [promote it](https://docs.mekodata.ai/concepts/how-meko-learns/learnings/). The key is read from `MEKO_API_KEY` (or pass
`apiKey`). It is never logged and never enters workflow history.

## Workflow: four calls

Import the helpers from `@yugabytedb/temporal-meko/workflow`, which is safe inside
Temporal's workflow sandbox:

```ts
import * as meko from '@yugabytedb/temporal-meko/workflow';

export async function myAgent(alert: string): Promise<string> {
  const conv = await meko.openConversation(`Incident: ${alert}`);
  const context = await meko.recall(`What fixed ${alert} before?`, { conversationId: conv });
  const answer = '...'; // your LLM call, in your own activity
  await meko.addTurn(conv, { input: alert, output: answer });
  await meko.remember(`${alert} was fixed by: ${answer}`, { conversationId: conv });
  return answer;
}
```

Each helper runs one activity with a 60-second timeout and up to 5 attempts. Pass
any `ActivityOptions` (`startToCloseTimeout`, `retry`, `taskQueue`) to override.

| Helper | Meko call | Returns | Safe to retry because |
|---|---|---|---|
| `openConversation(title, { sessionId })` | `conversation_create` | conversation ID | `sessionId` defaults to the workflow ID, so a retry gets the same conversation |
| `recall(query, { conversationId, limit })` | `context_search` | texts, duplicates removed (default 5) | read-only |
| `addTurn(conversationId, { input, output, seed })` | `conversation_add_message` | nothing | `seed` defaults to `<workflow id>:<activity id>`, which a retry keeps |
| `remember(text, { conversationId, skipIfKnown })` | `memory_add` | `true` if saved, `false` if already known | skips an exact match already in the datapack (see below) |

The activities are registered as `meko_open_conversation`, `meko_recall`,
`meko_add_turn` and `meko_remember`, so they cannot collide with your own.

## When something is wrong

| Problem | What happens |
|---|---|
| No API key | `new MekoPlugin(...)` throws at worker start: *MEKO_API_KEY is not set. Create a free account at https://cloud.mekodata.ai, then generate a key under Settings → API Keys.* |
| Key rejected | The activity fails once, without retrying: *Meko rejected the API key. Generate a new one at https://cloud.mekodata.ai (Settings → API Keys).* |
| Unknown datapack | The activity fails once, without retrying, naming the datapack and where to create one. |
| Anything else | The activity retries, as Temporal normally does. |

## Limits

- `remember` checks for an exact (case- and whitespace-insensitive) match before
  saving, because Meko does not merge near-duplicate memories. Meko stores new
  memories asynchronously, so a retry seconds after a save that succeeded but
  failed to return can still add the memory twice.
- Temporal's plugin API is marked experimental in the SDK. If it changes, this
  package follows in a new release.

## Example

A full incident-response agent built on Temporal and Meko, in Python:
[github.com/yugabyte/temporal-meko](https://github.com/yugabyte/temporal-meko).

## License

Apache 2.0.
