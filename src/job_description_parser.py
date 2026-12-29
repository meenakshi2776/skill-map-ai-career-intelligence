"""Rule-based parser for a single job description."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .data_cleaning import assign_role, clean_text, parse_certifications, parse_experience
from .role_classifier import predict_roles
from .skill_extractor import PREFERRED, REQUIRED, SkillExtractor, SkillMatch, get_extractor, split_clauses
from .utils import NOT_STATED, is_professional, skill_category

MINIMUM_CHARACTERS = 60
TOOL_CATEGORIES = {"Cloud & DevOps", "Databases", "Business & process", "Data & analytics", "Web & APIs"}


class JobDescriptionError(ValueError):
    """Raised with a message that can be shown to the user."""


@dataclass
class JobDescription:
    title: str
    role: str
    role_source: str
    role_candidates: list[tuple[str, float]]
    matches: list[SkillMatch]
    experience: str
    education: list[str]
    certifications: list[str]
    responsibilities: list[str]

    def skills(self, status: str | None = None, professional: bool | None = None) -> list[str]:
        return [m.skill for m in self.matches
                if (status is None or m.status == status)
                and (professional is None or is_professional(m.skill) == professional)]

    @property
    def required(self) -> list[str]:
        return self.skills(REQUIRED)

    @property
    def preferred(self) -> list[str]:
        return self.skills(PREFERRED)

    @property
    def tools(self) -> list[str]:
        return [s for s in self.skills(professional=False) if skill_category(s) in TOOL_CATEGORIES]


_TITLE_LABEL = re.compile(r"(?im)^\s*(?:job title|title|position|role|designation|job role)\s*[:\-\u2013]\s*(.{3,80}?)\s*$")
_TITLE_WORD = re.compile(r"\b(?:engineer|developer|analyst|scientist|architect|administrator|manager|designer|specialist|consultant"
                         r"|intern|lead|tester|programmer|associate|trainee)s?\b", re.I)
_HIRING = re.compile(r"(?i)(?:hiring|looking for|seeking|need|opening for|recruiting)\s+(?:an?|the)?\s*((?:[\w/+#.&-]+\s+){0,5}?"
                     r"(?:engineer|developer|analyst|scientist|architect|administrator|manager|designer|specialist|consultant|intern))\b")
_EDUCATION = re.compile(r"(?i)\b(?:bachelor|master'?s?\b|b\.?\s?tech|m\.?\s?tech|bca|mca|mba|b\.?sc|m\.?sc|ph\.?\s?d|degree|diploma|graduate[sd]?\b"
                        r"|graduation|undergraduate|post.?graduate)")
_DUTY_HEADER = re.compile(r"(?i)^(?:key |main |job |your |primary )?(?:responsibilit\w+|duties|role and responsibilities|roles? (?:&|and) responsibilit\w+"
                          r"|what you(?:'ll| will) (?:do|be doing)|day.to.day|the role|job summary)\b[^:]{0,30}:?\s*(.*)$")
_OTHER_HEADER = re.compile(r"(?i)^(?:(?:key |minimum |basic |preferred |desired |technical |required |other )*(?:requirements?|qualifications?|skills?"
                           r"|experience|education|competencies)|must have|nice to have|good to have|about\b.{0,30}|benefits|perks|what we (?:offer|look for)"
                           r"|what you(?:'ll| will)? (?:need|bring)|who you are|compensation|location|salary|employment type)\s*:?\s*$")
_DUTY_VERBS = re.compile(r"(?i)^(?:analy[sz]e|architect|assist|automate|build|collaborate|communicate|conduct|configure|coordinate|create|define|deliver|deploy"
                         r"|design|develop|document|drive|ensure|evaluate|gather|identify|implement|install|integrate|investigate|lead|maintain|manage"
                         r"|mentor|monitor|optimi[sz]e|own|participate|perform|plan|prepare|present|produce|provide|recommend|report|research|resolve"
                         r"|review|support|test|track|train|translate|troubleshoot|update|validate|work|write)\b")


def find_title(text: str) -> str:
    """Look for a labelled title, then a title-like first line, then "hiring a ..." wording."""
    labelled = _TITLE_LABEL.search(text)
    if labelled:
        return labelled.group(1).strip(" .*")
    for line in [ln.strip(" *#-\u2022") for ln in text.split("\n") if ln.strip()][:3]:
        if len(line) <= 80 and len(line.split()) <= 9 and _TITLE_WORD.search(line) and not line.endswith("."):
            return line.rstrip(":")
    hiring = _HIRING.search(text)
    return re.sub(r"^(?:an?|the)\s+", "", hiring.group(1).strip(), flags=re.I) if hiring else ""


def find_responsibilities(text: str, limit: int = 10) -> list[str]:
    """Lines under a duties heading, or lines that open with an action verb when there is no heading."""
    under_header, by_verb, active = [], [], False
    for raw in text.split("\n"):
        line = re.sub(r"^[\s\u2022\u25cf*\-\u2013\u00b7o\d.)]+(?=\S)", "", raw).strip()
        if not line:
            continue
        header = _DUTY_HEADER.match(line)
        if header and len(line) < 60 or header and header.group(1):
            active = True
            line = header.group(1).strip()
            if not line:
                continue
        elif _OTHER_HEADER.match(line):
            active = False
            continue
        for clause in ([line] if len(line) < 220 else [c for c, _ in split_clauses(line)]):
            if len(clause.split()) < 3:
                continue
            if active:
                under_header.append(clause)
            if _DUTY_VERBS.match(clause):
                by_verb.append(clause)
    chosen = under_header or by_verb
    return [c if len(c) <= 260 else c[:257].rsplit(" ", 1)[0] + "..." for c in dict.fromkeys(chosen)][:limit]


def format_experience(low: float, high: float) -> str:
    if low != low:
        return NOT_STATED
    if high == high and high > low:
        return f"{low:.0f} to {high:.0f} years"
    return "Open to freshers" if low == 0 else f"{low:.0f} or more years"


def parse_job_description(text: str, extractor: SkillExtractor | None = None) -> JobDescription:
    text = clean_text(text)
    if len(text) < MINIMUM_CHARACTERS:
        raise JobDescriptionError(f"Paste a fuller job description. At least {MINIMUM_CHARACTERS} characters are needed.")
    matches = (extractor or get_extractor()).extract(text)
    title = find_title(text)
    role, source = assign_role(title), "title"
    candidates = predict_roles(text)
    if role in {"Other", "Software Engineer (general)"} and candidates:
        role, source = candidates[0][0], "description"
    if role == "Other":
        source = "none"
    education = [c for c, _ in split_clauses(text) if _EDUCATION.search(c) and len(c) < 260][:3]
    return JobDescription(
        title=title or "Not found in the text", role=role, role_source=source, role_candidates=candidates, matches=matches,
        experience=format_experience(*parse_experience(text)), education=education,
        certifications=parse_certifications(text), responsibilities=find_responsibilities(text),
    )
