# Temporal × Meko: an incident-response agent that survives crashes and learns

A small, runnable example of an AI-style agent that handles production alerts
(for example, *"checkout-api p99 latency above 2s"*).

- **Temporal** makes sure the agent **finishes** every alert, even if it crashes halfway.
- **Meko** gives the agent a **memory**, so the second time the same problem
  happens, it already knows what fixed it last time.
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
| **Worker** | The cook. Picks up orders from the board and runs the recipe. Replaceable: if one dies, another continues. | `incident_worker.py` |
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

[Meko](https://mekodata.ai) is a **persistent memory layer for AI agents**. Agents
talk to it over [MCP](https://modelcontextprotocol.io) (Model Context Protocol).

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
    S1 --> S2[2. Pick a fix, marked 'seen before' if Meko found a match]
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
| 2 | `diagnose` | Nothing yet: a **placeholder fix** (see [Limitations](#10-limitations-and-next-steps)) |
| 3 | (inside the workflow) | Waits for a Temporal **signal**, with a durable **timer** |
| 4 | `apply_fix` | Nothing: **simulated**, never changes a real system |
| 5 | `save_conversation` | Meko `conversation_add_message` |
| 6 | `save_lesson` | Meko `memory_add` |

## 5. Repository layout

```
.
├── README.md
├── requirements.txt
├── hello_world/            # Stage 0: the smallest possible Temporal example
│   ├── hello.py            #   one workflow, one activity
│   ├── worker.py           #   the worker
│   └── start.py            #   the starter
├── incident.py             # The incident WORKFLOW (steps in order, approval wait)
├── activities.py           # The ACTIVITIES (the steps that do real work, incl. Meko calls)
├── incident_worker.py      # Worker for the incident workflow
├── start_incident.py       # Raise an alert:        python start_incident.py INC-1
├── approve.py              # Talk to a running one: python approve.py INC-1 status|approve|reject
├── meko.py                 # Tiny helper that calls Meko MCP tools
├── meko_check.py           # Check your Meko key works (lists datapacks, read-only)
└── meko_memories.py        # List memories in your datapack (read-only)
```

## 6. Setup

You need: macOS or Linux, Python 3.10+, and a Meko account.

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
git clone <this repo> temporal-meko
cd temporal-meko
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run `source .venv/bin/activate` in **every** new terminal tab you use below.

### 6.3 Set up Meko

1. Log in to **https://cloud.mekodata.ai**.
2. **Create a datapack**, e.g. `temporal-incident-agent`. Starting with an empty
   one makes the demo clearer: the first alert finds nothing.
3. **Create an API key** under *Settings → API Keys*. Copy it; it is shown once.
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

Keys are only read from environment variables. Nothing secret is stored in
this repo.

## 7. Run it

You'll use **four terminal tabs**:

| Tab | Runs | Needs Meko env vars? |
|---|---|---|
| 1. Server | `temporal server start-dev` | No |
| 2. Worker | `python incident_worker.py` | **Yes** |
| 3. Starter | `python start_incident.py ...` | No |
| 4. Approver | `python approve.py ...`, `python meko_memories.py` | Only for `meko_memories.py` |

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

### 7.2 Act 1: the first alert (empty memory)

**Tab 2, start the worker:**

```bash
python incident_worker.py
# Incident worker started. Waiting for alerts... (Ctrl+C to stop)
```

**Tab 3, raise an alert:**

```bash
python start_incident.py INC-1
```

**Tab 2 shows** steps 0–2, then goes quiet:

```
[step 0] open_conversation: conversation <id>
[step 1] recall_context: Meko found nothing
[step 2] diagnose: thinking about 'p99 latency above 2s'
```

The workflow is now **waiting for approval**. Tab 3 is waiting too.

**Tab 4, check its status (a Temporal query):**

```bash
python approve.py INC-1 status
# Status: step 3: WAITING FOR APPROVAL of '(fake) Redis connection pool exhausted; raise the pool size'
```

**Tab 4, approve (a Temporal signal):**

```bash
python approve.py INC-1 approve
```

**Tab 2 shows** steps 4–6:

```
[step 4] apply_fix: done
[step 5] save_conversation: saved
[step 6] save_lesson: remembering: Incident INC-1 on checkout-api ... was caused by: Redis connection pool exhausted; raise the pool size. That fix resolved it.
[step 6] save_lesson: saved
```

**Tab 3 prints** `Result: INC-1 resolved by <you>: ...`.

### 7.3 Act 2: the same problem again, with a crash

Wait about a minute, so Meko finishes processing the new memory.

**Tab 3:**

```bash
python start_incident.py INC-2
```

**Tab 2 shows** that Meko remembered:

```
[step 1] recall_context: Meko found 3 item(s):
           - Incident INC-1 on checkout-api ... Redis connection pool exhausted ...
           - ...
[step 2] diagnose: thinking about 'p99 latency above 2s'
```

**Tab 4:**

```bash
python approve.py INC-2 status
# Status: step 3: WAITING FOR APPROVAL of '(fake) seen before, same as last time: Redis connection pool exhausted; raise the pool size'
```

**Now crash it.** In tab 2 press **Ctrl+C**. The worker is dead (a
`KeyboardInterrupt` traceback is normal). In the Web UI, `incident-INC-2` is
still **Running**.

> While no worker is running, `approve.py INC-2 status` fails with
> `no poller seen for task queue recently, worker may be down`. That's expected:
> a query needs a live worker to answer. The workflow itself is safe on the server.

**Restart the worker** in tab 2:

```bash
python incident_worker.py
```

Steps 0, 1 and 2 do **not** run again: no second Meko conversation, no second
Meko search. Temporal already stored their results, including what Meko returned.

**Tab 4, approve:**

```bash
python approve.py INC-2 approve
```

**Tab 2 shows** steps 4–6. Step 6 sees that Meko already has this lesson:

```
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

**The workflow makes no network calls.** Temporal replays workflow code to
rebuild its state, so it must be deterministic. All Meko calls live in
activities. `incident.py` imports them inside
`workflow.unsafe.imports_passed_through()` so the workflow sandbox doesn't
re-check network libraries.

**Every Meko MCP call needs a `conversation_id`**, even read-only ones like
`datapack_list`. The read-only helper scripts pass a fixed one.

**`agent_id`.** All reads and writes use `agent_id = "temporal-incident-agent"`,
so this agent's memories stay together and separate from other agents using
the same datapack.

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `MEKO_API_KEY is not set in this terminal` | `export` it in **this** tab. Environment variables are per tab. |
| `MEKO_DATAPACK_ID is not set` | Run `python meko_check.py`, copy your `datapack_id`, and `export` it. |
| `no poller seen for task queue recently, worker may be down` | No worker is running. Start `python incident_worker.py`. |
| Starter tab "hangs" | Normal: it waits until the workflow finishes, i.e. until you approve or reject. |
| Second alert says `Meko found nothing` | Meko processes new memories asynchronously. Wait a minute and run another alert. |
| Changed the code, but the old behavior still runs | Restart the worker. It only loads code at start. |
| Changed the workflow's steps while an alert was still running | That alert may fail to resume (Temporal replays the old history). Finish or terminate in-flight alerts before changing `incident.py`. |

## 10. Limitations and next steps

- **Step 2 uses a placeholder fix.** It always picks the same fix, and only
  marks it *"seen before"* when Meko returned a matching lesson. The next step is
  to call an LLM here, giving it what Meko returned in step 1, so it can choose
  the fix itself. Because it is an activity, Temporal will store the LLM's answer,
  and a crash won't trigger a second (paid) LLM call.
- **Step 4 is simulated.** The demo never changes a real system.
- Runs against a **local** Temporal dev server. For production, point the client
  at a Temporal cluster or Temporal Cloud.
