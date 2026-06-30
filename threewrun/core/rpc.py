"""Lightweight Python RPC layer for run_python (Feature 3).

`run_python(code)` executes a snippet in a restricted namespace with an injected
`rpc` object so the snippet can call back into the agent's tools in one turn:

    results = rpc.call("web_search", query="...")
    rpc.result = summarize(results)

The snippet sets `rpc.result` (or leaves a `result` variable) to return a value.
"""
from __future__ import annotations

import io
import threading
from contextlib import redirect_stdout


class RPC:
    """Bridge passed into executed snippets as `rpc`."""

    def __init__(self, tool_dispatch):
        self._dispatch = tool_dispatch
        self.result = None

    def call(self, tool_name: str, **kwargs):
        """Invoke a registered agent tool by name and return its result."""
        return self._dispatch(tool_name, kwargs)


# A conservative builtins allowlist. ponytail: exec sandboxing is best-effort
# (restricted globals + a wall-clock timeout via a watchdog thread). Ceiling:
# this is NOT a security sandbox against hostile code — it blocks accidents, not
# a determined attacker (no import lockdown beyond removing __import__ niceties,
# no resource caps). Upgrade path: run in a subprocess/container with seccomp.
_SAFE_BUILTINS = {
    k: __builtins__[k] if isinstance(__builtins__, dict) else getattr(__builtins__, k)
    for k in (
        "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float",
        "int", "len", "list", "map", "max", "min", "print", "range", "round",
        "set", "sorted", "str", "sum", "tuple", "zip", "repr", "isinstance",
    )
}


def run_python(code: str, rpc: RPC, timeout: float = 10.0) -> dict:
    """Execute `code` with `rpc` injected. Returns {stdout, result, error}."""
    out: dict = {"stdout": "", "result": None, "error": None}
    ns: dict = {"__builtins__": _SAFE_BUILTINS, "rpc": rpc}
    buf = io.StringIO()
    done = threading.Event()

    def _run():
        try:
            with redirect_stdout(buf):
                exec(code, ns)  # noqa: S102 - intentional, sandboxed best-effort
        except Exception as e:  # surface errors to the model, don't crash the agent
            out["error"] = f"{type(e).__name__}: {e}"
        finally:
            done.set()

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    finished = done.wait(timeout)
    out["stdout"] = buf.getvalue()
    if not finished:
        # ponytail: cannot force-kill a Python thread; we abandon it (daemon) and
        # report a timeout. Ceiling: a runaway snippet keeps consuming CPU until
        # process exit. Upgrade path: subprocess execution with kill.
        out["error"] = f"timeout after {timeout}s"
        return out
    out["result"] = rpc.result if rpc.result is not None else ns.get("result")
    return out
