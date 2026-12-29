"""Dataset loading, validation and cleaning."""

import math

import pandas as pd
import pytest

from src import data_cleaning as dc
from src.data_loader import SOURCES, DatasetError, load_onet, load_postings_index, read_user_jobs
from src.utils import PLANNING_ROLES, PROCESSED, load_catalogue

LONG = "Requires Python and SQL for reporting work in a small analytics team."


def test_bundled_jobs_have_expected_columns_and_sources(jobs):
    assert len(jobs) > 20_000
    assert list(jobs.columns) == [c for c in dc.COLUMNS if c != "excerpt"]
    assert set(jobs["source"]) == set(SOURCES)
    assert jobs["job_id"].is_unique


def test_bundled_skills_exist_in_catalogue(jobs):
    used = {s for column in ("required_skills", "preferred_skills") for skills in jobs[column] for s in skills}
    assert used <= set(load_catalogue())


def test_bundled_excerpts_hold_no_contact_details():
    excerpts = pd.concat(pd.read_parquet(path, columns=["excerpt"]) for path in PROCESSED.glob("jobs_*.parquet"))["excerpt"]
    assert len(excerpts) > 20_000 and not excerpts.str.contains(r"[\w.]+@[\w.]+\.\w+", regex=True).any()


def test_every_planning_role_has_postings_and_current_demand(jobs):
    assert set(PLANNING_ROLES) <= set(jobs["role"])
    assert set(load_onet()["role"]) == set(PLANNING_ROLES)


def test_postings_index_is_complete():
    index = load_postings_index()
    assert index["index"].notna().all() and (index["index"] > 0).all()


def test_upload_is_cleaned_and_labelled(synthetic):
    assert len(synthetic) == 12
    assert synthetic["source"].str.contains("Synthetic").all()
    first = synthetic.iloc[0]
    assert first["role"] == "Data Analyst" and first["salary_min"] == 400_000 and first["posted"] == "2026-11"


def test_upload_accepts_other_column_names(make_csv):
    jobs, _ = read_user_jobs(make_csv(**{"Job Title": ["QA Engineer"], "Job Description": [LONG]}), "x.csv")
    assert jobs.iloc[0]["role"] == "QA Engineer"


def test_upload_drops_duplicates_and_incomplete_rows(make_csv):
    data = make_csv(title=["Analyst", "Analyst", "", "Tester"], description=[LONG, LONG, LONG, "short"])
    jobs, report = read_user_jobs(data, "x.csv")
    assert len(jobs) == 1
    assert report == {"rows_read": 4, "dropped_incomplete": 2, "dropped_duplicates": 1, "rows_kept": 1}


def test_salary_without_currency_is_ignored(make_csv):
    jobs, _ = read_user_jobs(make_csv(title=["Analyst"], description=[LONG], salary_min=[10], salary_max=[20]), "x.csv")
    assert jobs["salary_min"].isna().all()


@pytest.mark.parametrize(("data", "name", "message"), [
    (b"", "a.csv", "empty"), (b"a,b\n1,2\n", "a.csv", "Missing"), (b"title,description\n", "a.csv", "no job listings"),
    (b"PK\x03\x04\x00\x00", "a.csv", "binary"), (b"x", "a.xlsx", "Only CSV"),
    (b"title,description\nAnalyst,short\n", "a.csv", "No usable"),
])
def test_invalid_uploads_explain_the_problem(data, name, message):
    with pytest.raises(DatasetError, match=message):
        read_user_jobs(data, name)


@pytest.mark.parametrize(("title", "role"), [
    ("Senior Machine Learning Engineer", "AI/ML Engineer"), ("Data Scientist - NLP", "AI/ML Engineer"), ("Data Scientist", "Data Scientist"),
    ("Tableau Developer", "Data Analyst"), ("Java Developer", "Backend Developer"), ("Javascript Developer", "Frontend Developer"),
    ("AWS Cloud Engineer", "Cloud Engineer"), ("Information Security Analyst", "Cybersecurity Analyst"), ("Full-Stack Engineer", "Full Stack Developer"),
    ("Business Analyst", "Business Analyst"), ("Python/Django Developer", "Python Developer"), ("Chef", "Other"),
    ("Technical Recruiter - Java", "Other"), ("", "Other"),
])
def test_title_rules(title, role):
    assert dc.assign_role(title) == role


@pytest.mark.parametrize(("text", "expected"), [
    ("3 - 7 yrs", (3, 7)), ("5+ years of experience with Java", (5, None)), ("Freshers welcome", (0, None)),
    ("At least 4 years of hands-on experience and 2 years of SQL experience", (4, None)),
    ("Our company was founded 25 years ago and has grown every year since that time", (None, None)), ("", (None, None)),
])
def test_experience(text, expected):
    result = tuple(None if math.isnan(v) else v for v in dc.parse_experience(text))
    assert result == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("Full Time, Employee", "Full-time"), ("C2H Independent", "Contract to hire"), ("Contract W2, 6 Months", "Contract"),
    ("Internship", "Internship"), (None, "Not stated"),
])
def test_employment_type(value, expected):
    assert dc.normalise_employment(value) == expected


def test_locations_are_normalised():
    assert dc.normalise_india_location("Bangalore, Chennai") == "Bengaluru"
    assert dc.normalise_india_location("Gurgaon") == "Delhi NCR"
    assert dc.normalise_us_location("Atlanta, GA") == "GA"
    assert dc.normalise_us_location("Remote") == "Not stated"


def test_contact_details_are_removed():
    cleaned = dc.remove_contacts("Mail a.b@example.com or call 040-1234-5678. Pay 2,00,000 to 4,00,000.")
    assert "@" not in cleaned and "5678" not in cleaned and "2,00,000" in cleaned
