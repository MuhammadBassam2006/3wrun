"""Parse natural-language schedules into (cron_expr, prompt) (Feature 6).

Primary path: a Haiku call that emits a cron expression. Fallback path: a small
regex matcher for the common phrasings, so the scheduler works offline and the
selfcheck can exercise it without an API key.
"""
from __future__ import annotations

import json
import re

from ..config import MODEL_HAIKU

_WEEKDAYS = "mon tue wed thu fri sat sun".split()


def parse_fallback(text: str) -> str | None:
    """Best-effort NL -> cron without an LLM. Returns a 5-field cron or None.

    ponytail: handles 'every N minutes', 'in N minutes', 'every day/weekday at
    H[:MM][am/pm]', and 'every <weekday> at ...'. Ceiling: anything fancier.
    Upgrade path: the Haiku call in `parse_to_cron`.
    """
    t = text.lower().strip()

    m = re.search(r"every (\d+) minutes?", t)
    if m:
        return f"*/{int(m.group(1))} * * * *"

    m = re.search(r"in (\d+) minutes?", t)
    if m:
        # Translate a relative delay into the absolute minute it lands on.
        import datetime as _dt

        target = _dt.datetime.now() + _dt.timedelta(minutes=int(m.group(1)))
        return f"{target.minute} {target.hour} {target.day} {target.month} *"

    hour, minute = _parse_time(t)
    if hour is not None:
        # Day-of-week selector.
        if "weekday" in t:
            return f"{minute} {hour} * * 1-5"
        for i, wd in enumerate(_WEEKDAYS):
            if wd in t:
                cron_dow = (i + 1) % 7  # mon=0 -> cron mon=1, sun=6 -> 0
                return f"{minute} {hour} * * {cron_dow}"
        if "every day" in t or "daily" in t or "each day" in t:
            return f"{minute} {hour} * * *"
        # A bare "at 9am" defaults to daily.
        return f"{minute} {hour} * * *"
    return None


def _parse_time(t: str) -> tuple[int | None, int]:
    m = re.search(r"\bat (\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        return None, 0
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    ampm = m.group(3)
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    return hour % 24, minute


def parse_to_cron(text: str, client=None) -> str | None:
    """Return a cron expression for `text`. Tries Haiku if `client` is given,
    then the offline fallback."""
    if client is not None:
        try:
            resp = client.messages.create(
                model=MODEL_HAIKU,
                max_tokens=64,
                system=(
                    "Convert the user's scheduling phrase into a standard 5-field "
                    "cron expression. Respond with ONLY JSON: "
                    '{"cron": "<expr>"}. Use the server\'s local time.'
                ),
                messages=[{"role": "user", "content": text}],
            )
            raw = next((b.text for b in resp.content if b.type == "text"), "")
            cron = json.loads(raw).get("cron")
            if cron and len(cron.split()) == 5:
                return cron
        except Exception:
            pass
    return parse_fallback(text)
