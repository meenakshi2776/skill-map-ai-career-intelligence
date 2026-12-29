"""Skill frequency, combinations and change over time."""

from __future__ import annotations

import json
from collections import Counter
from itertools import combinations

import numpy as np
import pandas as pd

from .utils import PROCESSED, is_professional, skill_category


def skill_sets(jobs: pd.DataFrame) -> list[set[str]]:
    return [set(a) | set(b) for a, b in zip(jobs["required_skills"], jobs["preferred_skills"])]


def skill_demand(jobs: pd.DataFrame, category: str | None = None, include_professional: bool = True) -> pd.DataFrame:
    """Share of postings that mention each skill, split into required and preferred mentions."""
    columns = ["skill", "category", "postings", "share", "required", "preferred"]
    if jobs.empty:
        return pd.DataFrame(columns=columns)
    required = Counter(s for skills in jobs["required_skills"] for s in set(skills))
    preferred = Counter(s for skills in jobs["preferred_skills"] for s in set(skills))
    rows = [(s, skill_category(s), required[s] + preferred[s], required[s], preferred[s])
            for s in required.keys() | preferred.keys()]
    table = pd.DataFrame(rows, columns=["skill", "category", "postings", "required", "preferred"])
    if category:
        table = table[table["category"] == category]
    if not include_professional:
        table = table[~table["skill"].map(is_professional).astype(bool)]
    table["share"] = table["postings"] / len(jobs)
    return table.sort_values(["postings", "skill"], ascending=[False, True])[columns].reset_index(drop=True)


def demand_by_group(jobs: pd.DataFrame, group: str, skills: list[str], groups: list[str]) -> pd.DataFrame:
    """Matrix of shares: rows are skills, columns are values of ``group``."""
    result = {}
    for value in groups:
        subset = jobs[jobs[group] == value]
        shares = skill_demand(subset).set_index("skill")["share"]
        result[value] = shares.reindex(skills).fillna(0.0) if len(subset) else pd.Series(0.0, index=skills)
    return pd.DataFrame(result, index=skills)


def skill_combinations(jobs: pd.DataFrame, top: int = 15, minimum: int = 20, candidates: int = 60) -> pd.DataFrame:
    """Pairs of technical skills requested together.

    Lift is how many times more often the pair appears than it would if the two skills were unrelated.
    Pairs where one skill implies the other are skipped because their overlap is true by definition.
    """
    from .utils import expand_skills

    columns = ["pair", "postings", "share", "lift"]
    popular = skill_demand(jobs, include_professional=False).head(candidates)
    allowed, n = set(popular["skill"]), len(jobs)
    single = dict(zip(popular["skill"], popular["postings"]))
    pairs = Counter(p for skills in skill_sets(jobs) for p in combinations(sorted(skills & allowed), 2))
    rows = []
    for (a, b), together in pairs.items():
        if together < minimum or b in expand_skills([a]) or a in expand_skills([b]):
            continue
        rows.append((f"{a} + {b}", together, together / n, together * n / (single[a] * single[b])))
    table = pd.DataFrame(rows, columns=columns)
    # Ranking by postings alone returns the most common skills again, so weight by lift.
    table["rank"] = table["postings"] * np.log2(table["lift"].clip(lower=1.0)) if len(table) else []
    return table.sort_values("rank", ascending=False).head(top)[columns].reset_index(drop=True)


def monthly_trend(jobs: pd.DataFrame, skills: list[str], minimum: int = 80) -> pd.DataFrame:
    """Share of dated postings per month that mention each skill. Months with few postings are left out."""
    dated = jobs.dropna(subset=["posted"])
    sizes = dated["posted"].value_counts()
    months = sorted(m for m, n in sizes.items() if n >= minimum)
    rows = []
    for month in months:
        subset = dated[dated["posted"] == month]
        shares = skill_demand(subset).set_index("skill")["share"]
        rows += [(month, s, float(shares.get(s, 0.0)), len(subset)) for s in skills]
    return pd.DataFrame(rows, columns=["month", "skill", "share", "postings"])


def emerging_skills(jobs: pd.DataFrame, onet: pd.DataFrame, role: str, ceiling: float = 0.05) -> pd.DataFrame:
    """Skills O*NET now flags as in demand that were rare in the role's historical postings."""
    subset = jobs[jobs["role"] == role]
    flagged = onet[onet["role"] == role].drop_duplicates("skill")
    if subset.empty or flagged.empty:
        return pd.DataFrame(columns=["skill", "share", "occupation"])
    shares = skill_demand(subset).set_index("skill")["share"]
    table = flagged[["skill", "occupation"]].assign(share=flagged["skill"].map(shares).fillna(0.0).to_numpy())
    return table[table["share"] < ceiling].sort_values("share")[["skill", "share", "occupation"]].reset_index(drop=True)


def load_skill_map() -> pd.DataFrame:
    """Precomputed positions for the skill map (see scripts/build_dataset.py)."""
    data = json.loads((PROCESSED / "skill_map.json").read_text(encoding="utf-8"))
    table = pd.DataFrame(data["skills"])
    table["region_name"] = table["region"].astype(str).map(data["regions"])
    table["share"] = table["postings"] / data["postings"]
    table.attrs.update(width=data["width"], height=data["height"])
    return table
