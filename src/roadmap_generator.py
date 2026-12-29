"""Ordered learning plans built from skill gaps and prerequisites."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .skill_gap import GapReport, RoleProfile
from .utils import Skill, expand_skills, load_catalogue

LEVELS = ["Beginner", "Intermediate", "Advanced"]

# Used when a catalogue entry has no text of its own.
_CATEGORY_WHY = {
    "Programming": "A programming language employers name directly in postings for this role.",
    "Data & analytics": "Helps turn stored data into reports and decisions.",
    "Machine learning": "Extends what you can predict or automate from data.",
    "Databases": "Applications and reports depend on well-kept data stores.",
    "Web & APIs": "Used to build or connect web applications.",
    "Cloud & DevOps": "Used to build, release and run software reliably.",
    "Security & networking": "Keeps systems reachable and protected.",
    "Business & process": "Supports how teams plan, record and deliver work.",
    "Professional": "Affects how well your technical work lands with other people.",
}
_CATEGORY_PROJECT = {
    "Programming": "Solve one small problem you already understand in {skill}, with tests and a README.",
    "Data & analytics": "Use {skill} to answer one question from a public dataset and publish the result.",
    "Machine learning": "Apply {skill} to a public dataset and compare the result with a simple baseline.",
    "Databases": "Model a small business in {skill}, load sample records and write five useful queries.",
    "Web & APIs": "Rebuild one feature of a site you use often with {skill}.",
    "Cloud & DevOps": "Use {skill} to automate the setup or release of one of your own projects.",
    "Security & networking": "Set up {skill} in a practice lab you own and document what you configured and why.",
    "Business & process": "Use {skill} to document or plan a real group project from start to finish.",
    "Professional": "Practise {skill} in a group project and ask for written feedback.",
}


@dataclass
class RoadmapStep:
    order: int
    skill: str
    phase: str
    reason: str
    why: str
    prerequisites: list[str]
    missing_prerequisites: list[str]
    project: str
    resource: str
    url: str
    share: float | None
    current: bool


def _phase(skill: Skill, tier: str) -> str:
    if tier in {"Foundation", "Prerequisite"}:
        return "1. Foundations"
    if tier == "Core":
        return "2. Core skills for the role"
    return "3. Strengthen and update"


def _reason(tier: str, share: float | None, current: bool, role: str, needed_for: str) -> str:
    if tier == "Prerequisite":
        return f"Needed before {needed_for}."
    if tier == "Current":
        return f"O*NET lists it as in demand for this occupation today, though older {role} postings rarely mention it."
    text = f"Mentioned in {share:.0%} of the {role} postings analysed."
    return text + (" O*NET also lists it as in demand today." if current else "")


def build_roadmap(profile: RoleProfile, report: GapReport, user_skills, level: str = "Beginner",
                  limit: int = 10) -> list[RoadmapStep]:
    """Order missing skills so that prerequisites come first and high-demand skills come early.

    Beginner plans favour core gaps, add missing prerequisites as steps and leave out specialist (stage 3) additions.
    Intermediate plans weigh core and supporting skills by demand.
    Advanced plans favour specialist skills and assume that prerequisites are known.
    Each plan reserves 2, 3 or 4 places for skills that O*NET lists as in demand today.
    """
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}")
    catalogue = load_catalogue()
    known = set(expand_skills(user_skills))
    top = float(report.missing["priority"].max()) if len(report.missing) else 1.0
    candidates: dict[str, tuple[float, str, float | None, bool]] = {}
    for row in report.missing.itertuples():
        weight = row.priority / top
        if level == "Beginner":
            weight *= 1.0 if row.tier == "Core" else 0.45
        elif level == "Advanced":
            weight *= {1: 0.35, 2: 1.0, 3: 1.4}[catalogue[row.skill].stage]
        candidates[row.skill] = (weight, row.tier, float(row.share), bool(row.current))
    # Keep room for skills that are in demand today but too new for the historical postings.
    additions = [r for r in report.current_additions.itertuples() if level != "Beginner" or r.stage < 3]
    reserved = min({"Beginner": 2, "Intermediate": 3, "Advanced": 4}[level], len(additions), limit // 2)
    chosen = sorted(candidates, key=lambda s: -candidates[s][0])[:limit - reserved]
    for rank, row in enumerate(additions):
        if len(chosen) == limit:
            break
        candidates[row.skill] = (0.6 - 0.05 * rank, "Current", None, True)
        chosen.append(row.skill)
    tiers = {s: candidates[s] for s in chosen}
    needed_for: dict[str, str] = {}
    if level != "Advanced":
        queue = list(chosen)
        while queue:
            current = queue.pop(0)
            for needed in catalogue[current].prerequisites:
                if needed in known or needed in tiers:
                    continue
                needed_for[needed] = current
                share, flag = (candidates[needed][2], candidates[needed][3]) if needed in candidates else (None, False)
                tiers[needed] = (tiers[current][0], "Prerequisite", share, flag)
                queue.append(needed)

    ordered: list[str] = []

    def place(skill: str, trail: tuple[str, ...] = ()) -> None:
        if skill in ordered or skill in trail:
            return
        for needed in catalogue[skill].prerequisites:
            if needed in tiers:
                place(needed, (*trail, skill))
        ordered.append(skill)

    for skill in sorted(tiers, key=lambda s: -tiers[s][0]):
        place(skill)

    steps = []
    for order, name in enumerate(ordered, start=1):
        item = catalogue[name]
        _, tier, share, flag = tiers[name]
        steps.append(RoadmapStep(
            order=order, skill=name, phase=_phase(item, tier),
            reason=_reason(tier, share, flag, profile.role, needed_for.get(name, "")),
            why=item.why or _CATEGORY_WHY[item.category],
            prerequisites=list(item.prerequisites),
            missing_prerequisites=[p for p in item.prerequisites if p not in known],
            project=item.project or _CATEGORY_PROJECT[item.category].format(skill=name),
            resource=item.resource, url=item.url, share=share, current=flag,
        ))
    return steps


def roadmap_table(steps: list[RoadmapStep], done=()) -> pd.DataFrame:
    """Flat version of the plan for download."""
    return pd.DataFrame([{
        "Step": s.order, "Skill": s.skill, "Phase": s.phase, "Done": s.skill in done, "Why this role needs it": s.reason,
        "Why it is useful": s.why, "Learn first": ", ".join(s.prerequisites), "Practice project": s.project,
        "Resource": s.resource, "Link": s.url,
    } for s in steps])
