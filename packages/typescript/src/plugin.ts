// MekoPlugin: registers the four Meko activities on a Temporal worker.
import { SimplePlugin } from '@temporalio/plugin';
import { createMekoActivities, type MekoActivities } from './activities';
import { DEFAULT_URL, MekoClient, resolveApiKey } from './client';
import { VERSION } from './version';

export interface MekoPluginOptions {
  datapackId: string;
  agentId: string;
  /** Defaults to the MEKO_API_KEY environment variable. */
  apiKey?: string;
  url?: string;
}

/**
 * Add to a worker: `Worker.create({ ..., plugins: [new MekoPlugin({ datapackId, agentId })] })`.
 *
 * The key is checked here, so a worker without one fails at start instead of on
 * the first workflow.
 */
export class MekoPlugin extends SimplePlugin {
  readonly meko: MekoActivities;

  constructor({ datapackId, agentId, apiKey, url = DEFAULT_URL }: MekoPluginOptions) {
    const client = new MekoClient(resolveApiKey(apiKey), url);
    const meko = createMekoActivities({ call: client.call, datapackId, agentId });
    super({ name: 'temporal-meko', version: VERSION, activities: meko });
    this.meko = meko;
  }
}
