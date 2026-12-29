"""Shared paths, constants and the skill catalogue."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REFERENCE = DATA / "reference"
PROCESSED = DATA / "processed"
SAMPLE = DATA / "sample"
MODELS = ROOT / "models"

AUTHOR = "Meenakshi Singanamala"
REPO_URL = "https://github.com/meenakshi2776/skill-map-ai-career-intelligence"

PROFESSIONAL = "Professional"

# Roles offered for planning, in display order. The ten requested career roles come first.
CORE_ROLES = [
    "AI/ML Engineer", "Data Scientist", "Data Analyst", "Python Developer", "Backend Developer",
    "Frontend Developer", "Full Stack Developer", "Cloud Engineer", "Cybersecurity Analyst",
    "Business Analyst",
]
EXTRA_ROLES = [
    "Data Engineer", "DevOps Engineer", "Mobile Developer", "QA Engineer", "UI/UX Designer",
    "Network & Systems Engineer", "Database Administrator", "Project Manager",
]
PLANNING_ROLES = CORE_ROLES + EXTRA_ROLES
GENERAL_ROLES = ["Software Engineer (general)", "ERP/CRM Specialist", "IT Support", "Other"]

EXPERIENCE_LEVELS = ["Entry (0-1 yrs)", "Junior (2-4 yrs)", "Mid (5-7 yrs)", "Senior (8+ yrs)"]
NOT_STATED = "Not stated"

# Below this many postings a role-level figure is shown with a warning.
SMALL_SAMPLE = 30


@dataclass(frozen=True)
class Skill:
    """One entry in the skill catalogue."""

    name: str
    category: str
    aliases: tuple[str, ...] = ()
    exact_aliases: tuple[str, ...] = ()
    prerequisites: tuple[str, ...] = ()
    implies: tuple[str, ...] = ()
    onet: tuple[str, ...] = ()
    stage: int = 2
    resource: str = ""
    url: str = ""
    why: str = ""
    project: str = ""
    extra: dict = field(default_factory=dict, compare=False, hash=False)


@lru_cache(maxsize=1)
def load_catalogue() -> dict[str, Skill]:
    """Return the skill catalogue keyed by canonical skill name."""
    rows = json.loads((REFERENCE / "skills.json").read_text(encoding="utf-8"))
    tuples = ("aliases", "exact_aliases", "prerequisites", "implies", "onet")
    return {
        row["name"]: Skill(**{k: tuple(v) if k in tuples else v for k, v in row.items()})
        for row in rows
    }


def skill_category(name: str) -> str:
    skill = load_catalogue().get(name)
    return skill.category if skill else "Other"


def is_professional(name: str) -> bool:
    return skill_category(name) == PROFESSIONAL


def categories() -> list[str]:
    return list(dict.fromkeys(s.category for s in load_catalogue().values()))


def expand_skills(skills) -> dict[str, str]:
    """Add skills implied by more specific ones.

    Returns ``{skill: source}`` where source is "" for skills the user named and the
    name of the more specific skill for implied ones (Django -> Python).
    """
    catalogue = load_catalogue()
    known = {s: "" for s in skills if s in catalogue}
    queue = list(known)
    while queue:
        current = queue.pop()
        for implied in catalogue[current].implies:
            if implied not in known:
                known[implied] = known[current] or current
                queue.append(implied)
    return known


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")
