"""Walk through a deployed copy of the app in a real browser.

Usage:
    pip install playwright pymupdf && playwright install chromium
    python scripts/check_live.py https://example.onrender.com --screenshots live
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pymupdf
from playwright.sync_api import Page, expect, sync_playwright

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"
SLOW = 180_000  # a sleeping free instance needs about a minute to start


def sample_pdf() -> bytes:
    document = pymupdf.open()
    document.new_page().insert_text((50, 50), (SAMPLE / "sample_resume.txt").read_text(encoding="utf-8").split("\n"), fontsize=8)
    return document.tobytes()


def go(page: Page, name: str, heading: str) -> None:
    page.get_by_role("link", name=name, exact=True).first.click()
    expect(page.get_by_role("heading", name=heading)).to_be_visible(timeout=60_000)


def charts(page: Page, minimum: int) -> None:
    expect(page.locator(".js-plotly-plot .main-svg").first).to_be_visible(timeout=60_000)
    expect(page.locator(".js-plotly-plot").nth(minimum - 1)).to_be_visible(timeout=60_000)


def home(page: Page) -> None:
    expect(page.get_by_role("heading", name="Where do your skills sit in the tech job market?")).to_be_visible(timeout=SLOW)
    charts(page, 5)


def resume(page: Page) -> None:
    go(page, "My profile", "Your skills and resume")
    page.locator("input[type=file]").first.set_input_files({"name": "resume.pdf", "mimeType": "application/pdf", "buffer": sample_pdf()})
    expect(page.get_by_role("heading", name="What was read from resume.pdf")).to_be_visible(timeout=60_000)
    expect(page.get_by_text("11 technical and 3 professional skills")).to_be_visible()


def dashboard(page: Page) -> None:
    go(page, "Overview", "Where do your skills sit in the tech job market?")
    expect(page.get_by_role("heading", name="You and the Data Analyst role")).to_be_visible(timeout=60_000)
    charts(page, 5)


def gap(page: Page) -> None:
    go(page, "Skill gap", "What is missing for the role you want?")
    expect(page.get_by_text("core skills for Data Analyst, based on")).to_be_visible(timeout=60_000)
    expect(page.get_by_role("heading", name="Suggested learning priorities")).to_be_visible()


def job_description(page: Page) -> None:
    go(page, "Job description", "Read a job description before you apply")
    page.get_by_role("button", name="Use a sample description").click()
    expect(page.get_by_role("heading", name="Junior Data Analyst")).to_be_visible(timeout=60_000)
    expect(page.get_by_text("of the technical skills in this description are covered")).to_be_visible()


def roadmap(page: Page) -> None:
    go(page, "Roadmap", "What to learn, and in what order")
    expect(page.get_by_text("0 of 10 steps done")).to_be_visible(timeout=60_000)
    page.locator("[data-testid=stCheckbox] label").first.click()
    expect(page.get_by_text("1 of 10 steps done")).to_be_visible(timeout=60_000)


def demand(page: Page) -> None:
    go(page, "Skill demand", "Which skills do employers ask for?")
    charts(page, 5)


def compare(page: Page) -> None:
    go(page, "Compare roles", "How do these roles differ?")
    charts(page, 1)


def salaries(page: Page) -> None:
    go(page, "Salaries", "What did postings say about pay?")
    charts(page, 5)


def listings(page: Page) -> None:
    go(page, "Data and methods", "Data and methods")
    page.locator("input[type=file]").first.set_input_files(str(SAMPLE / "synthetic_job_listings.csv"))
    expect(page.get_by_text("12 listings are ready.")).to_be_visible(timeout=60_000)
    page.get_by_role("button", name="Remove my listings").click()
    expect(page.get_by_text("12 listings are ready.")).to_be_hidden(timeout=60_000)


CHECKS = [("Homepage and skill map", home), ("Resume upload and skill extraction (PDF)", resume), ("Dashboard", dashboard), ("Skill-gap analysis", gap),
          ("Job description analysis", job_description), ("Career roadmap", roadmap), ("Skill demand charts", demand), ("Role comparison", compare),
          ("Salary charts", salaries), ("Job listing upload", listings)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    failures = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1360, "height": 1000})
        page.goto(args.url, timeout=SLOW)
        for number, (name, check) in enumerate(CHECKS, start=1):
            started = time.monotonic()
            try:
                check(page)
                assert page.locator("[data-testid=stException]").count() == 0, "the page shows an exception"
                print(f"::notice title=Live check::PASS {name} ({time.monotonic() - started:.0f} s)")
            except (AssertionError, Exception) as error:  # noqa: B014 - report every check instead of stopping at the first
                failures += 1
                print(f"::error title=Live check::FAIL {name}: {str(error).splitlines()[0]}")
            if args.screenshots:
                args.screenshots.mkdir(exist_ok=True)
                page.screenshot(path=args.screenshots / f"{number:02d}.png")
        browser.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
