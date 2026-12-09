# AGENTS.md

Instructions for a coding agent (Claude Code, Cursor, Codex and similar) that is helping someone run or change this demo. Read the [README](README.md) for the full walkthrough. This file covers what an agent tends to get wrong.

## What this repo is

An incident-response agent built on Temporal (durable steps, crash recovery) and Meko (memory that lasts between workflows). One alert is one Temporal workflow with seven steps, defined in `incident.py`. Every call to Meko or the LLM is an activity in `activities.py`.

## Running the demo

The demo is four separate processes. Two run until stopped, so start them in the background, or ask the user to start them in their own terminals. Never block on them.

| Process | Command | Runs until stopped? | Needs |
|---|---|---|---|
| Temporal dev server | `temporal server start-dev` | Yes | Temporal CLI |
| The agent (a Temporal worker) | `python incident_resolution_agent.py` | Yes | `MEKO_API_KEY`, `MEKO_DATAPACK_ID`, and `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` |
| Raise an alert | `python start_incident.py INC-1` | Until the alert is approved or rejected | Nothing |
| Approve, reject or check status | `python approve.py INC-1 status\|approve\|reject` | No | Nothing |

Order:

1. Create the virtualenv and install `requirements.txt`. Activate it in every shell you start.
2. Start the Temporal server and wait until `localhost:7233` accepts connections.
3. Check the Meko key with `python meko_check.py`. It is read-only and lists the user's datapacks. Ask the user which `datapack_id` to use; don't pick one yourself.
4. Start the agent. It prints `Incident resolution agent started` when ready.
5. Raise an alert. `start_incident.py` waits for the whole workflow, including the approval, so run it in the background.
6. Check the alert's progress with `approve.py <id> status`.

An incident ID becomes the workflow ID (`INC-1` runs as `incident-INC-1`), so an alert for an ID that is still running fails to start. Use a fresh ID, such as `INC-3`, for each new alert.

## Rules

- **Approval belongs to a person.** Step 3 waits for a human. Don't run `approve.py ... approve` or `reject` unless the user tells you to approve or reject that alert.
- **Secrets stay in the environment.** Keys are read only from environment variables. Ask the user to `export` them. Never write a key to a file (including `.env`), commit one, or print one.
- **Meko writes are real.** Steps 0, 5 and 6 write to the user's datapack. Use the datapack the user chose, and don't delete datapacks, memories or conversations without asking.
- **The workflow must stay deterministic.** `incident.py` must not call the network, read the clock or use randomness. Put any new Meko, LLM or I/O call in an activity in `activities.py`, and register it in `incident_resolution_agent.py`.
- **Keep Meko writes retry-safe.** Temporal retries activities, so:
  - `conversation_create` keeps `session_id` = the workflow ID
  - `conversation_add_message` keeps a fixed `seed`
  - `memory_add` stays behind the "already known" check in `save_lesson`, because Meko doesn't merge near-duplicate memories
- **Keep `agent_id = "temporal-incident-agent"`** unless the user asks to change it. It records which agent wrote each memory and conversation; it doesn't separate recall, which searches every agent under the same API key.
- **Meko calls go through `temporal-meko`** (`packages/python/`). The demo installs the released version from PyPI (`requirements.txt`). After changing the package, run its tests (`cd packages/python && python -m pip install -e '.[test]' && python -m pytest`), and to run the demo on your change, `pip install -e packages/python` in the demo's virtualenv.
- **Restart the agent after changing code.** It loads code only at start.
- **Finish or terminate running alerts before changing `incident.py`.** Temporal replays a running workflow against its old history, and a changed step order breaks that replay.

## Checking that it worked

- First alert, empty datapack: step 1 prints `Meko found nothing`, and step 2 starts with `NEW:`.
- After approval, step 6 prints `remembering: ...`.
- Second alert with the same problem: step 1 prints `Meko found N item(s)`, including the first lesson, and step 2 starts with `SEEN BEFORE:`. If it still finds nothing, wait a minute: Meko stores new memories asynchronously.
- `python meko_memories.py` lists what the datapack holds. It is read-only.

The README's Troubleshooting table maps the common errors to their fixes, such as `no poller seen` and missing keys.

## Releasing temporal-meko (Python)

1. Bump `version` in `packages/python/pyproject.toml` in a PR, and merge it.
2. Tag the merge commit and push: `git tag python-v<version> && git push origin python-v<version>`. The tag must equal the version, or the workflow stops.
3. `.github/workflows/publish-python.yml` builds, tests and waits for approval in the `pypi` environment, then publishes through PyPI trusted publishing. No token is stored.
4. Check: `pip install temporal-meko==<version>` in a clean environment.

PyPI never accepts the same version twice, so a bad release is fixed with a new version, not a re-upload.

## Releasing @yugabytedb/temporal-meko (TypeScript)

1. Bump `version` in `packages/typescript/package.json` in a PR (`npm version --no-git-tag-version <version>` in that folder), and merge it.
2. Tag the merge commit and push: `git tag ts-v<version> && git push origin ts-v<version>`. The tag must equal the version, or the workflow stops.
3. `.github/workflows/publish-typescript.yml` builds, tests and waits for approval in the `npm` environment, then runs `npm publish --provenance`.
4. Check: `npm view @yugabytedb/temporal-meko version`, then install it in a clean project.

After changing the package, run its tests: `cd packages/typescript && npm ci && npm test`. Temporal's TypeScript SDK needs Node 20.3 or newer.
