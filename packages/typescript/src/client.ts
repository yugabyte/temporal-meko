// The Meko MCP client the activities use: one call per tool, and errors that say
// what to do about them.
import { ApplicationFailure } from '@temporalio/common';
import { VERSION } from './version';

export const DEFAULT_URL = 'https://mcp.mekodata.ai/mcp';
export const SIGNUP_URL = 'https://cloud.mekodata.ai';

export const MISSING_KEY =
  'MEKO_API_KEY is not set. Create a free account at https://cloud.mekodata.ai, ' +
  'then generate a key under Settings → API Keys.';
export const REJECTED_KEY =
  'Meko rejected the API key. Generate a new one at https://cloud.mekodata.ai (Settings → API Keys).';

export type Caller = (tool: string, args: Record<string, unknown>) => Promise<unknown>;

export function resolveApiKey(apiKey?: string): string {
  const key = apiKey || process.env.MEKO_API_KEY || '';
  if (!key) throw new Error(MISSING_KEY);
  return key;
}

export function toolError(tool: string, text: string, datapackId: string): ApplicationFailure {
  const lowered = text.toLowerCase();
  if (lowered.includes('datapack') && (lowered.includes('not found') || lowered.includes('does not exist'))) {
    return ApplicationFailure.nonRetryable(
      `Datapack ${datapackId} was not found for this API key. Create one, or copy its ID, at ${SIGNUP_URL}. ` +
        `(Meko ${tool}: ${text})`,
      'MekoDatapackNotFound',
    );
  }
  return ApplicationFailure.retryable(`Meko ${tool} failed: ${text}`, 'MekoToolError');
}

/**
 * Calls Meko's MCP tools over streamable HTTP. The key never leaves this object:
 * it is not logged, and it never enters workflow history.
 */
export class MekoClient {
  constructor(
    private readonly apiKey: string,
    private readonly url: string = DEFAULT_URL,
  ) {}

  call: Caller = async (tool, args) => {
    // Loaded here, not at module level, so code that imports the package's types
    // never pulls the HTTP stack into Temporal's workflow sandbox.
    const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
    const { StreamableHTTPClientTransport } = await import('@modelcontextprotocol/sdk/client/streamableHttp.js');

    // The MCP client can surface Meko's HTTP 401 as a generic error, so note the
    // status here to tell a rejected key from a transient failure.
    let refused = false;
    const noting: typeof fetch = async (input, init) => {
      const res = await fetch(input, init);
      if (res.status === 401 || res.status === 403) refused = true;
      return res;
    };
    const transport = new StreamableHTTPClientTransport(new URL(this.url), {
      requestInit: { headers: { Authorization: `Bearer ${this.apiKey}` } },
      fetch: noting,
    });
    const client = new Client({ name: 'temporal-meko', version: VERSION });
    let result: { content?: unknown; isError?: boolean };
    try {
      await client.connect(transport);
      result = (await client.callTool({ name: tool, arguments: args })) as typeof result;
    } catch (err) {
      if (refused) throw ApplicationFailure.nonRetryable(REJECTED_KEY, 'MekoUnauthorized');
      throw err;
    } finally {
      await client.close().catch(() => undefined);
    }
    const content = Array.isArray(result.content) ? result.content : [];
    const text = content.map((c: { text?: unknown }) => (typeof c?.text === 'string' ? c.text : '')).join('');
    if (result.isError) throw toolError(tool, text, String(args.datapack_id ?? ''));
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  };
}
