"""Feature 5' — route a task to a Claude model by complexity.

Heuristic-first (offline, zero-cost). An optional Haiku classification call can
refine the borderline cases, but the heuristic alone is enough to run and to
self-check. Default to Sonnet when unsure.
"""
from __future__ import annotations

import re

from ..config import MODEL_HAIKU, MODEL_SONNET, MODEL_OPUS

# Keywords that signal a hard, multi-step, or code-heavy task -> Opus.
_HARD = re.compile(
    r"\b(refactor|architect(?:ure)?|design|prove|debug|migrat\w*|"
    r"optimi[sz]e|implement|algorithm|concurren\w*|distributed|"
    r"end[- ]to[- ]end|across (?:the )?(?:codebase|repo|files)|"
    r"multi[- ]step|step[- ]by[- ]step|benchmark|profil\w*)\b",
    re.IGNORECASE,
)

# Keywords that signal a trivial lookup/format task -> Haiku.
_TRIVIAL = re.compile(
    r"\b(classif\w*|translat\w*|summar\w*|spell|capitali[sz]e|"
    r"yes/no|true/false|extract|rephrase|label|tag)\b",
    re.IGNORECASE,
)


def pick_model(task: str, *, expected_tools: int = 0) -> str:
    """Return a Claude model id for `task`.

    ponytail: pure regex+length heuristic. Ceiling: misclassifies tasks whose
    difficulty isn't signalled by surface keywords/length. Upgrade path:
    `pick_model_llm` (a cheap Haiku call) for borderline cases.
    """
    if not task or not task.strip():
        return MODEL_SONNET

    words = len(task.split())
    hard = bool(_HARD.search(task))
    trivial = bool(_TRIVIAL.search(task))

    # Strong signals first.
    if hard or expected_tools >= 3 or words > 220:
        return MODEL_OPUS
    if trivial and words < 40 and expected_tools == 0:
        return MODEL_HAIKU
    # Short and plain with no hard markers -> cheap.
    if words < 12 and not hard:
        return MODEL_HAIKU
    return MODEL_SONNET


def pick_model_llm(task: str, client) -> str:
    """Optional refinement: ask Haiku to classify. Falls back to the heuristic
    on any error. `client` is an anthropic.Anthropic instance."""
    try:
        resp = client.messages.create(
            model=MODEL_HAIKU,
            max_tokens=8,
            system=(
                "Classify the task's difficulty. Reply with exactly one word: "
                "trivial, normal, or hard."
            ),
            messages=[{"role": "user", "content": task[:2000]}],
        )
        label = next(
            (b.text for b in resp.content if b.type == "text"), "normal"
        ).strip().lower()
    except Exception:
        return pick_model(task)
    return {
        "trivial": MODEL_HAIKU,
        "normal": MODEL_SONNET,
        "hard": MODEL_OPUS,
    }.get(label, MODEL_SONNET)
