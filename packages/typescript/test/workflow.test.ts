// End to end on Temporal's test server: a workflow that uses only the helpers, on a
// worker that has only the plugin, against a fake Meko.
import { TestWorkflowEnvironment } from '@temporalio/testing';
import { Worker } from '@temporalio/worker';
import { randomUUID } from 'node:crypto';
import path from 'node:path';
import { afterAll, beforeAll, expect, it } from 'vitest';
import { createMekoActivities } from '../src/activities';
import { MekoPlugin } from '../src/plugin';
import type { agent } from './workflows';

let env: TestWorkflowEnvironment;

beforeAll(async () => {
  env = await TestWorkflowEnvironment.createTimeSkipping();
}, 120_000);

afterAll(async () => {
  await env?.teardown();
});

it('runs a workflow through the plugin', async () => {
  process.env.MEKO_API_KEY = 'test-key';
  const calls: string[] = [];
  const answers: Record<string, unknown> = {
    conversation_create: { id: 'c-1' },
    context_search: [{ memory: 'seen before' }],
    memory_search: [],
  };
  const plugin = new MekoPlugin({ datapackId: 'dp-1', agentId: 'test-agent' });
  // The plugin registers plugin.meko itself, so swapping its functions before
  // Worker.create puts a fake Meko behind the real plugin.
  const fake = async (tool: string) => {
    calls.push(tool);
    return answers[tool] ?? {};
  };
  Object.assign(plugin.meko, createMekoActivities({ call: fake, datapackId: 'dp-1', agentId: 'test-agent' }));

  const taskQueue = `q-${randomUUID()}`;
  const worker = await Worker.create({
    connection: env.nativeConnection,
    taskQueue,
    workflowsPath: path.join(__dirname, 'workflows.ts'),
    plugins: [plugin],
  });
  const got = await worker.runUntil(
    env.client.workflow.execute<typeof agent>('agent', {
      args: ['checkout-api p99'],
      workflowId: `wf-${randomUUID()}`,
      taskQueue,
    }),
  );
  expect(got).toEqual({ conv: 'c-1', context: ['seen before'], saved: true });
  expect(calls).toEqual(['conversation_create', 'context_search', 'conversation_add_message', 'memory_search', 'memory_add']);
}, 120_000);
