"""Offline self-check for 3wrun. Runs with NO API key by mocking the Anthropic
client. Exercises: model router, memory round-trip (incl. FTS), skill save/load,
subagent spawn, run_python RPC, and the cron NL-parse fallback.

Run:  py selfcheck.py        (or)  python selfcheck.py
"""
from __future__ import annotations

import datetime as _dt
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

# Make the package importable when run from the repo root without install.
sys.path.insert(0, str(Path(__file__).parent))

from threewrun.config import MODEL_HAIKU, MODEL_SONNET, MODEL_OPUS
from threewrun.core.router import pick_model
from threewrun.core.agent import Agent
from threewrun.core.rpc import RPC, run_python
from threewrun.memory.store import MemoryStore
from threewrun.memory.skills import save_skill, load_skills, slugify
from threewrun.scheduler.cron import matches, is_due
from threewrun.scheduler.nlparse import parse_fallback


# ---------- a scripted mock Anthropic client ----------
class _Block(SimpleNamespace):
    pass


class MockMessages:
    """Returns scripted responses. First call to an Agent.run with the trigger
    word 'remember' emits a tool_use for `remember`; otherwise plain text."""

    def __init__(self):
        self.calls = 0
        self.last_system = None

    def create(self, *, model, max_tokens, messages, system=None, tools=None):
        self.calls += 1
        self.last_system = system
        last = messages[-1]
        text = last["content"] if isinstance(last["content"], str) else ""
        # If the most recent turn is a tool_result, wrap up with plain text.
        is_tool_result = (
            isinstance(last["content"], list)
            and last["content"]
            and isinstance(last["content"][0], dict)
            and last["content"][0].get("type") == "tool_result"
        )
        if (not is_tool_result) and tools and "remember my name is alice" in text.lower():
            blk = _Block(
                type="tool_use",
                id="tu_1",
                name="remember",
                input={"value": "user's name is Alice"},
            )
            return SimpleNamespace(stop_reason="tool_use", content=[blk])
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[_Block(type="text", text="ok, done.")],
        )


class MockClient:
    online = False  # tells Agent not to request server-side web_search

    def __init__(self):
        self.messages = MockMessages()


def check(name, cond):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name}")
    assert cond, name


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="3wrun_selfcheck_"))
    db = tmp / "test.db"
    skills_dir = tmp / "skills"

    # 1. Model router
    check("router: trivial -> Haiku", pick_model("translate this word") == MODEL_HAIKU)
    check("router: short -> Haiku", pick_model("hi there") == MODEL_HAIKU)
    check(
        "router: hard -> Opus",
        pick_model("refactor the architecture across the codebase") == MODEL_OPUS,
    )
    check(
        "router: tool-heavy -> Opus",
        pick_model("do a thing", expected_tools=3) == MODEL_OPUS,
    )
    check(
        "router: normal -> Sonnet",
        pick_model(
            "Write a short friendly poem about the sea and the morning sky for my niece"
        )
        == MODEL_SONNET,
    )
    check("router: empty -> Sonnet default", pick_model("") == MODEL_SONNET)

    # 2. Memory store round-trip (+ FTS path)
    store = MemoryStore(db)
    fid = store.add_fact("favorite color is teal", key="pref")
    check("memory: insert returns id", fid > 0)
    hits = store.search_facts("teal")
    check("memory: search finds fact", any("teal" in h for h in hits))
    store.add_message("cli", "local", "user", "hello")
    store.add_message("cli", "local", "assistant", "hi")
    hist = store.history("cli", "local")
    check("memory: history shape", len(hist) == 2 and hist[0]["role"] == "user")
    # cross-surface sharing uses the same facts table:
    check("memory: facts shared across surfaces", "favorite color is teal" in store.all_facts())

    # 3. Skill save/load
    p = save_skill(skills_dir, "Weekly Report", "Summarize the week", "every friday", "Steps: ...")
    check("skills: file written", p.exists())
    check("skills: slugify", slugify("Weekly Report!") == "weekly-report")
    loaded = load_skills(skills_dir)
    check("skills: loads back with frontmatter", loaded and loaded[0].name == "Weekly Report")
    check("skills: when_to_use parsed", loaded[0].when_to_use == "every friday")

    # 4. run_python RPC (callback into a fake tool)
    def fake_dispatch(name, args):
        return {"echo": args}

    rpc = RPC(fake_dispatch)
    res = run_python("rpc.result = rpc.call('x', a=1)['echo']['a'] + 1", rpc)
    check("rpc: snippet result via rpc.result", res["result"] == 2 and res["error"] is None)
    res2 = run_python("print('hi'); result = 5", RPC(fake_dispatch))
    check("rpc: captures stdout and bare result var", "hi" in res2["stdout"] and res2["result"] == 5)
    res3 = run_python("raise ValueError('boom')", RPC(fake_dispatch))
    check("rpc: error surfaced not raised", "ValueError" in (res3["error"] or ""))

    # 5. Agent loop + subagent spawn (mock client, offline)
    agent = Agent(MockClient(), store, skills_dir=skills_dir)
    check("agent: skills injected into system prompt", "Weekly Report" in agent.system_prompt())
    out = agent.run("Remember my name is Alice", surface="cli", chat_id="local")
    check("agent: completes tool-use loop", out == "ok, done.")
    check("agent: tool actually ran (fact stored)", any("Alice" in f for f in store.all_facts()))
    sub = agent.spawn_subagent("do a small task")
    check("agent: subagent returns final text only", sub == "ok, done.")
    agent.run("hi", surface="discord", chat_id="scan-leads", extra_system="SCAN-LEADS MODE")
    check("agent: extra_system merged into request", "SCAN-LEADS MODE" in agent.client.messages.last_system)

    # 5b. Discord channel -> Claude Code skill loader (config.py)
    from threewrun import config as _config

    skill_body = _config.load_claude_skill("scan-leads")
    check("config: load_claude_skill finds scan-leads", bool(skill_body) and "RAW_LEADS.csv" in skill_body)
    check("config: load_claude_skill strips frontmatter", not skill_body.startswith("---"))
    check("config: load_claude_skill missing -> None", _config.load_claude_skill("does-not-exist") is None)

    # 6. Cron + NL parse fallback (offline)
    check(
        "cron: matches weekday 9am",
        matches("0 9 * * 1-5", _dt.datetime(2026, 6, 19, 9, 0)),  # a Friday
    )
    check("cron: step minutes", matches("*/5 * * * *", _dt.datetime(2026, 6, 19, 9, 5)))
    check("cron: is_due fires when never run", is_due("*/5 * * * *", _dt.datetime(2026, 6, 19, 9, 5), 0))
    check("nlparse: every N minutes", parse_fallback("every 10 minutes") == "*/10 * * * *")
    check("nlparse: weekday at time", parse_fallback("every weekday at 9am: summarize unread") == "0 9 * * 1-5")
    check("nlparse: daily at pm time", parse_fallback("every day at 6:30pm") == "30 18 * * *")

    store.close()
    print("\nAll selfcheck assertions passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
