// The four Meko activities. Each is safe under Temporal's retries by default.
import { Context } from '@temporalio/activity';
import type { Caller } from './client';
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

/** The readable text in a Meko answer, whatever its shape, in order and without duplicates. */
export function texts(found: unknown): string[] {
  const out: string[] = [];
  const walk = (node: unknown): void => {
    if (Array.isArray(node)) {
      node.forEach(walk);
    } else if (node && typeof node === 'object') {
      for (const [k, v] of Object.entries(node)) {
        if ((k === 'memory' || k === 'text' || k === 'content') && typeof v === 'string') out.push(v);
        else walk(v);
      }
    }
  };
  walk(found);
  return [...new Set(out)];
}

/** The running workflow's ID. Activities can also run outside a workflow, where there is none. */
function workflowId(what: string): string {
  const id = Context.current().info.workflowExecution?.workflowId;
  if (!id) throw new Error(`${what} is required when the activity is not run by a workflow`);
  return id;
}

const normalise = (s: string): string => s.toLowerCase().split(/\s+/).filter(Boolean).join(' ').replace(/[. ]+$/, '');

export interface MekoActivitiesOptions {
  call: Caller;
  datapackId: string;
  agentId: string;
}

/**
 * Activities bound to one datapack and agent. Settings live in the closure, not in
 * globals, so one worker process can serve several datapacks.
 */
export function createMekoActivities({ call, datapackId, agentId }: MekoActivitiesOptions) {
  if (!datapackId) throw new Error('datapackId is required: copy it from https://cloud.mekodata.ai');
  if (!agentId) throw new Error('agentId is required: it records which agent wrote each memory and conversation');

  const scope = (conversationId?: string): Record<string, unknown> => ({
    datapack_id: datapackId,
    agent_id: agentId,
    ...(conversationId ? { conversation_id: conversationId } : {}),
  });

  return {
    async [OPEN_CONVERSATION](req: OpenConversationInput): Promise<string> {
      const created = (await call('conversation_create', {
        ...scope(),
        title: req.title,
        session_id: req.sessionId || workflowId('sessionId'),
      })) as Record<string, unknown> | undefined;
      const id = created && typeof created === 'object' ? created.id ?? created.conversation_id : undefined;
      if (!id) throw new Error(`Meko conversation_create returned no id: ${JSON.stringify(created)}`);
      return String(id);
    },

    async [RECALL](req: RecallInput): Promise<string[]> {
      const found = await call('context_search', { ...scope(req.conversationId), query: req.query });
      return texts(found).slice(0, Math.max(req.limit ?? 5, 0));
    },

    async [ADD_TURN](req: AddTurnInput): Promise<void> {
      await call('conversation_add_message', {
        ...scope(req.conversationId),
        input: req.input,
        output: req.output,
        seed: req.seed || `${workflowId('seed')}:${Context.current().info.activityId}`,
      });
    },

    async [REMEMBER](req: RememberInput): Promise<boolean> {
      if (req.skipIfKnown ?? true) {
        const found = await call('memory_search', { ...scope(req.conversationId), query: req.text });
        const wanted = normalise(req.text);
        if (texts(found).some((t) => normalise(t) === wanted)) return false;
      }
      await call('memory_add', { ...scope(req.conversationId), text: req.text });
      return true;
    },
  };
}

export type MekoActivities = ReturnType<typeof createMekoActivities>;
