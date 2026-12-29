"""Role profiles, match scores and demand figures."""

import pytest

from src.job_analyser import experience_distribution, filter_jobs, summary
from src.skill_demand import emerging_skills, load_skill_map, monthly_trend, skill_combinations, skill_demand
from src.skill_gap import analyse_gap, build_role_profile, language_credit, match_description
from src.utils import PLANNING_ROLES
from tests.conftest import toy_jobs


@pytest.fixture
def toy(onet):
    rows = [("Data Analyst", ["SQL", "Excel"], []) for _ in range(20)] + [("Data Analyst", ["SQL"], ["Tableau"]) for _ in range(20)]
    jobs = toy_jobs(rows)
    return jobs, build_role_profile(jobs, "Data Analyst", onet)


def test_demand_counts_each_posting_once(toy):
    demand = skill_demand(toy[0]).set_index("skill")
    assert demand.loc["SQL", "share"] == 1.0
    assert demand.loc["Tableau", "preferred"] == 20 and demand.loc["Tableau", "required"] == 0


def test_score_matches_hand_calculation(toy, onet):
    # Core weights: SQL 1.0, Excel 0.5, Tableau 0.5. SQL alone covers 1.0 of 2.0.
    assert analyse_gap(toy[1], ["SQL"], onet).score == 50.0


def test_score_limits(jobs, onet):
    for role in PLANNING_ROLES:
        profile = build_role_profile(jobs, role, onet)
        assert analyse_gap(profile, [], onet).score == 0.0
        assert analyse_gap(profile, profile.skills["skill"], onet).score == 100.0


def test_adding_a_missing_skill_never_lowers_the_score(jobs, onet):
    profile = build_role_profile(jobs, "Backend Developer", onet)
    skills, last = [], 0.0
    for skill in profile.skills["skill"]:
        skills.append(skill)
        score = analyse_gap(profile, skills, onet).score
        assert score >= last
        last = score


def test_matched_and_missing_do_not_overlap(jobs, onet):
    gap = analyse_gap(build_role_profile(jobs, "Data Scientist", onet), ["Python", "SQL", "Communication"], onet)
    assert not set(gap.matched["skill"]) & set(gap.missing["skill"])
    assert "Communication" in gap.professional_have and "Python" in set(gap.matched["skill"])


def test_professional_skills_do_not_change_the_score(jobs, onet):
    profile = build_role_profile(jobs, "Data Analyst", onet)
    assert analyse_gap(profile, ["SQL"], onet).score == analyse_gap(profile, ["SQL", "Communication", "Teamwork"], onet).score


def test_languages_count_as_alternatives(jobs, onet):
    profile = build_role_profile(jobs, "Backend Developer", onet)
    assert profile.main_language["skill"] == "Java"
    assert language_credit(profile, {"Java"}) == 1.0
    assert 0 < language_credit(profile, {"C#"}) < 1
    assert language_credit(profile, set()) == 0.0


def test_filters_relax_when_the_sample_is_small(jobs, onet):
    profile = build_role_profile(jobs, "AI/ML Engineer", onet, country="India", experience="Senior (8+ yrs)", location="Pune")
    assert profile.relaxed and profile.postings >= 30


def test_empty_data_does_not_crash(jobs, onet):
    empty = jobs.head(0)
    profile = build_role_profile(empty, "Data Analyst", onet)
    assert profile.postings == 0 and analyse_gap(profile, ["SQL"], onet).score == 0.0
    assert skill_demand(empty).empty and skill_combinations(empty).empty and summary(empty)["postings"] == 0
    assert experience_distribution(empty)["postings"].sum() == 0


def test_job_description_score():
    result = match_description(["Python", "SQL", "Communication"], ["Docker", "AWS"], ["Python", "Docker"])
    assert result["score"] == 50.0 and result["required_missing"] == ["SQL"] and result["professional_missing"] == ["Communication"]
    assert match_description(["Python"], [], ["Django"])["score"] == 100.0
    assert match_description(["Communication"], [], ["Python"])["score"] is None


def test_filters_and_combinations(jobs):
    subset = filter_jobs(jobs, role="Data Analyst", country="India")
    assert set(subset["role"]) == {"Data Analyst"} and set(subset["country"]) == {"India"}
    pairs = skill_combinations(subset, minimum=5)
    assert len(pairs) and (pairs["postings"] >= 5).all() and "Django + Python" not in set(pairs["pair"])


def test_trends_and_emerging_skills(jobs, onet):
    trend = monthly_trend(jobs, ["Java"])
    assert trend["share"].between(0, 1).all() and (trend["postings"] >= 80).all()
    assert (emerging_skills(jobs, onet, "AI/ML Engineer")["share"] < 0.05).all()


def test_skill_map_is_complete():
    table = load_skill_map()
    assert table["skill"].is_unique and table["region_name"].notna().all() and table["region"].nunique() == 9
