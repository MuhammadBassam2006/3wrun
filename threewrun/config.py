"""Configuration: paths, env vars, and the optional ~/.3wrun/config.toml.

Secrets (ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN) come from the environment only —
config.toml holds non-secret preferences. Never hardcode keys.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

# Model IDs — verified against the claude-api skill (see README). Do not invent IDs.
MODEL_HAIKU = "claude-haiku-4-5"
MODEL_SONNET = "claude-sonnet-4-6"
MODEL_OPUS = "claude-opus-4-8"

HOME = Path(os.environ.get("THREEWRUN_HOME", Path.home() / ".3wrun"))
DB_PATH = HOME / "3wrun.db"
SKILLS_DIR = HOME / "skills"
CONFIG_PATH = HOME / "config.toml"

# Project root (D:\3wrun) and the Claude Code skill defs that live under it —
# distinct from SKILLS_DIR above, which holds the agent's own auto-saved skills.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_SKILLS_DIR = PROJECT_ROOT / ".claude" / "skills"


def ensure_dirs() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    """Read ~/.3wrun/config.toml if present. Returns {} when absent."""
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("rb") as f:
        return tomllib.load(f)


def api_key() -> str | None:
    return os.environ.get("ANTHROPIC_API_KEY")


def oauth_token() -> str | None:
    """Long-lived OAuth token from `claude setup-token` (uses a Claude
    subscription instead of metered API billing). Takes priority over
    ANTHROPIC_API_KEY when both are set."""
    return os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")


def telegram_token() -> str | None:
    return os.environ.get("TELEGRAM_BOT_TOKEN")


def discord_token() -> str | None:
    return os.environ.get("DISCORD_BOT_TOKEN")


def load_claude_skill(name: str) -> str | None:
    """Read a Claude Code skill body (frontmatter stripped) by its slug, e.g.
    'scan-leads' -> .claude/skills/scan-leads/SKILL.md. Returns None if absent."""
    path = CLAUDE_SKILLS_DIR / name / "SKILL.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            text = text[end + 3 :]
    return text.strip()
