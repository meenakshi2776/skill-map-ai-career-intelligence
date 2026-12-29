"""Read resumes (PDF, DOCX, TXT) and pull out skills and sections.

Everything returned is text found in the file. Nothing is inferred about the candidate, and nothing is written
to disk: files are processed in memory.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

from .data_cleaning import CERTIFICATIONS
from .skill_extractor import SkillExtractor, SkillMatch, get_extractor
from .utils import expand_skills, is_professional

MAX_RESUME_MB = 5
MAX_PAGES = 15
MAX_CHARACTERS = 60_000
SUPPORTED = ("pdf", "docx", "txt")


class ResumeError(ValueError):
    """Raised with a message that can be shown to the user."""


@dataclass
class Resume:
    text: str
    matches: list[SkillMatch]
    sections: dict[str, list[str]]
    certifications: list[str]
    warnings: list[str] = field(default_factory=list)

    @property
    def skills(self) -> list[str]:
        return [m.skill for m in self.matches]


# --- Reading files -------------------------------------------------------------------------
def _read_pdf(data: bytes) -> str:
    import pymupdf

    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as error:  # PyMuPDF raises several unrelated types for damaged files
        raise ResumeError("This PDF could not be opened. It may be damaged. Export it again and retry.") from error
    with document:
        if document.needs_pass:
            raise ResumeError("This PDF is password protected. Upload a copy without a password.")
        if document.page_count > MAX_PAGES:
            raise ResumeError(f"This PDF has {document.page_count} pages. Resumes of up to {MAX_PAGES} pages are supported.")
        return "\n".join(page.get_text("text", sort=False) for page in document)


def _read_docx(data: bytes) -> str:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
                raise ResumeError("This DOCX expands to an unusually large size and was not opened.")
        document = docx.Document(io.BytesIO(data))
    except ResumeError:
        raise
    except Exception as error:  # python-docx surfaces zip, XML and package errors
        raise ResumeError("This DOCX could not be opened. Save it again as .docx and retry.") from error
    lines = []
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            lines.append(block.text)
        elif isinstance(block, Table):
            for row in block.rows:
                cells = list(dict.fromkeys(cell.text.strip() for cell in row.cells))
                lines.append(" | ".join(c for c in cells if c))
    return "\n".join(lines)


def _read_txt(data: bytes) -> str:
    if b"\x00" in data[:2000] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ResumeError("This file is not plain text. Upload a PDF, DOCX or TXT file.")
    for encoding in ("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ResumeError("The text encoding was not recognised. Save the file as UTF-8 and retry.")


def read_document(data: bytes, filename: str) -> str:
    """Validate a file by size, extension and content, then return its text."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in SUPPORTED:
        raise ResumeError("Unsupported file type. Upload a PDF, DOCX or TXT file.")
    if not data:
        raise ResumeError("The file is empty.")
    if len(data) > MAX_RESUME_MB * 1024 * 1024:
        raise ResumeError(f"The file is larger than {MAX_RESUME_MB} MB.")
    if extension == "pdf" and b"%PDF" not in data[:1024]:
        raise ResumeError("The file is named .pdf but does not contain a PDF.")
    if extension == "docx" and not data.startswith(b"PK"):
        raise ResumeError("The file is named .docx but does not contain a Word document.")
    text = {"pdf": _read_pdf, "docx": _read_docx, "txt": _read_txt}[extension](data)
    text = re.sub(r"[ \t\u00a0]+", " ", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 30:
        raise ResumeError("Almost no text was found. Scanned or image-only documents are not supported; "
                          "export the original as PDF or DOCX.")
    return text[:MAX_CHARACTERS]


# --- Sections -------------------------------------------------------------------------------
_HEADINGS = {
    "Summary": r"(?:professional |career |executive )?(?:summary|profile|objective)|about(?: me)?|career objective",
    "Skills": r"(?:technical |key |core |professional |soft |relevant )?(?:skills?|competenc(?:y|ies)|expertise|proficienc(?:y|ies))"
              r"(?: summary| set| and tools| & tools)?|skill ?set|tools (?:and|&) technologies|technologies|technical (?:proficiency|summary)",
    "Experience": r"(?:work |professional |employment |relevant |industry )?(?:experience|history)|employment|internships?"
                  r"|work experience|internship experience|experience (?:and|&) internships?|career history",
    "Projects": r"(?:academic |personal |key |major |selected |mini |capstone )?projects?(?: work| experience| undertaken)?",
    "Education": r"education(?:al)?(?: qualifications?| background| details)?|academic (?:background|qualifications?|details|profile)"
                 r"|qualifications?|academics",
    "Certifications": r"certifications?(?: and training| & training| (?:and|&) courses)?|certificates?|licen[sc]es?(?: (?:and|&) certifications?)?"
                      r"|courses?(?: (?:and|&) certifications?)?|training",
    "Other": r"achievements?|awards?(?: (?:and|&) \w+)?|languages?(?: known)?|interests?|hobbies|publications?|references?"
             r"|activities|extra.?curricular(?: activities)?|volunteer(?:ing)?(?: experience)?|personal (?:details|information)|declaration"
             r"|strengths|contact(?: details)?|links",
}
_HEADINGS = {name: re.compile(rf"(?:{pattern})", re.I) for name, pattern in _HEADINGS.items()}
_BULLET = re.compile(r"^[\s\u2022\u25cf\u25aa\u2023\u2219\u00b7*\-\u2013\uf0b7o>]+(?=\S)")


def _heading(line: str) -> tuple[str, str] | None:
    """Return (section, trailing text) when a line is a section heading."""
    cleaned = line.strip().strip("#*_=-\u2013 ").strip()
    if not cleaned or len(cleaned) > 160:
        return None
    label, separator, rest = cleaned.partition(":")
    label = re.sub(r"^\d+[.)]\s*", "", label).strip()
    if len(label.split()) > 5:
        return None
    for name, pattern in _HEADINGS.items():
        if pattern.fullmatch(label):
            looks_like_heading = separator or label.isupper() or label.istitle() or label[0].isupper()
            return (name, rest.strip()) if looks_like_heading else None
    return None


def split_sections(text: str) -> dict[str, list[str]]:
    """Group resume lines under the headings found in the document."""
    sections: dict[str, list[str]] = {}
    current = "Header"
    for raw in text.split("\n"):
        heading = _heading(raw)
        if heading and heading[1] and current == "Skills" and heading[0] in ("Skills", "Other"):
            heading = None  # "Languages: Python, SQL" inside a skills section is content, not a new section
        if heading:
            current, rest = heading
            sections.setdefault(current, [])
            if rest:
                sections[current].append(rest)
            continue
        line = _BULLET.sub("", raw).strip() if len(raw.strip()) > 2 else raw.strip()
        if line:
            sections.setdefault(current, []).append(line)
    return sections


_DEGREE_LINE = re.compile(
    r"\b(?:b\.?\s?tech|m\.?\s?tech|b\.?e\.|m\.?e\.|bachelor|master|b\.?\s?sc|m\.?\s?sc|bca|mca|mba|bba|b\.?com|ph\.?\s?d|diploma"
    r"|associate degree|high school|higher secondary|intermediate|cgpa|gpa|university|college|institute of)\b", re.I)
_CERTIFICATE_LINE = re.compile(r"certif(?:ied|icat)|\bcoursera\b|\budemy\b|\bnptel\b|\bedx\b", re.I)


def parse_resume(data: bytes, filename: str, extractor: SkillExtractor | None = None) -> Resume:
    """Extract text, skills, sections and named certifications from an uploaded resume."""
    text = read_document(data, filename)
    return parse_resume_text(text, extractor)


def parse_resume_text(text: str, extractor: SkillExtractor | None = None) -> Resume:
    extractor = extractor or get_extractor()
    sections = split_sections(text)
    warnings = []
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    if not sections.get("Education"):
        found = [line for line in lines if _DEGREE_LINE.search(line)][:6]
        if found:
            sections["Education"] = found
            warnings.append("No education heading was found, so lines that mention a degree or college are shown.")
    if not sections.get("Certifications"):
        found = [line for line in lines if _CERTIFICATE_LINE.search(line)][:6]
        if found:
            sections["Certifications"] = found
    for name in ("Experience", "Projects", "Skills"):
        if not sections.get(name):
            warnings.append(f"No {name.lower()} section was recognised. Use a plain heading such as \u201c{name}\u201d.")
    named = [name for name, pattern in CERTIFICATIONS.items() if re.search(pattern, text, re.I)]
    return Resume(text, extractor.extract(text), sections, named, warnings)


# --- Projects and suggestions ------------------------------------------------------------------
def relevant_projects(resume: Resume, target_skills, extractor: SkillExtractor | None = None) -> list[dict]:
    """Project and experience lines that mention skills the target asks for, strongest first."""
    extractor = extractor or get_extractor()
    targets = {s for s in target_skills if not is_professional(s)}
    rows = []
    for section in ("Projects", "Experience"):
        for line in resume.sections.get(section, []):
            shared = [s for s in expand_skills(extractor.skill_names(line)) if s in targets]
            if shared:
                rows.append({"section": section, "text": line, "skills": shared})
    return sorted(rows, key=lambda r: (-len(r["skills"]), r["section"] != "Projects"))[:6]


_NUMBER = re.compile(r"\d+(?:\.\d+)?\s?%|\b\d{2,}\b(?!\s?(?:19|20)\d{2})")
_LINK = re.compile(r"github\.com|linkedin\.com|https?://|portfolio", re.I)


def improvement_suggestions(resume: Resume, missing_skills: list[str], extractor: SkillExtractor | None = None) -> list[str]:
    """Checks on the document itself. Suggestions never tell the user to claim a skill they lack."""
    extractor = extractor or get_extractor()
    tips = []
    evidence_text = "\n".join(resume.sections.get("Projects", []) + resume.sections.get("Experience", []))
    shown = set(expand_skills(extractor.skill_names(evidence_text)))
    listed_only = [s for s in resume.skills if s not in shown and not is_professional(s)]
    if evidence_text and listed_only:
        tips.append(f"{', '.join(listed_only[:5])} {'appears' if len(listed_only) == 1 else 'appear'} in your skills list "
                    "but not in a project or job entry. Show where you used them.")
    if missing_skills:
        tips.append(f"The target asks for {', '.join(missing_skills[:4])}, not mentioned in the resume. Add these only where you "
                    "have really used them, with the work that shows it. Otherwise treat them as learning goals.")
    bullets = resume.sections.get("Projects", []) + resume.sections.get("Experience", [])
    if bullets and sum(bool(_NUMBER.search(re.sub(r"\b(?:19|20)\d{2}\b", "", b))) for b in bullets) < max(1, len(bullets) // 6):
        tips.append("Few project or job lines include a number. Where you can verify one, add scale or results, such as records "
                    "handled, users or time saved.")
    if not _LINK.search(resume.text):
        tips.append("No GitHub, LinkedIn or portfolio link was found. A link lets reviewers check your work.")
    words = len(resume.text.split())
    if words < 150:
        tips.append(f"The resume has about {words} words, which leaves little evidence to assess. Add detail to projects or coursework.")
    elif words > 1100:
        tips.append(f"The resume has about {words:,} words. Cut entries that do not support the target role.")
    tips += resume.warnings
    return tips
