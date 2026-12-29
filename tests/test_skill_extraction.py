"""Skill extraction rules and the annotated evaluation sets."""

import json

import pytest

from src.evaluation import evaluate_extraction, precision_recall_f1, ranking_metrics
from src.skill_extractor import SkillExtractor
from src.utils import DATA, MODELS, SAMPLE, expand_skills, load_catalogue


@pytest.mark.parametrize(("text", "expected"), [
    ("Experience with C/C++, C# and .NET", {"C", "C++", "C#", ".NET"}),
    ("Node.js, React.JS and ASP.NET", {"Node.js", "React", "ASP.NET"}),
    ("scikit-learn, sklearn, Sci-kit", {"Scikit-learn"}),
    ("PL/SQL and T-SQL", {"PL/SQL", "T-SQL"}),
    ("MS SQL Server 2012", {"SQL Server"}),
    ("Build REST APIs with Spring Boot", {"REST APIs", "Spring Boot"}),
    ("Python, R or SAS", {"Python", "R", "SAS"}),
])
def test_spelling_variants(extractor, text, expected):
    assert set(extractor.skill_names(text)) == expected


@pytest.mark.parametrize("text", [
    "R&D background preferred", "Grade C pipes", "We go the extra mile", "You will excel in a fast team",
    "Take the rest of the day off", "Our chef cooks lunch", "Start in Spring 2024", "React to customer requests quickly", "", None,
])
def test_ordinary_words_are_not_skills(extractor, text):
    assert not set(extractor.skill_names(text)) & {"R", "C", "Go", "Excel", "REST APIs", "Chef", "Spring", "React"}


def test_required_and_preferred(extractor):
    text = "Must have Python and SQL. AWS is a plus.\nNice to have:\n- Docker\n- Kubernetes\nRequirements:\n- Git"
    found = {m.skill: m.status for m in extractor.extract(text)}
    assert found == {"Python": "required", "SQL": "required", "AWS": "preferred", "Docker": "preferred", "Kubernetes": "preferred", "Git": "required"}


def test_required_wins_when_a_skill_appears_twice(extractor):
    assert {m.status for m in extractor.extract("Python is a plus. Python is mandatory.")} == {"required"}


def test_heading_on_the_next_line_does_not_swallow_a_skill(extractor):
    assert "Communication" in extractor.skill_names("- Good communication skills\n\nNice to have:\n- AWS")


def test_glued_words_are_separated(extractor):
    assert {"C#", "SQL Server"} <= set(extractor.skill_names("3+ years with C#Have worked with MS SQLMust understand joins"))


def test_evidence_is_quoted_from_the_text(extractor):
    match = extractor.extract("Intro line. We use Docker daily.")[0]
    assert match.skill == "Docker" and match.evidence in "Intro line. We use Docker daily."


def test_both_engines_agree():
    spacy_engine, lookup_engine = SkillExtractor(engine="spacy"), SkillExtractor(engine="lookup")
    texts = [r["text"] for name in ("development", "heldout") for r in json.loads((DATA / "evaluation" / f"skills_{name}.json").read_text())]
    texts.append((SAMPLE / "sample_resume.txt").read_text())
    for text in texts:
        assert spacy_engine.extract(text) == lookup_engine.extract(text)


def test_catalogue_is_consistent():
    catalogue = load_catalogue()
    for skill in catalogue.values():
        assert set(skill.prerequisites) | set(skill.implies) <= set(catalogue)
        assert skill.name not in skill.prerequisites
        assert not skill.url or skill.url.startswith("https://")


def test_specific_skills_imply_general_ones():
    known = expand_skills(["Spring Boot", "Unknown skill"])
    assert known["Java"] == "Spring Boot" and "Unknown skill" not in known


def test_published_extraction_scores_match_the_code(extractor):
    """The figures in the app and README must be reproducible."""
    published = json.loads((MODELS / "metrics.json").read_text())["skill_extraction"]["heldout"]
    measured = evaluate_extraction(DATA / "evaluation" / "skills_heldout.json", extractor)
    assert (measured["precision"], measured["recall"], measured["f1"]) == (published["precision"], published["recall"], published["f1"])


def test_metric_functions():
    assert precision_recall_f1(8, 2, 2) == {"precision": 0.8, "recall": 0.8, "f1": 0.8}
    assert precision_recall_f1(0, 0, 0)["f1"] == 0.0
    result = ranking_metrics([1, 2, None, 4])
    assert result["hit_at_1"] == 0.25 and result["hit_at_3"] == 0.5 and result["mrr"] == pytest.approx(0.4375)
