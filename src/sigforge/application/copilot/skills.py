"""Copilot skill loader (P3 Task 5).

Skills are markdown files under ``skills/``: a ``---`` front matter block with
``name`` and ``description``, then numbered steps. Each step line ends with one
``tool: <name>`` or ``cli: <command>`` marker in backticks; ``[CHECKPOINT]``
steps pause for the human. Pure loader: no I/O beyond package resources.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

_STEP = re.compile(r"^\d+\.\s")


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str
    steps: tuple[str, ...]


def _parse(text: str) -> Skill:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("skill file must start with front matter")
    end = lines.index("---", 1)
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    body = "\n".join(lines[end + 1 :]).strip()
    steps = tuple(line.strip() for line in body.splitlines() if _STEP.match(line))
    return Skill(name=meta["name"], description=meta["description"], body=body, steps=steps)


@lru_cache(maxsize=1)
def _load() -> dict[str, Skill]:
    skills: dict[str, Skill] = {}
    root = files("sigforge.application.copilot").joinpath("skills")
    for entry in sorted(root.iterdir(), key=lambda e: e.name):
        if entry.name.endswith(".md"):
            skill = _parse(entry.read_text(encoding="utf-8"))
            skills[skill.name] = skill
    return skills


def load_skills() -> dict[str, Skill]:
    return dict(_load())


def skill_text(name: str) -> str | None:
    skill = _load().get(name)
    return skill.body if skill else None
