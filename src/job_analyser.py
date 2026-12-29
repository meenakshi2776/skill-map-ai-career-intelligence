"""Filtering and summary figures for job postings."""

from __future__ import annotations

import pandas as pd

from .utils import EXPERIENCE_LEVELS, NOT_STATED

ALL = "All"


def filter_jobs(jobs: pd.DataFrame, role: str = ALL, country: str = ALL, location: str = ALL,
                experience: str = ALL, employment: str = ALL) -> pd.DataFrame:
    """Return postings that satisfy every filter that is not "All"."""
    mask = pd.Series(True, index=jobs.index)
    for column, value in (("role", role), ("country", country), ("location", location),
                          ("experience_level", experience), ("employment_type", employment)):
        if value and value != ALL:
            mask &= jobs[column] == value
    return jobs[mask]


def counts(jobs: pd.DataFrame, column: str, top: int | None = None, drop_unknown: bool = True) -> pd.DataFrame:
    """Postings per value of a column, with shares of the postings that state a value."""
    values = jobs[column].dropna()
    if drop_unknown:
        values = values[~values.isin([NOT_STATED, "Other"])]
    table = values.value_counts().rename_axis(column).reset_index(name="postings")
    table["share"] = table["postings"] / max(int(table["postings"].sum()), 1)
    return table.head(top) if top else table


def experience_distribution(jobs: pd.DataFrame) -> pd.DataFrame:
    table = counts(jobs, "experience_level").set_index("experience_level")
    return table.reindex(EXPERIENCE_LEVELS).fillna(0).reset_index()


def summary(jobs: pd.DataFrame) -> dict:
    """Headline facts used on the overview page."""
    return {
        "postings": len(jobs),
        "companies": int(jobs["company"].nunique()) if len(jobs) else 0,
        "roles": int(jobs.loc[jobs["role"] != "Other", "role"].nunique()) if len(jobs) else 0,
        "sources": sorted(jobs["source"].dropna().unique()) if len(jobs) else [],
        "experience_stated": float((jobs["experience_level"] != NOT_STATED).mean()) if len(jobs) else 0.0,
    }


def options(jobs: pd.DataFrame, column: str, minimum: int = 1) -> list[str]:
    """Filter choices, most frequent first, without unknown values."""
    if jobs.empty:
        return [ALL]
    values = jobs[column].dropna().value_counts()
    return [ALL] + [v for v, n in values.items() if n >= minimum and v not in (NOT_STATED, "")]
