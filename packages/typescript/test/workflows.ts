// A workflow that uses only the package's workflow helpers. Bundled by the test
// worker, so it also proves "/workflow" is safe inside Temporal's sandbox.
import * as meko from '../src/workflow';

export async function agent(alert: string): Promise<{ conv: string; context: string[]; saved: boolean }> {
  const conv = await meko.openConversation(`alert: ${alert}`);
  const context = await meko.recall(`What fixed ${alert} before?`, { conversationId: conv });
  await meko.addTurn(conv, { input: alert, output: 'restarted the pool' });
  const saved = await meko.remember(`${alert} was fixed by restarting the pool`, { conversationId: conv });
  return { conv, context, saved };
}
