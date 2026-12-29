"""Load bundled data and validate user-uploaded job listings."""

from __future__ import annotations

import io
import sys
from functools import lru_cache

import numpy as np
import pandas as pd

from . import data_cleaning as dc
from .utils import NOT_STATED, PROCESSED, REFERENCE

MAX_UPLOAD_MB = 10
MAX_UPLOAD_ROWS = 20_000

SOURCES = {
    "Dice.com (US)": {
        "description": "U.S. Technology Jobs on Dice.com, 22,000 listings crawled by PromptCloud",
        "url": "https://www.kaggle.com/datasets/PromptCloudHQ/us-technology-jobs-on-dicecom",
        "licence": "CC BY-SA 4.0",
        "period": "Crawl published on Kaggle in 2017. Posting dates are relative (\"2 weeks ago\"), so no exact dates.",
    },
    "Naukri.com (India)": {
        "description": "Jobs on Naukri.com, 22,000 listings crawled by PromptCloud",
        "url": "https://www.kaggle.com/datasets/PromptCloudHQ/jobs-on-naukricom",
        "licence": "CC BY-NC-SA 4.0 (non-commercial)",
        "period": "Posting dates run from January 2015 to January 2017.",
    },
}

# Accepted column names in uploaded files, lower case with spaces and underscores removed.
_COLUMN_ALIASES = {
    "title": ("title", "jobtitle", "position", "role", "designation"),
    "description": ("description", "jobdescription", "details", "jobdetails", "summary", "responsibilities"),
    "company": ("company", "companyname", "employer", "organisation", "organization"),
    "location": ("location", "joblocation", "joblocationaddress", "city", "place"),
    "country": ("country", "countrycode"),
    "experience": ("experience", "experiencerequired", "experiencelevel", "yearsofexperience", "exp"),
    "employment": ("employmenttype", "jobtype", "type", "employmenttypejobstatus", "worktype"),
    "skills_text": ("skills", "keyskills", "requiredskills", "skillset"),
    "salary_min": ("salarymin", "minsalary", "minimumsalary"),
    "salary_max": ("salarymax", "maxsalary", "maximumsalary"),
    "currency": ("currency", "salarycurrency"),
    "posted": ("posted", "dateposted", "postdate", "posteddate", "publicationdate", "date"),
    "source": ("source", "sourcetype", "sitename"),
}


class DatasetError(ValueError):
    """Raised with a message that can be shown to the user."""


def empty_jobs() -> pd.DataFrame:
    return pd.DataFrame(columns=dc.COLUMNS)


@lru_cache(maxsize=1)
def load_bundled_jobs() -> pd.DataFrame:
    """Return all bundled postings. The two sources stay in separate files because licences differ."""
    # Text excerpts stay on disk: no page needs all of them, and small hosts have little memory.
    columns = [c for c in dc.COLUMNS if c != "excerpt"]
    frames = [pd.read_parquet(path, columns=columns) for path in sorted(PROCESSED.glob("jobs_*.parquet"))]
    if not frames:
        return empty_jobs()
    jobs = pd.concat(frames, ignore_index=True)
    for column in ("required_skills", "preferred_skills", "certifications"):
        # Interning keeps one copy of each skill name instead of one per posting.
        jobs[column] = [[sys.intern(v) for v in values] if values is not None else [] for values in jobs[column]]
    return jobs


@lru_cache(maxsize=1)
def load_onet() -> pd.DataFrame:
    """O*NET 30.3 technology skills flagged as in demand, mapped to SkillMap roles."""
    return pd.read_csv(REFERENCE / "onet_in_demand.csv")


@lru_cache(maxsize=1)
def load_onet_occupations() -> pd.DataFrame:
    return pd.read_csv(REFERENCE / "onet_occupations.csv")


@lru_cache(maxsize=1)
def load_postings_index() -> pd.DataFrame:
    """Indeed Hiring Lab weekly job-postings index for technology sectors (1 Feb 2020 = 100)."""
    return pd.read_csv(REFERENCE / "indeed_postings_index.csv", parse_dates=["date"])


def _read_csv_bytes(data: bytes) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(io.BytesIO(data), encoding=encoding, nrows=MAX_UPLOAD_ROWS + 1, dtype=str,
                               on_bad_lines="skip")
        except UnicodeDecodeError:
            continue
        except (pd.errors.EmptyDataError, pd.errors.ParserError) as error:
            raise DatasetError("The file could not be read as a CSV table. Check that it is comma-separated "
                               "with a header row.") from error
    raise DatasetError("The file uses an unsupported text encoding. Save it as UTF-8 and upload it again.")


def read_user_jobs(data: bytes, filename: str = "upload.csv") -> tuple[pd.DataFrame, dict]:
    """Validate, clean and enrich an uploaded CSV. Returns the jobs and a cleaning report."""
    if not filename.lower().endswith(".csv"):
        raise DatasetError("Only CSV files are supported for job listings.")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise DatasetError(f"The file is larger than {MAX_UPLOAD_MB} MB. Split it or remove unused columns.")
    if not data.strip():
        raise DatasetError("The file is empty.")
    if b"\x00" in data[:4096]:
        raise DatasetError("This looks like a binary file, not a CSV. Export the sheet as CSV first.")
    raw = _read_csv_bytes(data)
    if len(raw) > MAX_UPLOAD_ROWS:
        raise DatasetError(f"The file has more than {MAX_UPLOAD_ROWS:,} rows. Upload a smaller extract.")
    lookup = {"".join(ch for ch in str(c).lower() if ch.isalnum()): c for c in raw.columns}
    mapping = {field: next((lookup[a] for a in names if a in lookup), None) for field, names in _COLUMN_ALIASES.items()}
    missing = [f for f in ("title", "description") if mapping[f] is None]
    if missing:
        raise DatasetError(
            f"The file needs a job title column and a job description column. Missing: {', '.join(missing)}. "
            f"Columns found: {', '.join(map(str, raw.columns[:12]))}."
        )
    if raw.empty:
        raise DatasetError("The file has a header row but no job listings.")

    def column(name: str) -> pd.Series:
        return raw[mapping[name]] if mapping[name] else pd.Series(np.nan, index=raw.index, dtype=object)

    jobs = pd.DataFrame({
        "title": column("title").fillna("").str.strip(),
        "company": column("company"),
        "description": column("description").map(dc.clean_text),
        "location": column("location").fillna(NOT_STATED).str.strip(),
        "country": column("country").fillna("Uploaded").str.strip(),
        "skills_text": column("skills_text").fillna(""),
        "employment_type": column("employment").map(dc.normalise_employment),
        "salary_min": pd.to_numeric(column("salary_min"), errors="coerce"),
        "salary_max": pd.to_numeric(column("salary_max"), errors="coerce"),
        "currency": column("currency").str.strip().str.upper(),
        "source": "Uploaded: " + column("source").fillna(filename).astype(str),
    })
    posted = pd.to_datetime(column("posted"), errors="coerce", utc=True, format="mixed")
    jobs["posted"] = posted.dt.strftime("%Y-%m")
    stated = column("experience").map(dc.parse_experience)
    fallback = jobs["description"].map(dc.parse_experience)
    pairs = [s if s[0] == s[0] else f for s, f in zip(stated, fallback)]
    jobs["experience_min"], jobs["experience_max"] = [p[0] for p in pairs], [p[1] for p in pairs]
    bad_salary = jobs["salary_min"].isna() | (jobs["salary_max"].fillna(jobs["salary_min"]) < jobs["salary_min"])
    jobs.loc[bad_salary | jobs["currency"].isna(), ["salary_min", "salary_max"]] = np.nan
    jobs["salary_max"] = jobs["salary_max"].fillna(jobs["salary_min"])

    report = {"rows_read": len(jobs)}
    jobs = jobs[(jobs["title"] != "") & (jobs["description"].str.len() >= 30)]
    report["dropped_incomplete"] = report["rows_read"] - len(jobs)
    before = len(jobs)
    jobs = dc.remove_duplicates(jobs) if before else jobs
    report["dropped_duplicates"] = before - len(jobs)
    if jobs.empty:
        raise DatasetError("No usable listings were found. Each row needs a title and a description of at least "
                           "30 characters.")
    jobs = dc.enrich(jobs)
    jobs["job_id"] = [f"upload-{i}" for i in range(len(jobs))]
    report["rows_kept"] = len(jobs)
    return jobs.reindex(columns=dc.COLUMNS).reset_index(drop=True), report
