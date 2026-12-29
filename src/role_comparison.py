"""Side-by-side comparison of roles, based on posting data."""

from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from .data_cleaning import CERTIFICATIONS
from .skill_demand import skill_demand
from .utils import EXPERIENCE_LEVELS, NOT_STATED, PROCESSED

GROUPS = {
    "Programming languages": ["Programming"],
    "Machine learning": ["Machine learning"],
    "Data skills": ["Data & analytics", "Databases"],
    "Frameworks, web and cloud tools": ["Web & APIs", "Cloud & DevOps"],
    "Security and networking": ["Security & networking"],
    "Business and process": ["Business & process"],
    "Professional skills": ["Professional"],
}


@lru_cache(maxsize=1)
def load_responsibilities() -> dict:
    return json.loads((PROCESSED / "role_responsibilities.json").read_text(encoding="utf-8"))


def compare_skills(jobs: pd.DataFrame, roles: list[str], group: str, top: int = 8) -> pd.DataFrame:
    """Share of each role's postings that mention the skills of one group. Rows: skills. Columns: roles."""
    tables = {}
    for role in roles:
        demand = skill_demand(jobs[jobs["role"] == role])
        tables[role] = demand[demand["category"].isin(GROUPS[group])].set_index("skill")["share"]
    matrix = pd.DataFrame(tables).astype(float).fillna(0.0)
    if matrix.empty:
        return matrix
    return matrix.loc[matrix.max(axis=1).sort_values(ascending=False).index].head(top)


def shared_and_distinct(jobs: pd.DataFrame, first: str, second: str, minimum: float = 0.08) -> dict[str, list[str]]:
    """Skills common to both roles, and those at least twice as frequent in one of them."""
    a = skill_demand(jobs[jobs["role"] == first], include_professional=False).set_index("skill")["share"]
    b = skill_demand(jobs[jobs["role"] == second], include_professional=False).set_index("skill")["share"]
    table = pd.DataFrame({"a": a, "b": b}).astype(float).fillna(0.0)
    both = table[(table.min(axis=1) >= minimum)]
    only_a = table[(table["a"] >= minimum) & (table["a"] >= 2 * table["b"])]
    only_b = table[(table["b"] >= minimum) & (table["b"] >= 2 * table["a"])]
    return {
        "shared": both.sum(axis=1).sort_values(ascending=False).head(8).index.tolist(),
        first: (only_a["a"] - only_a["b"]).sort_values(ascending=False).head(8).index.tolist(),
        second: (only_b["b"] - only_b["a"]).sort_values(ascending=False).head(8).index.tolist(),
    }


def compare_facts(jobs: pd.DataFrame, roles: list[str]) -> pd.DataFrame:
    """Experience, degree and certification facts for each role, with the sample size behind them."""
    rows = []
    for role in roles:
        subset = jobs[jobs["role"] == role]
        years = subset["experience_min"].dropna()
        stated = subset[subset["education"] != NOT_STATED]
        levels = subset.loc[subset["experience_level"] != NOT_STATED, "experience_level"]
        certificates = subset["certifications"].explode().value_counts()
        certificates = certificates[certificates >= 3].head(3)
        rows.append({
            "Role": role,
            "Postings": len(subset),
            "Median minimum experience": f"{years.median():.0f} years" if len(years) >= 10 else "Too few postings",
            "Open to 0-1 years": f"{(levels == EXPERIENCE_LEVELS[0]).mean():.0%}" if len(levels) >= 10 else "Too few postings",
            "Postings naming a degree": f"{len(stated) / len(subset):.0%}" if len(subset) else "No data",
            "Most frequent certifications": ", ".join(f"{c} ({n})" for c, n in certificates.items() if c in CERTIFICATIONS)
            or "None named in 3 or more postings",
        })
    return pd.DataFrame(rows).set_index("Role")
