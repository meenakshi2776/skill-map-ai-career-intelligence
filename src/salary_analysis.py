"""Salary statistics from postings that state an annual range."""

from __future__ import annotations

from itertools import combinations

import pandas as pd

from .utils import EXPERIENCE_LEVELS, NOT_STATED, expand_skills, is_professional

MINIMUM_SAMPLE = 10


def salary_records(jobs: pd.DataFrame, currency: str | None = None) -> pd.DataFrame:
    """Postings with a stated range, plus its midpoint. Currencies are never converted or mixed."""
    table = jobs.dropna(subset=["salary_min", "salary_max", "currency"])
    if currency:
        table = table[table["currency"] == currency]
    return table.assign(midpoint=(table["salary_min"].astype(float) + table["salary_max"].astype(float)) / 2)


def available_currencies(jobs: pd.DataFrame) -> list[str]:
    counts = salary_records(jobs)["currency"].value_counts()
    return counts[counts >= MINIMUM_SAMPLE].index.tolist()


def salary_by(records: pd.DataFrame, column: str, minimum: int = MINIMUM_SAMPLE) -> pd.DataFrame:
    """Quartiles of range midpoints per group. Groups below the minimum sample are left out."""
    columns = [column, "postings", "p25", "median", "p75"]
    valid = records[records[column].notna() & ~records[column].isin([NOT_STATED, "Other"])]
    if valid.empty:
        return pd.DataFrame(columns=columns)
    grouped = valid.groupby(column)["midpoint"]
    table = grouped.quantile([0.25, 0.5, 0.75]).unstack().set_axis(["p25", "median", "p75"], axis=1)
    table.insert(0, "postings", grouped.size())
    table = table[table["postings"] >= minimum].reset_index()
    if column == "experience_level":
        table[column] = pd.Categorical(table[column], EXPERIENCE_LEVELS, ordered=True)
        return table.sort_values(column).astype({column: str})[columns].reset_index(drop=True)
    return table.sort_values("median", ascending=False)[columns].reset_index(drop=True)


def salary_by_skill(records: pd.DataFrame, minimum: int = 15, top: int = 15) -> pd.DataFrame:
    """Median midpoint of postings that mention a skill. This is an association, not an effect of the skill."""
    rows = [
        (skill, midpoint)
        for skills, extra, midpoint in zip(records["required_skills"], records["preferred_skills"], records["midpoint"])
        for skill in {*skills, *extra} if not is_professional(skill)
    ]
    table = pd.DataFrame(rows, columns=["skill", "midpoint"])
    return salary_by(table, "skill", minimum).head(top)


def salary_by_pair(records: pd.DataFrame, minimum: int = 12, top: int = 10) -> pd.DataFrame:
    """Median midpoint of postings that mention two technical skills together."""
    rows = []
    for skills, extra, midpoint in zip(records["required_skills"], records["preferred_skills"], records["midpoint"]):
        technical = sorted(s for s in {*skills, *extra} if not is_professional(s))
        rows += [(f"{a} + {b}", midpoint) for a, b in combinations(technical, 2)
                 if b not in expand_skills([a]) and a not in expand_skills([b])]
    return salary_by(pd.DataFrame(rows, columns=["pair", "midpoint"]), "pair", minimum).head(top)


def coverage_note(jobs: pd.DataFrame, records: pd.DataFrame) -> str:
    share = len(records) / len(jobs) if len(jobs) else 0
    return f"{len(records):,} of {len(jobs):,} postings ({share:.1%}) state a usable annual range"


def format_money(value: float, currency: str) -> str:
    if currency == "INR":
        return f"\u20b9{value / 100_000:.1f} lakh"
    symbol = {"USD": "$", "GBP": "\u00a3", "EUR": "\u20ac"}.get(currency, f"{currency} ")
    return f"{symbol}{value / 1000:,.0f}k"
