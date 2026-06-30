# 3wrun

A minimal, Hermes-inspired **personal-agent framework** built on Claude. One agent
core, reachable from multiple chat surfaces, with shared persistent memory,
auto-created skills, delegated subagents, a Python RPC layer, automatic
model routing, and built-in cron scheduling. **Claude only** (Anthropic SDK).

This is a clean, original, minimal implementation — not a clone of any repo.

## The five features

1. **Multi-platform gateway** — one process exposes the agent over many chat
   surfaces via a pluggable `Connector` interface (`start()`, `send(chat_id, text)`,
   inbound callback). Ships three working connectors:
   - **CLI** — fully working interactive REPL (`threewrun/gateway/cli.py`).
   - **Telegram** — working via raw Bot API long-polling, stdlib only
     (`threewrun/gateway/telegram.py`). With no `TELEGRAM_BOT_TOKEN` it logs
     `disabled` and skips.
   - **Discord** — working via `discord.py` (`threewrun/gateway/discord.py`).
     With no `DISCORD_BOT_TOKEN`, or if `discord.py` isn't installed, it logs
     `disabled` and skips. Channels are addressed by name. Two channels run as
     dedicated agents instead of the general assistant: `#scan-leads` and
     `#enrich-leads` get the matching Claude Code skill body
     (`.claude/skills/<name>/SKILL.md`) injected as extra system instructions
     for that turn (`DISCORD_SKILL_CHANNELS` in `threewrun/cli.py`), and their
     replies are echoed into `#main` so one channel sees everything. `#main`
     itself runs the general agent with no skill override.
   - **Slack / WhatsApp / Signal / Email** — stubs that raise
     `NotImplementedError` with a docstring recipe (`threewrun/gateway/stubs.py`).
   All connectors route into the **same** agent core, so memory is shared across
   surfaces (partitioned per `surface` + `chat_id`, so each Discord channel
   keeps its own conversation history).

2. **Persistent memory + auto-skill creation** — SQLite store (FTS5 when
   available) for facts/preferences and conversation sessions
   (`threewrun/memory/store.py`). The agent can write reusable **skills** as
   markdown under `~/.3wrun/skills/<slug>.md` (frontmatter: `name`,
   `description`, `when_to_use`) via the `save_skill` tool. On startup, skill
   descriptions are injected into the system prompt so the agent can reuse them
   (`threewrun/memory/skills.py`).

3. **Delegated subagents + Python RPC** — `spawn_subagent(task, system?)` runs an
   isolated conversation and returns only the final result (zero context cost).
   `run_python(code)` executes a snippet in a restricted namespace with an
   injected `rpc` object, so the snippet can call back into the agent's tools in
   one turn: `rpc.call("web_search", query=...)`; set `rpc.result` to return a
   value (`threewrun/core/rpc.py`, `threewrun/core/agent.py`).

4. **Auto Claude-model routing** — `pick_model(task)` classifies by complexity
   and picks among **Haiku** (trivial/short), **Sonnet** (normal), and **Opus**
   (hard/long/multi-step/code-heavy) using a fast heuristic, with an optional
   cheap Haiku classification call (`pick_model_llm`). Defaults to Sonnet when
   unsure (`threewrun/core/router.py`). Claude only — no third-party providers.

5. **Built-in cron scheduling** — natural-language jobs ("every weekday at 9am,
   summarize my unread") stored in SQLite, checked by a background thread. NL is
   parsed to a cron expression via a Haiku call with an offline regex fallback;
   on fire the agent runs the job prompt and the result is delivered to the
   target connector/chat (`threewrun/scheduler/`).

## Model IDs

Verified against the `claude-api` skill (current as of build):

| Tier | Model ID |
|------|----------|
| Trivial | `claude-haiku-4-5` |
| Normal  | `claude-sonnet-4-6` |
| Hard    | `claude-opus-4-8` |

## Layout

```
threewrun/
  config.py            paths, env, ~/.3wrun/config.toml, model IDs
  cli.py               `3wrun` entrypoint (wires everything together)
  core/
    agent.py           the shared agent loop + tool definitions/dispatch
    router.py          Feature 4 — pick_model
    rpc.py             Feature 3 — run_python sandbox + RPC bridge
  memory/
    store.py           SQLite memory: facts (FTS5), sessions, jobs
    skills.py          Feature 2 — save/load markdown skills
  gateway/
    base.py            Connector base class
    cli.py             working CLI connector
    telegram.py        working Telegram connector (raw Bot API)
    stubs.py           Discord/Slack/WhatsApp/Signal/Email stubs
    gateway.py         one process, many connectors, one agent
  scheduler/
    cron.py            5-field cron matcher (croniter when installed)
    nlparse.py         NL -> cron (Haiku + offline fallback)
    runner.py          background scheduler thread
selfcheck.py           offline assert-based checks (no API key needed)
```

## Install

Preferred (if you have [uv](https://docs.astral.sh/uv/)):

```sh
uv sync
```

This build environment had no `uv`, so the **fallback** is venv + pip:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
# or, without packaging:
.venv\Scripts\python -m pip install -r requirements.txt
```

Optional extras: `pip install -e ".[telegram,cron]"` (or uncomment lines in
`requirements.txt`).

## Run

```sh
3wrun          # console script, after `pip install -e .`
# or, without installing:
py -m threewrun.cli
```

The CLI REPL accepts plain messages. To schedule a job in natural language:

```
you> /schedule every weekday at 9am: summarize my unread email
```

## Configure

- **`ANTHROPIC_API_KEY`** (required to actually talk to Claude) — from the
  environment only, never hardcoded.
- **`TELEGRAM_BOT_TOKEN`** (optional) — enables the Telegram connector. Without
  it, Telegram logs `disabled` and is skipped. Talk to @BotFather to get a token.
- **`DISCORD_BOT_TOKEN`** (optional) — enables the Discord connector. Without
  it, Discord logs `disabled` and is skipped. Create an application + bot at
  the Discord Developer Portal, enable the **Message Content** privileged
  intent, invite it to your server with the `bot` scope and `Send
  Messages`/`Read Message History` permissions, and create text channels
  named `main`, `scan-leads`, and `enrich-leads`.
- **`THREEWRUN_HOME`** (optional) — overrides `~/.3wrun` (DB, skills, config).
- **`~/.3wrun/config.toml`** (optional) — non-secret preferences.

## Self-check

Runs fully **offline** by mocking the Anthropic client — no API key required:

```sh
py selfcheck.py
```

It exercises the model router, memory round-trip (incl. FTS), skill save/load,
the agent tool-use loop, subagent spawn, the `run_python` RPC, and the cron
NL-parse fallback. All 27 assertions pass.

## Notes & ceilings (`ponytail:`)

- `uv` was unavailable at build time, so `requirements.txt` is provided as the
  pip fallback alongside `pyproject.toml`.
- `run_python` uses restricted globals + a watchdog timeout. It blocks accidents,
  not hostile code — there is no true sandbox (a daemon thread can't be killed).
  Upgrade path: subprocess/container execution.
- The memory store uses a single SQLite connection with WAL behind a process
  lock — fine for personal use, not high concurrency.
- The built-in cron matcher covers `*`, numbers, comma lists, ranges, and steps.
  Install `croniter` for full cron semantics (used automatically when present).
- NL schedule parsing handles common phrasings offline; the Haiku call covers the
  rest when a key is present.
