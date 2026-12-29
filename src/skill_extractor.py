"""Rule-based skill extraction with spaCy phrase matching.

This component is NOT a trained model. It tokenises text, matches token sequences against
the aliases in ``data/reference/skills.json`` and applies context rules to names that are also
ordinary words or single letters ("R", "C", "Go", "Excel").

Two interchangeable engines do the phrase matching: spaCy's ``PhraseMatcher`` on a blank English
vocabulary (no model download needed) and a small dictionary lookup that is used when spaCy is
not installed. ``tests/test_skill_extraction.py`` checks that both return the same result.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .utils import Skill, load_catalogue

REQUIRED, PREFERRED = "required", "preferred"
BREAK = "\n"

_TOKEN = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9+#.]*|[,;:()|]")
_GLUED = re.compile(r"(?<=[A-Za-z0-9)])\.(?=(?!Js\b|Net\b)[A-Z][a-z])")
# Job boards often lose line breaks, which glues words together: "C#Have", "SQLMust", "developmentStrong".
_LOST_BREAK = re.compile(
    r"(?<=[#)])(?=[A-Z][a-z])|(?<=[A-Z]{3})(?<!RES)(?=[A-Z][a-z]{2,})|(?<=[A-Za-z])\.(?=\d+\+)"
    r"|(?<=[a-z]{3})(?=(?:Experience|Must|Strong|Ability|Able|Knowledge|Solid|Good|Proficien|Familiar|Understand"
    r"|Working|Excellent|Required|Preferred|Prefer|Responsibilit|Qualification|Demonstrated|Skilled|Basic)[a-z]*\b)"
)
_BULLET = re.compile(r"\s[*\u2022\u00b7\u25cf\u25aa\u00a7]\s*|[\u2022\u25cf\u25aa\u00a7]|\s-\s|\s{3,}|\so\s(?=[A-Z])")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9\"(])")

_PREFERRED_HEADER = (
    r"(?:preferred|desired|desirable|nice[- ]to[- ]have|good[- ]to[- ]have|bonus|optional|plus|preferences)"
    r"(?:[ \t]+(?!candidate|profile)[\w/&]+){0,3}[ \t]*:"
)
_OTHER_HEADER = (
    r"(?:requirements?|required|must[- ]haves?|mandatory|responsibilit\w+|duties|qualifications?"
    r"|education|experience|skills|about(?: us)?|benefits|key ?skills|what you|desired candidate profile)"
    r"(?:[ \t]+[\w/&]+){0,3}[ \t]*:"
)
_HEADER = re.compile(rf"(?i)\b(?:(?P<pref>{_PREFERRED_HEADER})|(?P<other>{_OTHER_HEADER}))")
_PREFERRED_CUE = re.compile(
    r"(?i)\b(?:preferred|preferably|prefer|nice to have|good to have|(?:is|are|be|as|would be|a|an|big|huge"
    r"|strong|definite) (?:a |an )?(?:\w+ )?(?:plus|bonus|advantage)|a plus|added advantage|plus point"
    r"|desirable|desired(?! candidate)|ideally|optional|not required|not mandatory)\b"
)


@dataclass(frozen=True)
class SkillMatch:
    """A skill found in a text, with the clause it came from as evidence."""

    skill: str
    status: str
    evidence: str


@dataclass(frozen=True)
class _Token:
    text: str
    clause: int


def split_clauses(text: str) -> list[tuple[str, bool]]:
    """Split text into clauses and mark those that describe preferred rather than required skills."""
    text = _GLUED.sub(". ", str(text)).replace("\r", "\n").replace("\u2019", "'")
    text = _LOST_BREAK.sub(BREAK, text)
    text = _HEADER.sub(lambda m: BREAK + m.group(0), text)
    text = _BULLET.sub(BREAK, text)
    clauses, preferred_section = [], False
    for line in text.split(BREAK):
        line = line.strip()
        if not line:
            continue
        header = _HEADER.match(line)
        if header:
            preferred_section = bool(header.group("pref"))
        for sentence in _SENTENCE.split(line):
            preferred = preferred_section or bool(_PREFERRED_CUE.search(sentence))
            clauses.append((sentence.strip(), preferred))
    return clauses


def tokenise(text: str) -> list[str]:
    """Split a clause into tokens. Slashes and hyphens separate words; C++, C# and .NET survive."""
    tokens = []
    for raw in _TOKEN.findall(text.replace("-", " ").replace("/", " ")):
        token = raw.rstrip(".") or raw
        if token.startswith(".") and token.lower() != ".net":
            token = token.lstrip(".")
        if token:
            tokens.append(token)
    return tokens


# --- Context rules for ambiguous names -----------------------------------------------------
_LANGUAGE_CONTEXT = {
    "python", "java", "c", "c++", "c#", "r", "sas", "sql", "matlab", "scala", "spss", "ruby", "go", "rust",
    "javascript", "programming", "language", "languages", "coding", "statistical", "embedded", "perl", "php",
    "stata", "julia", "tableau", "pandas", "node.js", "typescript", "kotlin", "swift", "unix", "linux",
}


def _near(tokens: list[_Token], start: int, end: int, words: set[str], window: int = 4) -> bool:
    clause = tokens[start].clause
    nearby = tokens[max(0, start - window):start] + tokens[end:end + window]
    return any(t.clause == clause and t.text.lower() in words for t in nearby)


def _next(tokens: list[_Token], end: int) -> str:
    return tokens[end].text.lower() if end < len(tokens) else ""


def _language_rule(tokens, start, end):
    return _near(tokens, start, end, _LANGUAGE_CONTEXT)


def _single_letter_rule(tokens, start, end):
    previous = tokens[start - 1].text.lower() if start else ""
    if _next(tokens, end) in {"level", "suite", "d", "&", "corp"} or previous in {"series", "vitamin", "grade"}:
        return False
    return _language_rule(tokens, start, end)


_CONTEXT_RULES = {
    "R": _single_letter_rule,
    "C": _single_letter_rule,
    "Go": _language_rule,
    "Rust": _language_rule,
    "Excel": lambda t, s, e: _next(t, e) not in {"in", "at", "as", "within"} or _near(t, s, e, {"word", "ms", "sql"}),
    "React": lambda t, s, e: _next(t, e) != "to",
    "Spring": lambda t, s, e: not (_next(t, e)[:2] == "20" or _next(t, e) in {"tx", "semester", "break"}),
    "Chef": lambda t, s, e: _near(t, s, e, {"puppet", "ansible", "jenkins", "docker", "devops", "automation", "aws",
                                            "salt", "configuration", "vagrant", "saltstack"}, 8),
}


# Canonical names that are everyday words in job postings. Only their listed aliases are matched.
_NAME_NOT_AN_ALIAS = {"Communication", "Documentation", "Presentation", "Illustrator"}


class SkillExtractor:
    """Find catalogue skills in free text."""

    def __init__(self, catalogue: dict[str, Skill] | None = None, engine: str | None = None):
        self.catalogue = catalogue or load_catalogue()
        self._loose: dict[tuple[str, ...], str] = {}
        self._exact: dict[tuple[str, ...], str] = {}
        for skill in self.catalogue.values():
            for alias in (*skill.aliases, skill.name):
                key = tuple(t.lower() for t in tokenise(alias))
                if key and not self._is_ambiguous(skill, alias):
                    self._loose.setdefault(key, skill.name)
            for alias in skill.exact_aliases:
                self._exact.setdefault(tuple(tokenise(alias)), skill.name)
        self._longest = max(map(len, (*self._loose, *self._exact)))
        self.engine = engine or os.getenv("SKILLMAP_NLP_ENGINE", "auto")
        self._matchers = None
        if self.engine in {"auto", "spacy"}:
            try:
                self._matchers = self._build_spacy()
                self.engine = "spacy"
            except ImportError:
                if self.engine == "spacy":
                    raise
                self.engine = "lookup"

    @staticmethod
    def _is_ambiguous(skill: Skill, alias: str) -> bool:
        """True for a canonical name that must not be matched as a plain lower-case word."""
        return alias == skill.name and (alias in skill.exact_aliases or alias in _NAME_NOT_AN_ALIAS)

    def _build_spacy(self):
        import spacy
        from spacy.matcher import PhraseMatcher
        from spacy.tokens import Doc

        vocab = spacy.blank("en").vocab
        matchers = []
        for table in (self._loose, self._exact):
            matcher = PhraseMatcher(vocab, attr="ORTH")
            grouped = defaultdict(list)
            for words, name in table.items():
                grouped[name].append(Doc(vocab, words=list(words)))
            for name, docs in grouped.items():
                matcher.add(name, docs)
            matchers.append(matcher)
        return vocab, Doc, matchers

    def _candidates(self, tokens: list[_Token]):
        exact = [t.text for t in tokens]
        loose = [t.lower() for t in exact]
        if self._matchers:
            vocab, doc_type, matchers = self._matchers
            for words, matcher in zip((loose, exact), matchers):
                if words:
                    for key, start, end in matcher(doc_type(vocab, words=words)):
                        yield start, end, vocab.strings[key]
            return
        for start in range(len(tokens)):
            for size in range(1, min(self._longest, len(tokens) - start) + 1):
                for words, table in ((loose, self._loose), (exact, self._exact)):
                    name = table.get(tuple(words[start:start + size]))
                    if name:
                        yield start, start + size, name

    def extract(self, text: str | None) -> list[SkillMatch]:
        """Return one match per skill. A skill seen as both required and preferred is required."""
        if not text or not str(text).strip():
            return []
        clauses = split_clauses(text)
        tokens: list[_Token] = []
        for index, (clause, _) in enumerate(clauses):
            tokens.extend(_Token(word, index) for word in tokenise(clause))
        found: dict[str, SkillMatch] = {}
        taken: set[int] = set()
        candidates = sorted(set(self._candidates(tokens)), key=lambda c: (-(c[1] - c[0]), c[0], c[2]))
        for start, end, name in candidates:
            if tokens[start].clause != tokens[end - 1].clause or taken.intersection(range(start, end)):
                continue
            rule = _CONTEXT_RULES.get(name)
            if rule and end - start == 1 and not rule(tokens, start, end):
                continue
            taken.update(range(start, end))
            clause, preferred = clauses[tokens[start].clause]
            status = PREFERRED if preferred else REQUIRED
            if name not in found or (found[name].status == PREFERRED and status == REQUIRED):
                found[name] = SkillMatch(name, status, clause[:220])
        order = list(self.catalogue)
        return sorted(found.values(), key=lambda m: order.index(m.skill))

    def skill_names(self, text: str | None) -> list[str]:
        return [m.skill for m in self.extract(text)]


@lru_cache(maxsize=1)
def get_extractor() -> SkillExtractor:
    """Shared extractor, built once per process."""
    return SkillExtractor()
