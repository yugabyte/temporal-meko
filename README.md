# Temporal × Meko: an incident-response agent that survives crashes and learns

A small, runnable example of an AI agent that handles production alerts
(for example, *"checkout-api p99 latency above 2s"*).

- **An LLM** (OpenAI or Anthropic Claude) diagnoses the alert and proposes a fix.
- **Temporal** makes sure the agent **finishes** every alert, even if it crashes
  halfway, and never pays for the same LLM call twice.
- **Meko** gives the agent a **memory**, so the second time the same problem
  happens, the LLM sees what fixed it last time.
- A **human approves** every fix before it is applied.

> In short: **Meko remembers across alerts. Temporal remembers progress within
> an alert, even through crashes.**

---

## Contents

1. [What Temporal is](#1-what-temporal-is)
2. [What Meko is](#2-what-meko-is)
3. [How Meko helps Temporal](#3-how-meko-helps-temporal)
4. [What the agent does](#4-what-the-agent-does)
5. [Repository layout](#5-repository-layout)
6. [Setup](#6-setup)
7. [Run it](#7-run-it)
8. [Design notes](#8-design-notes)
9. [Troubleshooting](#9-troubleshooting)
10. [Limitations and next steps](#10-limitations-and-next-steps)

---

## 1. What Temporal is

[Temporal](https://temporal.io) runs long, multi-step processes **reliably**.
You write the steps as normal code; Temporal records the result of every step
as it finishes. If the process crashes, it restarts **from the step it was on**,
not from the beginning, and the finished steps are never run again.

Think of a restaurant:

| Temporal piece | Restaurant analogy | In this repo |
|---|---|---|
| **Server** | The order board. It remembers every order and how far along it is. | `temporal server start-dev` |
| **Workflow** | The recipe: which steps, in what order. Must be deterministic (no network calls). | `incident.py` |
| **Activity** | One step that does real work (calls an API, a database, an LLM). Can fail and be retried. | `activities.py` |
| **Worker** | The cook. Picks up orders from the board and runs the recipe. Replaceable: if one dies, another continues. | `incident_resolution_agent.py` |
| **Starter / client** | The waiter. Puts a new order on the board. | `start_incident.py` |
| **Signal** | A message sent *into* a running workflow ("approved!"). | `approve.py ... approve` |
| **Query** | A question asked *of* a running workflow ("what are you doing?"). | `approve.py ... status` |

The key behavior:

- A **finished** activity is never re-run. Its result is stored on the server.
- The activity that was **in progress** during a crash is retried from its start
  (after its timeout, 60s here).
- A workflow that is **waiting** (for a signal or a timer) keeps waiting on the
  server, even if no worker is running at all.

## 2. What Meko is

[Meko](https://mekodata.ai) is the **context engine for AI agents**. It records an
agent's execution (facts, full conversations and documents) and returns the relevant
context when the agent asks. Agents talk to it over [MCP](https://modelcontextprotocol.io) (Model Context Protocol).

- A **datapack** is an isolated workspace. Each has its own memories,
  conversations and knowledge base.
- **Conversations** store the full record of what happened
  (`conversation_create`, `conversation_add_message`). Meko also extracts facts
  from them automatically.
- **Memories** are short durable facts (`memory_add`).
- **`context_search`** searches memories, conversations and the knowledge base
  in one call.

Meko does **not** make decisions. It stores what the agent saves and returns it
when the agent searches.

## 3. How Meko helps Temporal

Temporal and Meko each remember something different:

| | Temporal | Meko |
|---|---|---|
| Remembers | Progress **inside one alert**: which steps finished, and their results | Knowledge **across alerts**: what happened before and what fixed it |
| Survives | Worker crashes and restarts | Separate runs, days or weeks apart |
| Without it | A crash loses the work, or redoes it (duplicate API calls, duplicate LLM cost) | Every alert starts from zero, even a problem solved last week |

Together: **a crash doesn't lose the work, and a repeat problem doesn't start
from zero.**

Temporal workflow state should also stay small (payload limits are around
2 MB per item). So the agent keeps the bulky context in Meko and passes only
short strings and IDs through Temporal.

## 4. What the agent does

For each alert, the workflow runs these steps:

```mermaid
flowchart TD
    A[Alert arrives] --> S0[0. Open a Meko conversation for this alert]
    S0 --> S1[1. Search Meko: seen this before? what fixed it?]
    S1 --> S2[2. LLM diagnoses, using what Meko returned: NEW or SEEN BEFORE]
    S2 --> S3{3. Wait for a human<br/>approve / reject / 10 min timeout}
    S3 -- approved --> S4[4. Apply the fix - simulated]
    S3 -- rejected or timeout --> X[Stop, nothing applied]
    S4 --> S5[5. Save the full record to the Meko conversation]
    S5 --> S6[6. Save a one-line lesson to Meko, unless Meko already had it]
```

| Step | Activity | Talks to |
|---|---|---|
| 0 | `open_conversation` | Meko `conversation_create` |
| 1 | `recall_context` | Meko `context_search` |
| 2 | `diagnose` | The **LLM** (`llm.py`): OpenAI or Anthropic, whichever key is set |
| 3 | (inside the workflow) | Waits for a Temporal **signal**, with a durable **timer** |
| 4 | `apply_fix` | Nothing: **simulated**, never changes a real system |
| 5 | `save_conversation` | Meko `conversation_add_message` |
| 6 | `save_lesson` | Meko `memory_add` |

Step 2 gives the LLM the alert plus everything step 1 recalled, and asks for one
line:

- `NEW: <cause>; <fix>` when no past incident matches, or
- `SEEN BEFORE: <cause>; <fix>` when one does.

Step 6 saves a lesson only for a `NEW` answer, so a repeat problem doesn't pile
up duplicate lessons.

## 5. Repository layout

```
.
├── README.md
├── AGENTS.md               # For a coding agent running or changing this demo
├── requirements.txt
├── docs/images/            # Screenshots used in this README
├── hello_world/            # Stage 0: the smallest possible Temporal example
│   ├── hello.py            #   one workflow, one activity
│   ├── worker.py           #   the worker
│   └── start.py            #   the starter
├── incident.py             # The incident WORKFLOW (steps in order, approval wait)
├── activities.py           # The ACTIVITIES (the steps that do real work; Meko steps call temporal-meko)
├── llm.py                  # Step 2's LLM call: OpenAI or Anthropic, picked by which key is set
├── incident_resolution_agent.py  # The agent: the worker that runs the incident workflow
├── start_incident.py       # Raise an alert:        python start_incident.py INC-1
├── approve.py              # Talk to a running one: python approve.py INC-1 status|approve|reject
├── meko.py                 # Tiny helper the two read-only scripts below use to call Meko
├── meko_check.py           # Check your Meko key works (lists datapacks, read-only)
├── meko_memories.py        # List memories in your datapack (read-only)
└── packages/
    ├── API.md              # The package API and release plan
    ├── python/             # temporal-meko on PyPI: Meko memory for any Temporal worker
    └── typescript/         # @yugabytedb/temporal-meko on npm: the same for TypeScript workers
```

The demo's Meko steps use [`temporal-meko`](https://pypi.org/project/temporal-meko/)
from PyPI. Its source is `packages/python/`, and the demo is its end-to-end test. To add Meko memory to your
own worker, see its README: [Python](packages/python/README.md) or
[TypeScript](packages/typescript/README.md).

## 6. Setup

You need:

- macOS or Linux, and Python 3.10+
- a **Meko** account (memory)
- an **LLM API key**: **OpenAI** or **Anthropic** (diagnosis)

### 6.1 Install and start Temporal (local dev server)

```bash
brew install temporal          # or see https://docs.temporal.io/cli
temporal --version             # tested with 1.10.1

temporal server start-dev      # leave this running in its own terminal tab
```

The Temporal Web UI is now at **http://localhost:8233**. Everything you run will
show up there.

### 6.2 Python environment

```bash
git clone https://github.com/yugabyte/temporal-meko.git
cd temporal-meko
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run `source .venv/bin/activate` in **every** new terminal tab you use below.

### 6.3 Set up Meko

1. Sign up or log in at **https://cloud.mekodata.ai**. The free plan needs no credit card.
2. **Create a datapack**, e.g. `temporal-incident-agent`. Starting with an empty
   one makes the demo clearer: the first alert finds nothing.

   ![A fresh, empty Meko datapack](docs/images/meko-datapack.png)

3. **Create an API key** under *Settings → API Keys → Generate API key*. Copy it;
   it is shown once.

   ![Generating a Meko API key in Settings](docs/images/meko-api-key.png)

4. In each terminal tab that runs Meko code, set:

   ```bash
   export MEKO_API_KEY=<your key>        # never commit this
   ```

5. Check the key works and find your datapack ID:

   ```bash
   python meko_check.py
   ```

   You'll see your datapacks as JSON. Copy the `datapack_id` of the one you created:

   ```bash
   export MEKO_DATAPACK_ID=<datapack_id>
   ```

### 6.4 Set an LLM key

Step 2 calls an LLM. Set **one** of these in the worker's terminal tab:

```bash
export OPENAI_API_KEY=<your key>       # OpenAI    (model: gpt-4o-mini; override with OPENAI_MODEL)
# or
export ANTHROPIC_API_KEY=<your key>    # Anthropic (model: claude-opus-5-5; override with ANTHROPIC_MODEL)
```

If both are set, Anthropic is used. The worker refuses to start with neither.

A full demo makes two short LLM calls and costs a few cents. For a throwaway
test, create a key with a **short expiry** and only the permission to call
models, and **delete it** afterwards (then `unset` the variable).

Keys are only read from environment variables. Nothing secret is stored in
this repo.

## 7. Run it

You'll use **four terminal tabs**:

| Tab | Runs | Needs keys? |
|---|---|---|
| 1. Server | `temporal server start-dev` | No |
| 2. Agent (worker) | `python incident_resolution_agent.py` | **Yes**: `MEKO_API_KEY`, `MEKO_DATAPACK_ID`, and an LLM key |
| 3. Starter | `python start_incident.py ...` | No |
| 4. Approver | `python approve.py ...`, `python meko_memories.py` | Meko keys, only for `meko_memories.py` |

### 7.1 Stage 0 (optional): hello world and your first crash

The smallest example, to see Temporal's core idea on its own.

```bash
cd hello_world
python worker.py                 # tab 2
python start.py Alice            # tab 3 -> "Result: Hello, Alice!"
```

Now crash it: run `python start.py Crash`, and while the activity is sleeping
(10s), press **Ctrl+C** in the worker tab. Restart the worker with
`python worker.py`. After the activity's timeout (30s) it is retried, and the
starter tab still gets its result. The workflow was never lost.

Go back up with `cd ..` before continuing.

### 7.2 Act 1: the first alert (empty memory), with a crash

**Tab 2, start the agent:**

```bash
python incident_resolution_agent.py
# Incident resolution agent started (LLM: openai). Waiting for alerts... (Ctrl+C to stop)
```

**Tab 3, raise an alert:**

```bash
python start_incident.py INC-1
```

**Tab 2 shows** steps 0–2, then goes quiet. Meko is empty, so the LLM works it
out from scratch (its wording will differ from run to run):

```
[step 0] open_conversation: conversation <id>
[step 1] recall_context: Meko found nothing
[step 2] diagnose: asking the LLM (openai) about 'p99 latency above 2s'
[step 2] diagnose: NEW: database query performance degradation; optimize slow queries and evaluate indexing.
```

The workflow is now **waiting for approval**. Tab 3 is waiting too.

**Tab 4, check its status (a Temporal query):**

```bash
python approve.py INC-1 status
# Status: step 3: WAITING FOR APPROVAL of 'NEW: database query performance degradation; ...'
```

**Now crash it.** In tab 2 press **Ctrl+C**. The worker is dead (a
`KeyboardInterrupt` traceback is normal). In the Web UI, `incident-INC-1` is
still **Running**.

> While no worker is running, `approve.py INC-1 status` fails with
> `no poller seen for task queue recently, worker may be down`. That's expected:
> a query needs a live worker to answer. The workflow itself is safe on the server.

**Restart the worker** in tab 2:

```bash
python incident_resolution_agent.py
```

Only the `Incident resolution agent started` line prints. **No `[step 2]` line: the LLM is
not called again**, so there is no second charge. Temporal already stored the
results of steps 0–2, including the LLM's answer and what Meko returned.

**Tab 4, approve (a Temporal signal):**

```bash
python approve.py INC-1 approve
```

**Tab 2 shows** steps 4–6. The answer was `NEW`, so step 6 saves the lesson:

```
[step 4] apply_fix: applying 'NEW: database query performance degradation; ...' (simulated, takes 10 seconds)
[step 4] apply_fix: done
[step 5] save_conversation: saved
[step 6] save_lesson: remembering: Incident INC-1 on checkout-api (p99 latency above 2s) was caused by: database query performance degradation; optimize slow queries and evaluate indexing. That fix resolved it.
[step 6] save_lesson: saved
```

**Tab 3 prints** `Result: INC-1 resolved by <you>: ...`.

### 7.3 Act 2: the same problem again

Wait about a minute, so Meko finishes processing the new memory.

**Tab 3:**

```bash
python start_incident.py INC-2
```

**Tab 2 shows** that Meko remembered, and the LLM used it:

```
[step 1] recall_context: Meko found 3 item(s):
           - Incident INC-1 on checkout-api (p99 latency above 2s) was caused by: database query performance degradation; ...
           - ...
[step 2] diagnose: asking the LLM (openai) about 'p99 latency above 2s'
[step 2] diagnose: SEEN BEFORE: database query performance degradation; optimize slow queries and evaluate indexing.
```

**Tab 4, approve:**

```bash
python approve.py INC-2 approve
```

**Tab 2 shows** steps 4–6. The answer was `SEEN BEFORE`, so no duplicate lesson
is saved:

```
[step 5] save_conversation: saved
[step 6] save_lesson: lesson already known, not saving again
```

### 7.4 See what Meko stored

**Tab 4** (with `MEKO_API_KEY` and `MEKO_DATAPACK_ID` set):

```bash
python meko_memories.py
```

You'll see the lesson saved by the agent, plus facts Meko extracted on its own
from each alert's conversation (e.g. *"the user reported ALERT INC-1 affecting
the checkout-api service..."*). You can also browse the datapack's
conversations and memories in the Meko Cloud UI.

Each alert is one conversation: the alert, then the agent's record of the
LLM's diagnosis, who approved it, and the outcome. Meko also shows the memories
it extracted from it.

![An alert's conversation in Meko: the LLM's NEW diagnosis, approval and outcome](docs/images/meko-conversation.png)

### 7.5 Other paths to try

```bash
python start_incident.py INC-3 && python approve.py INC-3 reject   # rejected: steps 4-6 never run
```

If nobody approves within 10 minutes, the workflow ends with
`NOT fixed: nobody approved within 0:10:00`.

## 8. Design notes

**One Meko conversation per alert.** Step 0 creates it, and every later step
writes into that same conversation, so each alert's record is kept separately.

**Retry-safe Meko writes.** Activities can be retried, so every write is made
safe to repeat:

| Write | How a retry avoids a duplicate |
|---|---|
| `conversation_create` | `session_id` = the Temporal workflow ID, so a retry returns the same conversation |
| `conversation_add_message` | a fixed `seed` (`<workflow ID>:turn-1`), so the message ID is the same on retry |
| `memory_add` | Has no dedup key, and Meko does not merge near-duplicate memories. So step 6 checks what step 1 recalled and **skips saving** a lesson Meko already has. |

**The LLM is called once per alert.** `diagnose` is an activity, so Temporal
stores its answer when it finishes. A crash after that (for example during the
approval wait) resumes with the stored answer instead of calling the LLM again.
If the call itself fails (a timeout, a 5xx), Temporal retries the activity, up
to 5 attempts.

**The LLM answers in a fixed shape.** `llm.py` asks for one line starting with
`NEW: ` or `SEEN BEFORE: `, and prefixes `NEW: ` if the model drifts from that,
so later steps can rely on it. Step 6 uses the label to decide whether to save
a lesson, rather than comparing the LLM's wording with what Meko recalled.

**The workflow makes no network calls.** Temporal replays workflow code to
rebuild its state, so it must be deterministic. All Meko and LLM calls live
in activities. `incident.py` imports them inside
`workflow.unsafe.imports_passed_through()` so the workflow sandbox doesn't
re-check network libraries.

**Every Meko MCP call needs a `conversation_id`**, even read-only ones like
`datapack_list`. The read-only helper scripts pass a fixed one.

**`agent_id`.** All reads and writes use `agent_id = "temporal-incident-agent"`,
which records which agent wrote each memory and conversation. It doesn't filter
recall: a search returns memories from every agent under the same API key.

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `MEKO_API_KEY is not set in this terminal` | `export` it in **this** tab. Environment variables are per tab. |
| `MEKO_DATAPACK_ID is not set` | Run `python meko_check.py`, copy your `datapack_id`, and `export` it. |
| `set OPENAI_API_KEY or ANTHROPIC_API_KEY in this terminal` | Set an LLM key in the worker's tab (see [6.4](#64-set-an-llm-key)). |
| Step 2 fails with a model-not-found or 404 error | The default model isn't available to your key. Set `OPENAI_MODEL` (or `ANTHROPIC_MODEL`) to one it can use, and restart the worker. |
| Step 2 fails with 401 / authentication | The key is wrong, expired or deleted. Create a new one and `export` it again. |
| `no poller seen for task queue recently, worker may be down` | No worker is running. Start `python incident_resolution_agent.py`. |
| Starter tab "hangs" | Normal: it waits until the workflow finishes, i.e. until you approve or reject. |
| Second alert says `Meko found nothing` | Meko processes new memories asynchronously. Wait a minute and run another alert. |
| Changed the code, but the old behavior still runs | Restart the worker. It only loads code at start. |
| Changed the workflow's steps while an alert was still running | That alert may fail to resume (Temporal replays the old history). Finish or terminate in-flight alerts before changing `incident.py`. |

## 10. Limitations and next steps

- **One-line diagnosis.** The LLM sees only the alert text and what Meko
  recalled; it has no metrics, logs or tools. Its answer is a suggestion for
  the human approving it, and its wording varies between runs.
- **Duplicate-lesson check relies on the LLM's label.** If the model calls a
  repeat problem `NEW`, a second, similar lesson is saved.
- **Step 4 is simulated.** The demo never changes a real system.
- Runs against a **local** Temporal dev server. For production, point the client
  at a Temporal cluster or Temporal Cloud.

## License

Apache 2.0. See [LICENSE](LICENSE).
