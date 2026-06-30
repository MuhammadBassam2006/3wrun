"""Auto-skill creation + loading (Feature 2).

A skill is a markdown file under ~/.3wrun/skills/<slug>.md with YAML-ish
frontmatter: name, description, when_to_use. We parse the frontmatter with a
tiny hand-rolled reader (no PyYAML dependency — frontmatter is flat key: value).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_SLUG = re.compile(r"[^a-z0-9]+")


def slugify(name: str) -> str:
    return _SLUG.sub("-", name.strip().lower()).strip("-") or "skill"


@dataclass
class Skill:
    name: str
    description: str
    when_to_use: str
    body: str
    path: Path


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter dict, body). Frontmatter is between leading '---' lines."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, parts[2].lstrip("\n")


def save_skill(
    skills_dir: Path, name: str, description: str, when_to_use: str, body: str
) -> Path:
    """Write a skill file and return its path. Overwrites a same-slug skill."""
    skills_dir.mkdir(parents=True, exist_ok=True)
    path = skills_dir / f"{slugify(name)}.md"
    # Frontmatter values are single-line; collapse newlines to keep parsing simple.
    fm = lambda s: " ".join(str(s).splitlines())
    content = (
        "---\n"
        f"name: {fm(name)}\n"
        f"description: {fm(description)}\n"
        f"when_to_use: {fm(when_to_use)}\n"
        "---\n\n"
        f"{body.strip()}\n"
    )
    path.write_text(content, encoding="utf-8")
    return path


def load_skills(skills_dir: Path) -> list[Skill]:
    if not skills_dir.exists():
        return []
    out: list[Skill] = []
    for path in sorted(skills_dir.glob("*.md")):
        meta, body = _parse_frontmatter(path.read_text(encoding="utf-8"))
        out.append(
            Skill(
                name=meta.get("name", path.stem),
                description=meta.get("description", ""),
                when_to_use=meta.get("when_to_use", ""),
                body=body,
                path=path,
            )
        )
    return out


def skills_prompt(skills: list[Skill]) -> str:
    """Render skill descriptions for injection into the system prompt."""
    if not skills:
        return ""
    lines = ["You have these reusable skills available:"]
    for s in skills:
        lines.append(f"- {s.name}: {s.description} (use when: {s.when_to_use})")
    lines.append(
        "When a task matches a skill's 'use when', follow that skill's approach."
    )
    return "\n".join(lines)
