// The errors a new user hits must say where to get an account or a key.
import { ApplicationFailure } from '@temporalio/common';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { afterEach, describe, expect, it } from 'vitest';
import { MekoClient, toolError } from '../src/client';
import { MekoPlugin } from '../src/plugin';

describe('errors', () => {
  const saved = process.env.MEKO_API_KEY;
  afterEach(() => {
    if (saved === undefined) delete process.env.MEKO_API_KEY;
    else process.env.MEKO_API_KEY = saved;
  });

  it('stops the worker at start when there is no key', () => {
    delete process.env.MEKO_API_KEY;
    expect(() => new MekoPlugin({ datapackId: 'dp-1', agentId: 'a' })).toThrow(
      /https:\/\/cloud\.mekodata\.ai.*Settings → API Keys/,
    );
  });

  it('reads the key from the environment', () => {
    process.env.MEKO_API_KEY = 'k';
    const plugin = new MekoPlugin({ datapackId: 'dp-1', agentId: 'a' });
    expect(plugin.name).toBe('temporal-meko');
    expect(Object.keys(plugin.meko).sort()).toEqual(['meko_add_turn', 'meko_open_conversation', 'meko_recall', 'meko_remember']);
  });

  it('reports a rejected key without retrying', async () => {
    // The real MCP client against a server that answers 401, as Meko does for a bad key.
    const server: Server = createServer((_req, res) => {
      res.writeHead(401, { 'Content-Type': 'application/json' });
      res.end('{"error":"invalid_token"}');
    });
    await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
    const { port } = server.address() as AddressInfo;
    try {
      const client = new MekoClient('bad-key', `http://127.0.0.1:${port}/mcp`);
      const err = (await client.call('datapack_list', {}).catch((e: unknown) => e)) as ApplicationFailure;
      expect(err).toBeInstanceOf(ApplicationFailure);
      expect(err.nonRetryable).toBe(true);
      expect(err.message).toContain('Meko rejected the API key');
    } finally {
      server.close();
    }
  });

  it('does not retry an unknown datapack', () => {
    const err = toolError('context_search', 'datapack dp-9 not found', 'dp-9');
    expect(err.nonRetryable).toBe(true);
    expect(err.message).toContain('dp-9');
    expect(err.message).toContain('https://cloud.mekodata.ai');
  });

  it('retries other tool errors', () => {
    expect(toolError('memory_add', 'temporary failure', 'dp-1').nonRetryable).toBe(false);
  });
});
