"""Role skill profiles and the explainable match score."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .job_analyser import ALL, filter_jobs
from .skill_demand import skill_demand
from .utils import SMALL_SAMPLE, expand_skills, is_professional, load_catalogue

# Design choices, not industry standards. They are shown in the app and in docs/recommendation_methodology.md.
CORE_WEIGHT, SUPPORTING_WEIGHT = 0.80, 0.20
REQUIRED_WEIGHT, PREFERRED_WEIGHT = 0.80, 0.20
CORE_SHARE, SUPPORTING_SHARE = 0.15, 0.05
CORE_LIMIT, SUPPORTING_LIMIT, CORE_MINIMUM = 12, 12, 6

# Postings usually offer these as alternatives ("Java, Python or C++"), so the group counts as one skill.
# JavaScript and TypeScript are left out because web roles need them alongside another language.
GENERAL_LANGUAGES = {
    "Python", "Java", "C", "C++", "C#", "R", "Go", "PHP", "Ruby", "Scala", "Perl", "Rust", "MATLAB", "Visual Basic",
    "COBOL", "Swift", "Kotlin", "Objective-C",
}

# Close substitutes. Knowing one halves the priority of the others; it does not change the score.
PEER_GROUPS = (
    {"MySQL", "PostgreSQL", "SQL Server", "Oracle Database", "DB2"},
    {"AWS", "Azure", "Google Cloud"},
    {"Tableau", "Power BI", "Qlik", "Looker", "Cognos", "MicroStrategy", "BusinessObjects", "SSRS", "Crystal Reports"},
    {"React", "Angular", "Vue.js", "Backbone.js"},
)


@dataclass
class RoleProfile:
    """Skills employers asked for in one role, from the most specific sample that is large enough."""

    role: str
    skills: pd.DataFrame
    postings: int
    scope: str
    relaxed: list[str] = field(default_factory=list)
    focus: dict[str, float] = field(default_factory=dict)

    @property
    def main_language(self) -> pd.Series | None:
        """The most requested general-purpose language, which stands for the whole language group."""
        rows = self.skills[self.skills["skill"].isin(GENERAL_LANGUAGES) & self.skills["tier"].isin(["Core", "Supporting"])]
        return None if rows.empty else rows.iloc[0]

    @property
    def alternatives(self) -> pd.DataFrame:
        return self.skills[self.skills["tier"] == "Alternative"]

    @property
    def core(self) -> pd.DataFrame:
        return self.skills[self.skills["tier"] == "Core"]

    @property
    def supporting(self) -> pd.DataFrame:
        return self.skills[self.skills["tier"] == "Supporting"]

    @property
    def professional(self) -> pd.DataFrame:
        return self.skills[self.skills["tier"] == "Professional"]


@dataclass
class GapReport:
    score: float
    core_coverage: float
    supporting_coverage: float
    matched: pd.DataFrame
    missing: pd.DataFrame
    current_additions: pd.DataFrame
    implied: dict[str, str]
    professional_have: list[str]
    professional_missing: list[str]
    other_skills: list[str]


def current_demand(onet: pd.DataFrame, role: str) -> set[str]:
    return set(onet.loc[onet["role"] == role, "skill"])


def build_role_profile(jobs: pd.DataFrame, role: str, onet: pd.DataFrame, country: str = ALL,
                       experience: str = ALL, location: str = ALL) -> RoleProfile:
    """Summarise the skills requested for a role.

    Filters are relaxed one at a time (city or state, then experience, then country) until at least
    ``SMALL_SAMPLE`` postings remain, so that a profile never silently rests on a handful of listings.
    """
    filters = {"location": location, "experience": experience, "country": country}
    relaxed = []
    subset = filter_jobs(jobs, role=role, **filters)
    for name in ("location", "experience", "country"):
        if len(subset) >= SMALL_SAMPLE:
            break
        if filters[name] != ALL:
            filters[name] = ALL
            relaxed.append(name)
            subset = filter_jobs(jobs, role=role, **filters)
    scope = ", ".join(v for v in (filters["location"], filters["country"], filters["experience"]) if v != ALL)
    table = skill_demand(subset)
    technical = ~table["skill"].map(is_professional).astype(bool)
    tier = pd.Series("", index=table.index, dtype=object)
    tier[~technical & (table["share"] >= 0.10)] = "Professional"
    ranked = table[technical]
    languages = ranked[ranked["skill"].isin(GENERAL_LANGUAGES)]
    alternatives = languages.iloc[1:]
    ranked = ranked.drop(alternatives.index)
    core = ranked[ranked["share"] >= CORE_SHARE].head(CORE_LIMIT)
    if len(core) < CORE_MINIMUM:
        core = ranked[ranked["postings"] >= 2].head(CORE_MINIMUM)
    rest = ranked.drop(core.index)
    supporting = rest[(rest["share"] >= SUPPORTING_SHARE) & (rest["postings"] >= 2)].head(SUPPORTING_LIMIT)
    tier[core.index], tier[supporting.index] = "Core", "Supporting"
    tier[alternatives.index[alternatives["share"] >= SUPPORTING_SHARE]] = "Alternative"
    flagged = current_demand(onet, role)
    skills = table.assign(tier=tier, current=table["skill"].isin(flagged))
    return RoleProfile(role, skills[skills["tier"] != ""].reset_index(drop=True), len(subset), scope, relaxed,
                       _category_focus(table, jobs))


def _category_focus(role_table: pd.DataFrame, jobs: pd.DataFrame) -> dict[str, float]:
    """How much more a role mentions each skill category than postings in general do."""
    everywhere = skill_demand(jobs).groupby("category")["share"].sum()
    here = role_table.groupby("category")["share"].sum()
    return (here / everywhere).fillna(0.0).to_dict()


def language_credit(profile: RoleProfile, have) -> float:
    """Credit from 0 to 1 for the language group: the user's best language relative to the most requested one."""
    main = profile.main_language
    if main is None:
        return 0.0
    if main["skill"] in have:
        return 1.0
    known = profile.alternatives[profile.alternatives["skill"].isin(have)]
    return float(known["share"].max() / main["share"]) if len(known) else 0.0


def coverage(table: pd.DataFrame, have, language_score: float = 0.0) -> float:
    """Weighted share of skills the user has, weighted by how often employers ask for each one."""
    total = table["share"].sum()
    if not total:
        return 0.0
    credit = [language_score if s in GENERAL_LANGUAGES else float(s in have) for s in table["skill"]]
    return float((table["share"] * credit).sum() / total)


def relevant_additions(profile: RoleProfile, onet: pd.DataFrame, have) -> pd.DataFrame:
    """In-demand skills from O*NET that the older postings miss.

    O*NET lists cover broad occupations ("Software Developers"), so a language or framework is suggested only
    if it belongs to a language the role's postings or the user already use.
    """
    catalogue = load_catalogue()
    in_profile = set(profile.skills["skill"])
    languages = {s for s, item in catalogue.items() if item.category == "Programming"}
    used = (set(profile.core["skill"]) | set(expand_skills(profile.core["skill"]))) & languages
    rows = []
    for row in onet[onet["role"] == profile.role].drop_duplicates("skill").itertuples():
        item = catalogue[row.skill]
        needs = (set(item.implies) | set(item.prerequisites)) & languages
        off_path = row.skill in languages or (needs and not needs & used)
        if row.skill not in in_profile and row.skill not in have and not off_path and item.category != "Professional":
            rows.append((row.skill, item.category, item.stage, row.occupation, profile.focus.get(item.category, 0.0)))
    table = pd.DataFrame(rows, columns=["skill", "category", "stage", "occupation", "focus"])
    return table.sort_values(["focus", "stage"], ascending=[False, True]).reset_index(drop=True)


def analyse_gap(profile: RoleProfile, user_skills, onet: pd.DataFrame) -> GapReport:
    """Compare a user's skills with a role profile.

    score = 100 x (0.80 x core coverage + 0.20 x supporting coverage), technical skills only.
    """
    known = expand_skills(user_skills)
    core, supporting = profile.core, profile.supporting
    core_coverage, supporting_coverage = (
        coverage(table, known, language_credit(profile, known)) for table in (core, supporting))
    if supporting.empty:
        score = core_coverage
    else:
        score = CORE_WEIGHT * core_coverage + SUPPORTING_WEIGHT * supporting_coverage
    technical = pd.concat([core, supporting])
    owned = pd.concat([technical, profile.alternatives])
    missing = technical[~technical["skill"].isin(known)].copy()
    # Priority: how often employers ask, raised by half when O*NET flags the skill as in demand today.
    missing["priority"] = missing["share"] * missing["current"].map({True: 1.5, False: 1.0}).astype(float)
    # Another language matters less once the user knows one the role accepts.
    is_language = missing["skill"].isin(GENERAL_LANGUAGES)
    missing.loc[is_language, "priority"] *= 1 - 0.7 * language_credit(profile, known)
    has_peer = [any(s in group and group & known.keys() for group in PEER_GROUPS) for s in missing["skill"]]
    missing.loc[has_peer, "priority"] *= 0.5
    missing = missing.sort_values("priority", ascending=False).reset_index(drop=True)
    wanted_soft = profile.professional["skill"].tolist()
    listed = set(profile.skills["skill"])
    return GapReport(
        score=round(100 * score, 1),
        core_coverage=core_coverage,
        supporting_coverage=supporting_coverage,
        matched=owned[owned["skill"].isin(known)].reset_index(drop=True),
        missing=missing,
        current_additions=relevant_additions(profile, onet, known),
        implied={s: source for s, source in known.items() if source and s in set(owned["skill"])},
        professional_have=[s for s in wanted_soft if s in known],
        professional_missing=[s for s in wanted_soft if s not in known],
        other_skills=[s for s, source in known.items() if not source and s not in listed],
    )


def match_description(required: list[str], preferred: list[str], user_skills) -> dict:
    """Score a user against one job description.

    score = 100 x (0.80 x required found + 0.20 x preferred found), all listed skills weighted equally.
    If the description lists only one kind, that kind carries the whole score.
    """
    known = expand_skills(user_skills)
    technical = [[s for s in group if not is_professional(s)] for group in (required, preferred)]
    parts = [len([s for s in group if s in known]) / len(group) if group else None for group in technical]
    if parts[0] is None and parts[1] is None:
        score = None
    elif parts[1] is None or parts[0] is None:
        score = parts[0] if parts[1] is None else parts[1]
    else:
        score = REQUIRED_WEIGHT * parts[0] + PREFERRED_WEIGHT * parts[1]
    soft = [s for s in dict.fromkeys([*required, *preferred]) if is_professional(s)]
    return {
        "score": None if score is None else round(100 * score, 1),
        "required_coverage": parts[0], "preferred_coverage": parts[1],
        "required_have": [s for s in technical[0] if s in known],
        "required_missing": [s for s in technical[0] if s not in known],
        "preferred_have": [s for s in technical[1] if s in known],
        "preferred_missing": [s for s in technical[1] if s not in known],
        "professional_have": [s for s in soft if s in known],
        "professional_missing": [s for s in soft if s not in known],
        "implied": {s: src for s, src in known.items() if src and s in {*technical[0], *technical[1]}},
    }


def gap_summary(profile: RoleProfile, report: GapReport) -> str:
    """Plain-language summary built only from computed values."""
    core = profile.core
    have = int(core["skill"].isin(report.matched["skill"]).sum())
    text = (f"You have {have} of the {len(core)} core skills for {profile.role}, based on "
            f"{profile.postings:,} postings.")
    top = report.missing.head(3)
    if len(top):
        parts = [f"{r.skill} ({r.share:.0%} of postings)" for r in top.itertuples()]
        text += f" The most useful gaps to close are {', '.join(parts[:-1]) + ' and ' + parts[-1] if len(parts) > 1 else parts[0]}."
    else:
        text += " No technical gaps were found against the core and supporting skills."
    return text
