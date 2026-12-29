"""Shared fixtures. Tests use synthetic records and the bundled files; no network access is needed."""

import io

import pandas as pd
import pytest

from src import data_loader
from src.skill_extractor import SkillExtractor
from src.utils import SAMPLE


@pytest.fixture(scope="session")
def extractor():
    return SkillExtractor()


@pytest.fixture(scope="session")
def jobs():
    return data_loader.load_bundled_jobs()


@pytest.fixture(scope="session")
def onet():
    return data_loader.load_onet()


@pytest.fixture(scope="session")
def synthetic():
    data = (SAMPLE / "synthetic_job_listings.csv").read_bytes()
    return data_loader.read_user_jobs(data, "synthetic_job_listings.csv")[0]


@pytest.fixture
def make_csv():
    def build(**columns) -> bytes:
        buffer = io.StringIO()
        pd.DataFrame(columns).to_csv(buffer, index=False)
        return buffer.getvalue().encode()

    return build


def toy_jobs(rows) -> pd.DataFrame:
    """Rows of (role, required, preferred) as a minimal postings table."""
    return pd.DataFrame([{
        "job_id": str(i), "title": role, "company": f"Company {i}", "role": role, "country": "India", "location": "Pune",
        "experience_min": 2.0, "experience_max": 4.0, "experience_level": "Junior (2-4 yrs)", "employment_type": "Full-time",
        "required_skills": required, "preferred_skills": preferred, "education": "Bachelor's", "certifications": [],
        "salary_min": None, "salary_max": None, "currency": None, "posted": None, "source": "test", "excerpt": "",
    } for i, (role, required, preferred) in enumerate(rows)])
