"""Resume and job description parsing, including invalid files."""

import io

import docx
import pymupdf
import pytest

from src.job_description_parser import JobDescriptionError, find_title, parse_job_description
from src.resume_parser import MAX_RESUME_MB, ResumeError, improvement_suggestions, parse_resume, relevant_projects
from src.utils import SAMPLE

RESUME = (SAMPLE / "sample_resume.txt").read_text(encoding="utf-8")
SKILLS = {"Python", "SQL", "C", "Pandas", "NumPy", "Scikit-learn", "Excel", "Tableau", "Git", "MySQL"}


def as_pdf(text: str, **options) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 50), text.split("\n"), fontsize=8)
    return document.tobytes(**options)


def as_docx(text: str) -> bytes:
    document, buffer = docx.Document(), io.BytesIO()
    for line in text.split("\n"):
        document.add_paragraph(line)
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Cloud", "AWS and Docker"
    document.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(("data", "name"), [(RESUME.encode(), "r.txt"), (as_pdf(RESUME), "r.PDF"), (as_docx(RESUME), "r.docx")])
def test_all_formats_give_skills_and_sections(data, name):
    resume = parse_resume(data, name)
    assert SKILLS <= set(resume.skills)
    assert {"Education", "Projects", "Experience", "Certifications", "Skills"} <= set(resume.sections)
    assert len(resume.sections["Projects"]) == 3
    assert "Example Institute" in resume.sections["Education"][0]


def test_docx_tables_are_read():
    assert {"AWS", "Docker"} <= set(parse_resume(as_docx(RESUME), "r.docx").skills)


def test_nothing_is_invented():
    resume = parse_resume(RESUME.encode(), "r.txt")
    for lines in resume.sections.values():
        for line in lines:
            assert line in RESUME


@pytest.mark.parametrize(("data", "name", "message"), [
    (b"", "r.pdf", "empty"), (b"hello", "r.exe", "Unsupported"), (b"hello", "resume", "Unsupported"), (b"not a pdf at all", "r.pdf", "does not contain a PDF"),
    (b"%PDF-1.4 broken", "r.pdf", "could not be opened|no text|Almost"), (b"plain", "r.docx", "does not contain a Word"),
    (b"PK\x03\x04 broken", "r.docx", "could not be opened"), (b"\x00\x01\x02" * 50, "r.txt", "not plain text"),
    (b"short", "r.txt", "Almost no text"), (b"x" * (MAX_RESUME_MB * 1024 * 1024 + 1), "r.txt", "larger than"),
    (as_pdf(""), "scan.pdf", "Almost no text"),
    (as_pdf(RESUME, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner"), "locked.pdf", "password"),
])
def test_invalid_files_are_explained(data, name, message):
    with pytest.raises(ResumeError, match=message):
        parse_resume(data, name)


def test_projects_and_suggestions():
    resume = parse_resume(RESUME.encode(), "r.txt")
    lines = relevant_projects(resume, ["SQL", "Tableau"])
    assert lines and all(set(item["skills"]) <= {"SQL", "Tableau"} for item in lines)
    tips = " ".join(improvement_suggestions(resume, ["Power BI"]))
    assert "Power BI" in tips and "only where you have really used them" in tips and "GitHub" in tips


def test_sample_job_description():
    job = parse_job_description((SAMPLE / "sample_job_description.txt").read_text(encoding="utf-8"))
    assert job.title == "Junior Data Analyst" and job.role == "Data Analyst" and job.experience == "0 to 2 years"
    assert {"SQL", "Excel", "Statistics", "Communication"} <= set(job.required)
    assert set(job.preferred) == {"Python", "Pandas", "ETL", "Data warehousing", "AWS"}
    assert len(job.responsibilities) == 4 and "Bachelor" in job.education[0]


@pytest.mark.parametrize(("text", "title"), [
    ("Position: QA Lead\nDetails follow", "QA Lead"), ("Senior Python Developer\nWe build tools.", "Senior Python Developer"),
    ("Acme is hiring a backend engineer to join the team.", "backend engineer"), ("A great place to work.", ""),
])
def test_titles(text, title):
    assert find_title(text) == title


def test_unclear_title_uses_the_classifier():
    text = ("Join our team. You will monitor SIEM alerts, investigate security incidents, run vulnerability scans, manage firewalls and "
            "write incident response reports. Requires knowledge of network security, intrusion detection and CISSP or Security+.")
    job = parse_job_description(text)
    assert job.role == "Cybersecurity Analyst" and job.role_source == "description" and "CISSP" in job.certifications


@pytest.mark.parametrize("text", ["", "Too short", "<script>alert(1)</script>"])
def test_short_descriptions_are_rejected(text):
    with pytest.raises(JobDescriptionError):
        parse_job_description(text)
