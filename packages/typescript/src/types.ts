// Activity names and inputs. No imports, so workflow code can use them inside
// Temporal's workflow sandbox. Each activity takes one object, so a field can be
// added later without breaking workflows that are already running.

export const OPEN_CONVERSATION = 'meko_open_conversation';
export const RECALL = 'meko_recall';
export const ADD_TURN = 'meko_add_turn';
export const REMEMBER = 'meko_remember';

export interface OpenConversationInput {
  title: string;
  /** Defaults to the workflow ID, so a retry reuses the same conversation. */
  sessionId?: string;
}

export interface RecallInput {
  query: string;
  conversationId?: string;
  /** At most this many texts, duplicates removed. Default 5. */
  limit?: number;
}

export interface AddTurnInput {
  conversationId: string;
  input: string;
  output: string;
  /** Defaults to "<workflow id>:<activity id>", which a retry keeps, so the message is stored once. */
  seed?: string;
}

export interface RememberInput {
  text: string;
  conversationId?: string;
  /** Meko does not merge near-duplicate memories, so by default an exact (normalised) match is not saved again. */
  skipIfKnown?: boolean;
}
