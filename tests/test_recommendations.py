"""Career recommendations, roadmaps, role comparison and salaries."""

import numpy as np
import pandas as pd
import pytest

from src.career_recommender import CareerRecommender, similar_postings
from src.data_cleaning import parse_inr_salary, parse_usd_salary
from src.roadmap_generator import LEVELS, build_roadmap, roadmap_table
from src.role_classifier import predict_roles
from src.role_comparison import GROUPS, compare_facts, compare_skills, load_responsibilities, shared_and_distinct
from src.salary_analysis import available_currencies, format_money, salary_by, salary_by_pair, salary_by_skill, salary_records
from src.skill_gap import analyse_gap, build_role_profile
from src.utils import CORE_ROLES, PLANNING_ROLES, load_catalogue


@pytest.fixture(scope="module")
def recommender(jobs):
    return CareerRecommender(jobs)


@pytest.mark.parametrize(("skills", "role"), [
    (["HTML", "CSS", "JavaScript", "jQuery", "Bootstrap"], "Frontend Developer"),
    (["Information security", "SIEM", "Firewalls", "Incident response"], "Cybersecurity Analyst"),
    (["Selenium", "Software testing", "Test automation", "JIRA"], "QA Engineer"),
    (["Machine learning", "NLP", "Deep learning", "Computer vision", "Python"], "AI/ML Engineer"),
])
def test_typical_skill_sets_reach_the_right_role(recommender, skills, role):
    result = recommender.recommend(skills)
    assert result.iloc[0]["role"] == role and result["similarity"].is_monotonic_decreasing
    assert result["similarity"].between(0, 1.0001).all() and result.iloc[0]["because"]


def test_recommender_handles_missing_information(recommender, jobs):
    assert recommender.recommend([]).empty and recommender.recommend(["Communication"]).empty
    assert CareerRecommender(jobs.head(0)).recommend(["Python"]).empty


def test_similar_postings(jobs):
    found = similar_postings(jobs[jobs["role"] == "Data Analyst"], ["SQL", "Tableau", "Excel"], top=5)
    assert len(found) == 5 and found["overlap"].is_monotonic_decreasing
    assert similar_postings(jobs, []).empty


def plan(jobs, onet, role, skills, level):
    profile = build_role_profile(jobs, role, onet)
    return build_roadmap(profile, analyse_gap(profile, skills, onet), skills, level)


@pytest.mark.parametrize("role", PLANNING_ROLES)
@pytest.mark.parametrize("level", LEVELS)
def test_roadmaps_respect_prerequisites_and_are_complete(jobs, onet, role, level):
    known = ["SQL"]
    steps = plan(jobs, onet, role, known, level)
    order = {s.skill: s.order for s in steps}
    assert steps and [s.order for s in steps] == list(range(1, len(steps) + 1)) and "SQL" not in order
    for step in steps:
        assert step.reason and step.why and step.project and "{" not in step.project
        for needed in load_catalogue()[step.skill].prerequisites:
            assert order.get(needed, 0) < step.order
            if level != "Advanced":
                assert needed in order or needed not in step.missing_prerequisites


def test_levels_change_the_plan_and_current_skills_are_included(jobs, onet):
    plans = {level: [s.skill for s in plan(jobs, onet, "AI/ML Engineer", ["Python", "SQL"], level)] for level in LEVELS}
    assert plans["Beginner"] != plans["Advanced"]
    assert "Scikit-learn" in plans["Beginner"]


def test_finished_role_gives_no_steps_from_the_gap(jobs, onet):
    profile = build_role_profile(jobs, "Data Analyst", onet)
    everything = list(load_catalogue())
    assert build_roadmap(profile, analyse_gap(profile, everything, onet), everything) == []


def test_roadmap_rejects_unknown_level(jobs, onet):
    with pytest.raises(ValueError, match="level"):
        plan(jobs, onet, "Data Analyst", [], "Expert")


def test_roadmap_table_marks_progress(jobs, onet):
    steps = plan(jobs, onet, "Data Analyst", [], "Beginner")
    table = roadmap_table(steps, [steps[0].skill])
    assert table["Done"].tolist() == [True] + [False] * (len(steps) - 1)


def test_role_comparison(jobs):
    roles = ["AI/ML Engineer", "Data Scientist"]
    for group in GROUPS:
        matrix = compare_skills(jobs, roles, group)
        assert list(matrix.columns) == roles or matrix.empty
    direct = jobs[jobs["role"] == "Data Scientist"]
    share = np.mean(["R" in {*a, *b} for a, b in zip(direct["required_skills"], direct["preferred_skills"])])
    assert compare_skills(jobs, roles, "Programming languages").loc["R", "Data Scientist"] == pytest.approx(share)
    assert "Machine learning" in shared_and_distinct(jobs, *roles)["shared"]
    assert compare_facts(jobs, roles)["Postings"].tolist() == [(jobs["role"] == r).sum() for r in roles]
    assert compare_facts(jobs.head(0), roles)["Postings"].tolist() == [0, 0]
    assert set(PLANNING_ROLES) == set(load_responsibilities())


@pytest.mark.parametrize(("text", "expected"), [
    ("2,00,000 - 4,00,000 P.A", (200_000, 400_000)), ("12,00,000 - 20,00,000 P.A.", (1_200_000, 2_000_000)), ("Not Disclosed by Recruiter", None),
])
def test_rupee_salaries(text, expected):
    low, high = parse_inr_salary(text)
    assert (low, high) == expected if expected else np.isnan(low)


@pytest.mark.parametrize(("text", "expected"), [
    ("Salary $80,000 - $100,000 plus bonus", (80_000, 100_000)), ("$90k-$110k", (90_000, 110_000)), ("$45 - $60 per hour", None),
    ("a $50 - $100 million company", None), ("$10,000 to $900,000", None),
])
def test_dollar_salaries(text, expected):
    low, high = parse_usd_salary(text)
    assert (low, high) == expected if expected else np.isnan(low)


def test_salary_statistics():
    records = salary_records(pd.DataFrame({
        "role": ["A"] * 10 + ["B"] * 3, "currency": ["INR"] * 13, "salary_min": range(100, 113), "salary_max": range(200, 213),
        "required_skills": [["SQL", "Python"]] * 13, "preferred_skills": [[]] * 13}))
    table = salary_by(records, "role")
    assert table["role"].tolist() == ["A"] and table.iloc[0]["median"] == 154.5 and table.iloc[0]["postings"] == 10
    assert set(salary_by_skill(records, minimum=5)["skill"]) == {"SQL", "Python"}
    assert salary_by_pair(records, minimum=5)["pair"].tolist() == ["Python + SQL"]


def test_salaries_are_hidden_without_enough_data(jobs):
    assert set(available_currencies(jobs)) == {"INR", "USD"}
    assert available_currencies(jobs.head(0)) == []
    assert salary_by(salary_records(jobs.head(0)), "role").empty


def test_money_format():
    assert format_money(650_000, "INR") == "\u20b96.5 lakh" and format_money(105_000, "USD") == "$105k"


def test_classifier_returns_ranked_probabilities(jobs):
    roles = predict_roles("Design wireframes and prototypes, run usability testing, conduct user research and create visual design for mobile and web "
                          "products using Photoshop, Illustrator and Sketch with a strong UX portfolio.")
    assert roles[0][0] == "UI/UX Designer" and roles[0][1] >= roles[1][1]
    assert predict_roles("too short") == [] and set(CORE_ROLES) <= set(jobs["role"])
