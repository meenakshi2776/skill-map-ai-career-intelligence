"""End-to-end checks that run every page of the app without a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.data_loader import read_user_jobs
from src.utils import SAMPLE

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["overview", "demand", "profile", "gap", "job_description", "roadmap", "compare", "salaries", "data"]


def open_page(name: str, **state) -> AppTest:
    app = AppTest.from_file(APP, default_timeout=120)
    for key, value in state.items():
        app.session_state[key] = value
    app.run()
    app.switch_page(f"views/{name}.py").run()
    assert not app.exception
    return app


def click(app: AppTest, label: str) -> AppTest:
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception
    return app


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("skills", [[], ["Python", "SQL", "Tableau", "Communication"]])
def test_pages_open(page, skills):
    app = open_page(page, skills=skills)
    assert app.title


@pytest.mark.parametrize("page", PAGES)
def test_pages_work_with_uploaded_data(page):
    jobs, report = read_user_jobs((SAMPLE / "synthetic_job_listings.csv").read_bytes(), "listings.csv")
    open_page(page, user_jobs=jobs, user_report=report, dataset="My uploaded listings", skills=["Python"], target_role="DevOps Engineer")


@pytest.mark.parametrize("page", PAGES)
def test_pages_work_with_a_single_listing(page):
    data = b"title,description\nData Analyst,Prepare weekly reports with care for the finance team.\n"
    jobs, report = read_user_jobs(data, "one.csv")
    open_page(page, user_jobs=jobs, user_report=report, dataset="My uploaded listings", skills=["Python"])


def test_sample_resume_fills_the_profile_and_can_be_cleared():
    app = click(open_page("profile"), "Try a sample resume")
    assert {"Python", "Tableau"} <= set(app.session_state["skills"])
    app.switch_page("views/gap.py").run()
    assert any("core skills for Data Analyst" in m.value for m in app.markdown)
    app.switch_page("views/profile.py").run()
    click(app, "Clear my data")
    assert app.session_state["skills"] == [] and app.session_state["resume"] is None


def test_resume_upload_and_invalid_file():
    app = open_page("profile")
    app.file_uploader[0].upload("resume.txt", (SAMPLE / "sample_resume.txt").read_bytes(), "text/plain").run()
    assert not app.exception and "SQL" in app.session_state["skills"]
    app = open_page("profile")
    app.file_uploader[0].upload("resume.pdf", b"not a pdf", "application/pdf").run()
    assert not app.exception and "does not contain a PDF" in app.error[0].value


def test_job_description_flow():
    app = click(open_page("job_description", skills=["SQL", "Excel"]), "Use a sample description")
    assert any(h.value == "Junior Data Analyst" for h in app.header)
    assert any("of the technical skills in this description" in m.value for m in app.markdown)


def test_roadmap_progress_is_kept_between_pages():
    app = open_page("roadmap", skills=["SQL"])
    app.checkbox[0].check().run()
    done = app.session_state["done"]
    assert len(done) == 1
    app.switch_page("views/overview.py").run()
    app.switch_page("views/roadmap.py").run()
    assert app.session_state["done"] == done and app.checkbox[0].value
    click(app, "Move finished steps to my skills")
    assert done[0] in app.session_state["skills"]


def test_listing_upload_switches_the_dataset_and_can_be_removed():
    app = click(open_page("data"), "Try 12 synthetic listings")
    assert app.session_state["dataset"] == "My uploaded listings"
    click(app, "Remove my listings")
    assert app.session_state["user_jobs"] is None and app.session_state["dataset"] == "Bundled historical postings"


def test_demand_filters_with_no_results():
    app = open_page("demand")
    next(s for s in app.selectbox if s.label == "Role").select("AI/ML Engineer")
    next(s for s in app.selectbox if s.label == "Employment type").select("Part-time").run()
    assert not app.exception and any("No postings match" in i.value for i in app.info)
