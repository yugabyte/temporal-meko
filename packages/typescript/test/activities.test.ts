// Activity behaviour against a fake Meko: what is sent, and what stays safe on retry.
import { MockActivityEnvironment } from '@temporalio/testing';
import { describe, expect, it } from 'vitest';
import { createMekoActivities } from '../src/activities';
import { ADD_TURN, OPEN_CONVERSATION, RECALL, REMEMBER } from '../src/types';

function fakeMeko(answers: Record<string, unknown> = {}) {
  const calls: Array<[string, Record<string, unknown>]> = [];
  const call = async (tool: string, args: Record<string, unknown>) => {
    calls.push([tool, args]);
    return answers[tool] ?? {};
  };
  return { call, calls };
}

const env = () =>
  new MockActivityEnvironment({
    workflowExecution: { workflowId: 'incident-INC-1', runId: 'r1' },
    activityId: '7',
  } as never);

describe('activities', () => {
  it('keys the conversation to the workflow', async () => {
    const m = fakeMeko({ conversation_create: { id: 'c-1' } });
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'my-agent' });
    expect(await env().run(acts[OPEN_CONVERSATION], { title: 'INC-1' })).toBe('c-1');
    const [tool, args] = m.calls[0];
    expect(tool).toBe('conversation_create');
    expect(args).toMatchObject({ session_id: 'incident-INC-1', datapack_id: 'dp-1', agent_id: 'my-agent' });
  });

  it('fails when Meko returns no conversation id', async () => {
    const acts = createMekoActivities({ call: fakeMeko().call, datapackId: 'dp-1', agentId: 'a' });
    await expect(env().run(acts[OPEN_CONVERSATION], { title: 't' })).rejects.toThrow(/no id/);
  });

  it('keeps the message seed across a retry', async () => {
    const m = fakeMeko();
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'a' });
    const req = { conversationId: 'c-1', input: 'alert', output: 'fix' };
    await env().run(acts[ADD_TURN], req);
    await env().run(acts[ADD_TURN], req); // a retry: same workflow and activity ID
    expect(m.calls.map(([, a]) => a.seed)).toEqual(['incident-INC-1:7', 'incident-INC-1:7']);
    expect(m.calls[0][1].conversation_id).toBe('c-1');
  });

  it('dedupes and limits what recall returns', async () => {
    const found = { memory: [{ memory: 'a' }, { memory: 'b' }], knowledge: [{ text: 'a' }, { content: 'c' }] };
    const acts = createMekoActivities({ call: fakeMeko({ context_search: found }).call, datapackId: 'dp-1', agentId: 'a' });
    expect(await env().run(acts[RECALL], { query: 'q' })).toEqual(['a', 'b', 'c']);
    expect(await env().run(acts[RECALL], { query: 'q', limit: 2 })).toEqual(['a', 'b']);
  });

  it('sends no conversation id when recall has none', async () => {
    const m = fakeMeko({ context_search: {} });
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'a' });
    expect(await env().run(acts[RECALL], { query: 'q' })).toEqual([]);
    expect(m.calls[0][1]).not.toHaveProperty('conversation_id');
  });

  it('skips a lesson Meko already holds', async () => {
    const m = fakeMeko({ memory_search: [{ memory: 'Redis pool was exhausted. ' }] });
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'a' });
    expect(await env().run(acts[REMEMBER], { text: 'redis  pool was exhausted' })).toBe(false);
    expect(m.calls.map(([t]) => t)).toEqual(['memory_search']);
  });

  it('saves a new lesson', async () => {
    const m = fakeMeko({ memory_search: [{ memory: 'something else' }] });
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'a' });
    expect(await env().run(acts[REMEMBER], { text: 'new lesson' })).toBe(true);
    expect(m.calls.map(([t]) => t)).toEqual(['memory_search', 'memory_add']);
    expect(m.calls[1][1].text).toBe('new lesson');
  });

  it('can skip the known-lesson check', async () => {
    const m = fakeMeko();
    const acts = createMekoActivities({ call: m.call, datapackId: 'dp-1', agentId: 'a' });
    expect(await env().run(acts[REMEMBER], { text: 'x', skipIfKnown: false })).toBe(true);
    expect(m.calls.map(([t]) => t)).toEqual(['memory_add']);
  });

  it('requires a datapack and an agent', () => {
    expect(() => createMekoActivities({ call: fakeMeko().call, datapackId: '', agentId: 'a' })).toThrow(/cloud\.mekodata\.ai/);
    expect(() => createMekoActivities({ call: fakeMeko().call, datapackId: 'dp-1', agentId: '' })).toThrow(/agentId/);
  });
});
