"""The shared agent core. Everything (gateway, subagents, scheduler) calls this.

One Agent instance owns the Anthropic client, the memory store, and the loaded
skills. `run(text, surface, chat_id)` executes a full tool-use loop and returns
the final assistant text, persisting conversation history so memory is shared
across every chat surface.

Tools exposed to the model:
  - remember(value)          : save a fact/preference
  - recall(query)            : search saved facts
  - save_skill(...)          : Feature 2 auto-skill creation
  - run_python(code)         : Feature 3 Python RPC
  - spawn_subagent(task)     : Feature 3 delegated subagent
  - web_search               : Anthropic server-side tool (when online)
"""
from __future__ import annotations

from .. import config
from ..memory.skills import load_skills, save_skill as _save_skill, skills_prompt
from ..memory.store import MemoryStore
from .router import pick_model
from .rpc import RPC, run_python

_BASE_SYSTEM = (
    "You are 3wrun, a helpful personal assistant reachable from multiple chat "
    "surfaces with shared persistent memory. Be concise. Use the remember tool "
    "to store durable user facts/preferences, and recall to look them up. After "
    "completing a sufficiently complex, reusable task, call save_skill so you "
    "can reuse the approach later."
)

# Custom-tool schemas (Anthropic tool-use format). web_search is added at call
# time only when a real (online) client is present.
_TOOLS = [
    {
        "name": "remember",
        "description": "Save a durable fact or user preference to long-term memory.",
        "input_schema": {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
    },
    {
        "name": "recall",
        "description": "Search long-term memory for facts matching a query.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "save_skill",
        "description": (
            "Save a reusable skill as markdown so future tasks can apply it. "
            "Call after finishing a non-trivial repeatable task."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "when_to_use": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["name", "description", "when_to_use", "body"],
        },
    },
    {
        "name": "run_python",
        "description": (
            "Execute a short Python snippet. An `rpc` object is injected: call "
            "rpc.call('tool_name', **kwargs) to reuse other tools, and set "
            "rpc.result to return a value."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
    {
        "name": "spawn_subagent",
        "description": (
            "Delegate an isolated sub-task to a fresh agent with its own context. "
            "Returns only the final result (zero context cost to you)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {"type": "string"},
                "system": {"type": "string"},
            },
            "required": ["task"],
        },
    },
]


class Agent:
    def __init__(self, client, store: MemoryStore, *, skills_dir=None):
        self.client = client
        self.store = store
        self.skills_dir = skills_dir or config.SKILLS_DIR
        self.skills = load_skills(self.skills_dir)
        # Detect a mock/offline client so we don't request server-side tools.
        self.online = getattr(client, "online", True)

    # ---- system prompt assembly (skills injected) ----
    def system_prompt(self) -> str:
        sp = _BASE_SYSTEM
        sk = skills_prompt(self.skills)
        return f"{sp}\n\n{sk}" if sk else sp

    # ---- tool dispatch (also used by rpc.call) ----
    def dispatch(self, name: str, args: dict):
        if name == "remember":
            self.store.add_fact(args["value"])
            return "saved"
        if name == "recall":
            hits = self.store.search_facts(args.get("query", ""))
            return "\n".join(hits) if hits else "(nothing found)"
        if name == "save_skill":
            path = _save_skill(
                self.skills_dir,
                args["name"],
                args["description"],
                args["when_to_use"],
                args["body"],
            )
            self.skills = load_skills(self.skills_dir)  # reload so it's usable now
            return f"skill saved to {path.name}"
        if name == "run_python":
            rpc = RPC(self.dispatch)
            res = run_python(args["code"], rpc)
            return str(res)
        if name == "spawn_subagent":
            return self.spawn_subagent(args["task"], args.get("system"))
        if name == "web_search":
            return "(web_search is server-side; no client-side handler)"
        return f"(unknown tool: {name})"

    # ---- Feature 3: delegated subagent ----
    def spawn_subagent(self, task: str, system: str | None = None) -> str:
        """Run an isolated conversation and return only its final text."""
        model = pick_model(task)
        messages = [{"role": "user", "content": task}]
        try:
            resp = self.client.messages.create(
                model=model,
                max_tokens=4096,
                system=system or "You are a focused sub-agent. Return only the result.",
                messages=messages,
            )
        except Exception as e:
            return f"(subagent error: {e})"
        return _text_of(resp)

    # ---- main loop ----
    def run(
        self,
        text: str,
        surface: str = "cli",
        chat_id: str = "local",
        extra_system: str | None = None,
    ) -> str:
        self.store.add_message(surface, chat_id, "user", text)
        history = self.store.history(surface, chat_id, limit=20)
        # history already includes the message we just stored.
        messages = [{"role": m["role"], "content": m["content"]} for m in history]

        model = pick_model(text)
        tools = list(_TOOLS)
        if self.online:
            tools.append(
                {
                    "type": "web_search_20260209",
                    "name": "web_search",
                    "allowed_callers": ["direct"],
                }
            )

        system = self.system_prompt()
        if extra_system:
            system = f"{system}\n\n{extra_system}"

        final_text = ""
        for _ in range(8):  # cap tool-use iterations
            resp = self.client.messages.create(
                model=model,
                max_tokens=4096,
                system=system,
                tools=tools,
                messages=messages,
            )
            if resp.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": resp.content})
                results = []
                for block in resp.content:
                    if getattr(block, "type", None) == "tool_use":
                        out = self.dispatch(block.name, block.input or {})
                        results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": str(out),
                            }
                        )
                messages.append({"role": "user", "content": results})
                continue
            final_text = _text_of(resp)
            break

        self.store.add_message(surface, chat_id, "assistant", final_text)
        return final_text


def _text_of(resp) -> str:
    return "".join(
        b.text for b in resp.content if getattr(b, "type", None) == "text"
    ).strip()
