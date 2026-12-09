// Workflow-side helpers, imported as "@yugabytedb/temporal-meko/workflow". Each runs
// one Meko activity with sensible defaults. They hold no state and only proxy
// activities, so workflows stay deterministic. Pass ActivityOptions to override
// the timeout, retry policy or task queue.
import { proxyActivities, type ActivityOptions } from '@temporalio/workflow';
import {
  ADD_TURN,
  OPEN_CONVERSATION,
  RECALL,
  REMEMBER,
  type AddTurnInput,
  type OpenConversationInput,
  type RecallInput,
  type RememberInput,
} from './types';

export * from './types';

export const DEFAULTS: ActivityOptions = {
  startToCloseTimeout: '60 seconds',
  retry: { maximumAttempts: 5, maximumInterval: '30 seconds' },
};

type Acts = {
  [OPEN_CONVERSATION](req: OpenConversationInput): Promise<string>;
  [RECALL](req: RecallInput): Promise<string[]>;
  [ADD_TURN](req: AddTurnInput): Promise<void>;
  [REMEMBER](req: RememberInput): Promise<boolean>;
};

const acts = (opts?: ActivityOptions) => proxyActivities<Acts>({ ...DEFAULTS, ...opts });

export function openConversation(title: string, o: { sessionId?: string } & ActivityOptions = {}): Promise<string> {
  const { sessionId, ...opts } = o;
  return acts(opts)[OPEN_CONVERSATION]({ title, sessionId });
}

export function recall(
  query: string,
  o: { conversationId?: string; limit?: number } & ActivityOptions = {},
): Promise<string[]> {
  const { conversationId, limit, ...opts } = o;
  return acts(opts)[RECALL]({ query, conversationId, limit });
}

export function addTurn(
  conversationId: string,
  o: { input: string; output: string; seed?: string } & ActivityOptions,
): Promise<void> {
  const { input, output, seed, ...opts } = o;
  return acts(opts)[ADD_TURN]({ conversationId, input, output, seed });
}

export function remember(
  text: string,
  o: { conversationId?: string; skipIfKnown?: boolean } & ActivityOptions = {},
): Promise<boolean> {
  const { conversationId, skipIfKnown, ...opts } = o;
  return acts(opts)[REMEMBER]({ text, conversationId, skipIfKnown });
}
