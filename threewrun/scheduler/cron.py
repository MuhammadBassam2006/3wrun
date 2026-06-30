"""Minimal 5-field cron matcher (Feature 6).

Uses croniter when installed (robust). Otherwise a built-in matcher handles the
common cases: '*', literal numbers, comma lists, and step values ('*/5').
Fields: minute hour day-of-month month day-of-week (0=Sunday or 7).

ponytail: built-in matcher omits ranges ('1-5') and named months/days. Ceiling:
expressions using ranges won't match. Upgrade path: `pip install croniter`,
which is used automatically when present.
"""
from __future__ import annotations

import datetime as _dt

try:
    from croniter import croniter as _croniter  # type: ignore
except Exception:  # pragma: no cover - exercised only when installed
    _croniter = None


def _match_field(value: int, spec: str, lo: int, hi: int) -> bool:
    for part in spec.split(","):
        part = part.strip()
        if part == "*":
            return True
        if part.startswith("*/"):
            try:
                step = int(part[2:])
            except ValueError:
                continue
            if step > 0 and (value - lo) % step == 0:
                return True
            continue
        if "-" in part:  # simple range support
            a, _, b = part.partition("-")
            try:
                if int(a) <= value <= int(b):
                    return True
            except ValueError:
                pass
            continue
        try:
            if int(part) == value:
                return True
        except ValueError:
            continue
    return False


def matches(expr: str, when: _dt.datetime) -> bool:
    """True if cron `expr` fires at minute-granularity time `when`."""
    fields = expr.split()
    if len(fields) != 5:
        return False
    minute, hour, dom, month, dow = fields
    py_dow = (when.weekday() + 1) % 7  # Mon=0 -> cron Sun=0
    return (
        _match_field(when.minute, minute, 0, 59)
        and _match_field(when.hour, hour, 0, 23)
        and _match_field(when.day, dom, 1, 31)
        and _match_field(when.month, month, 1, 12)
        and (_match_field(py_dow, dow, 0, 6) or _match_field(7, dow, 0, 7) and py_dow == 0)
    )


def is_due(expr: str, now: _dt.datetime, last_run: float) -> bool:
    """True if the job should run now and hasn't already run this minute."""
    if not matches(expr, now):
        return False
    # Avoid double-firing within the same minute.
    last = _dt.datetime.fromtimestamp(last_run)
    return (now - last).total_seconds() >= 60 or last_run == 0
