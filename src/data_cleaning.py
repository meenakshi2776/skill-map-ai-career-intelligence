"""Cleaning, normalisation and duplicate removal for job postings."""

from __future__ import annotations

import html
import re

import numpy as np
import pandas as pd

from .skill_extractor import REQUIRED, SkillExtractor, get_extractor
from .utils import EXPERIENCE_LEVELS, NOT_STATED

COLUMNS = [
    "job_id", "title", "company", "role", "country", "location", "experience_min", "experience_max",
    "experience_level", "employment_type", "required_skills", "preferred_skills", "education",
    "certifications", "salary_min", "salary_max", "currency", "posted", "source", "excerpt",
]

# --- Job titles -> roles --------------------------------------------------------------------
# Checked in order; the first match wins. Specific roles come before general ones.
ROLE_RULES: list[tuple[str, str]] = [
    ("Other", r"recruit|\bsales\b|account (?:executive|manager)|teacher|faculty|trainer|telecall|content writer"
              r"|security guard|marketing|accountant|\bhr\b|human resource|business development"),
    ("AI/ML Engineer", r"machine learning|deep learning|artificial intelligence|\bai\b(?! illustrator)|\bml\b|\bnlp\b"
                       r"|natural language|computer vision"),
    ("Data Scientist", r"data scien"),
    ("Data Engineer", r"data engineer|\betl\b|hadoop|big ?data|data ?warehous|informatica|data ?stage|data integration"
                      r"|spark dev|data architect"),
    ("Data Analyst", r"data analy|\bbi\b|business intelligence|report(?:ing|s)? (?:analyst|dev)|tableau|power ?bi|qlik"
                     r"|cognos|obiee|analytics|microstrategy|ssrs"),
    ("Cybersecurity Analyst", r"security|cyber|penetration|\bsoc analyst|ethical hack|siem"),
    ("Business Analyst", r"business (?:systems? |process |data |functional )?analyst|functional analyst"),
    ("Project Manager", r"(?:project|program|programme|delivery) (?:manager|lead|coordinator|co-ordinator)|scrum ?master"),
    ("QA Engineer", r"\bqa\b|\btest(?:er|ing)?\b|quality (?:assurance|analyst|engineer)|\bsdet\b|selenium|automation eng"),
    ("Mobile Developer", r"android|\bios\b|iphone|mobile (?:app|dev|eng|soft)|swift|xamarin|objective"),
    ("Full Stack Developer", r"full.?stack"),
    ("UI/UX Designer", r"\bux\b|user experience|(?:ui|web|visual|graphic|interaction|product) ?design|interaction design"),
    ("Frontend Developer", r"front.?end|\bui\b|user interface|angular|react|javascript|java ?script|html"),
    ("Python Developer", r"python|django"),
    ("DevOps Engineer", r"dev ?ops|site reliab|(?:release|build) (?:engineer|manager)|jenkins"),
    ("Cloud Engineer", r"cloud|\baws\b|azure|open ?stack|vmware|virtualization"),
    ("Database Administrator", r"\bdba\b|database|sql server|pl/?sql|sql dev|oracle dev"),
    ("ERP/CRM Specialist", r"\bsap\b|salesforce|peoplesoft|oracle|dynamics|service ?now|\berp\b|\bcrm\b|siebel|workday"),
    ("Backend Developer", r"back.?end|\bjava\b|j2ee|\.net\b|dot ?net|\bphp\b|node|\bruby\b|\bc#|golang|spring|\bapi\b"
                          r"|asp|magento|drupal|laravel|codeigniter|wordpress"),
    ("Network & Systems Engineer", r"network|systems? (?:admin|engineer)|(?:linux|unix|windows|server) (?:admin|eng)"
                                   r"|infrastructure|voip|cisco|wintel"),
    ("IT Support", r"help ?desk|service desk|desktop|(?:technical|it|application|product|software) support"
                   r"|support (?:engineer|analyst|specialist|technician)"),
    ("Software Engineer (general)", r"software|programmer|developer|\bsde\b|application|web ?master|full time engineer"),
]
_ROLE_RULES = [(role, re.compile(pattern, re.I)) for role, pattern in ROLE_RULES]


def assign_role(title: str) -> str:
    """Map a job title to a role with ordered keyword rules."""
    title = str(title or "")
    return next((role for role, pattern in _ROLE_RULES if pattern.search(title)), "Other")


# --- Text -------------------------------------------------------------------------------------
_NAUKRI_TAIL = re.compile(r"Desired Candidate Profile\s+Education-.*?Doctorate Not Required|Desired Candidate Profile\s+"
                          r"Education-|(?:Company Profile|Contact Company)\b.*$", re.I | re.S)

_NAUKRI_META = re.compile(r"(?:Salary\s*:[^\n]{0,80}?)?Industry\s*:.{0,400}?Role\s*:.{0,80}?Keyskills", re.S)
_EMAIL = re.compile(r"[\w.+-]+\s*(?:@|\(@\)|\(at\)|\[at\])\s*[\w-]+(?:\s*\.\s*[\w-]+)+")
_PHONE = re.compile(r"(?<![\w,.$])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?)?\d{3,5}[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?![\w,])")


def remove_contacts(text: str) -> str:
    """Remove recruiter e-mail addresses and phone numbers."""
    return _PHONE.sub("[phone removed]", _EMAIL.sub("[email removed]", str(text or "")))


_CONTACT_CLAUSE = re.compile(r"removed\]|\bcontact\b|\bregards\b|\breach (?:me|out)\b|\bcall\b|\be-?mail|\bresumes?\b|\bcv\b|\bi am\b"
                             r"|\bmy name\b|@", re.I)


def make_excerpt(text: str, length: int = 240) -> str:
    """Short preview of a description without contact details or recruiter introductions."""
    kept = [c for c in re.split(r"(?<=[.!?])\s+|\n+", remove_contacts(text)) if not _CONTACT_CLAUSE.search(c)]
    preview = re.sub(r"\s+", " ", " ".join(kept)).strip()
    return preview if len(preview) <= length else preview[:length].rsplit(" ", 1)[0] + "..."


def clean_text(text) -> str:
    """Remove markup, job-board boilerplate and repeated whitespace."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    text = html.unescape(str(text))
    text = re.sub(r"<(?:br|/?p|/?li|/?ul|/?div)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[a-zA-Z/][^>]{0,200}>", " ", text)
    text = re.sub(r"^\s*Job Description\s+Send me Jobs like this", " ", text)
    text = _NAUKRI_META.sub("\nKeyskills: ", text)
    text = _NAUKRI_TAIL.sub(" ", text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


# --- Experience ---------------------------------------------------------------------------------
_EXPERIENCE_RANGE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|\u2013|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.I)
_EXPERIENCE_MIN = re.compile(r"(\d{1,2})\s*(?:\+|plus|or more)?\s*(?:years?|yrs?)(?!\s*(?:old|ago|in business))", re.I)
_EXPERIENCE_CONTEXT = re.compile(r"experience|exp\b|minimum|at least|hands.on|working|background", re.I)


def parse_experience(text) -> tuple[float, float]:
    """Return (minimum, maximum) years. Only numbers near experience wording are used."""
    text = str(text or "")
    short = len(text) < 40
    best: tuple[float, float] | None = None
    for pattern in (_EXPERIENCE_RANGE, _EXPERIENCE_MIN):
        for match in pattern.finditer(text):
            window = text[max(0, match.start() - 60):match.end() + 60]
            low = int(match.group(1))
            high = int(match.group(2)) if pattern is _EXPERIENCE_RANGE else np.nan
            if low > 20 or (high == high and (high < low or high > 40)):
                continue
            if short or _EXPERIENCE_CONTEXT.search(window):
                # Postings list several numbers; the largest minimum is the overall requirement.
                if best is None or low > best[0]:
                    best = (float(low), float(high))
        if best:
            return best
    if re.search(r"\bfreshers?\b|\bfresh graduates?\b|no experience (?:needed|required)|entry[- ]level", text, re.I):
        return 0.0, np.nan
    return np.nan, np.nan


def experience_level(minimum) -> str:
    if minimum is None or pd.isna(minimum):
        return NOT_STATED
    return EXPERIENCE_LEVELS[0 if minimum < 2 else 1 if minimum < 5 else 2 if minimum < 8 else 3]


# --- Employment type ----------------------------------------------------------------------------
def normalise_employment(value) -> str:
    text = str(value or "").lower()
    if text in {"", "nan", "none"}:
        return NOT_STATED
    if "intern" in text:
        return "Internship"
    if "full" in text or "perm" in text or "direct hire" in text or "employee" in text:
        return "Full-time"
    if "c2h" in text or "contract to hire" in text or "contract-to-hire" in text:
        return "Contract to hire"
    if any(w in text for w in ("contract", "corp-to-corp", "month", "temp", "w2", "freelance")):
        return "Contract"
    return "Part-time" if "part" in text else NOT_STATED


# --- Location --------------------------------------------------------------------------------------
_CITY_ALIASES = {
    "bangalore": "Bengaluru", "bengaluru": "Bengaluru", "bengaluru bangalore": "Bengaluru",
    "bombay": "Mumbai", "mumbai": "Mumbai",
    "navi mumbai": "Mumbai", "mumbai suburbs": "Mumbai", "thane": "Mumbai", "secunderabad": "Hyderabad", "hyderabad": "Hyderabad",
    "new delhi": "Delhi NCR", "delhi": "Delhi NCR", "noida": "Delhi NCR", "gurgaon": "Delhi NCR",
    "gurugram": "Delhi NCR", "ghaziabad": "Delhi NCR", "faridabad": "Delhi NCR", "greater noida": "Delhi NCR",
    "delhi ncr": "Delhi NCR", "ncr": "Delhi NCR", "chennai": "Chennai", "madras": "Chennai", "pune": "Pune",
    "kolkata": "Kolkata", "calcutta": "Kolkata", "trivandrum": "Thiruvananthapuram", "cochin": "Kochi",
    "kochi": "Kochi", "vadodara": "Vadodara", "baroda": "Vadodara",
}
US_STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY "
                "NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


def normalise_india_location(value) -> str:
    """Return the first recognisable city; Indian job boards often list several."""
    first = re.split(r"[,/;(|]", str(value or ""))[0].strip()
    if not first or first.lower() == "nan":
        return NOT_STATED
    return _CITY_ALIASES.get(re.sub(r"\s+", " ", first.lower()), first.title())


def normalise_us_location(value) -> str:
    match = re.search(r",\s*([A-Z]{2})\b", str(value or ""))
    return match.group(1) if match and match.group(1) in US_STATES else NOT_STATED


# --- Salary -----------------------------------------------------------------------------------------
_INR = re.compile(r"(\d{1,2}(?:,\d{2})+,\d{3}|\d{5,8})\s*-\s*(\d{1,3}(?:,\d{2})+,\d{3}|\d{5,8})\s*(?:INR\s*)?P\.?A", re.I)
_USD = re.compile(r"\$\s?(\d{2,3})(?:,(\d{3}))?(?:\.\d+)?\s?(k)?\s*(?:-|to|\u2013|and)\s*\$?\s?(\d{2,3})(?:,(\d{3}))?(?:\.\d+)?\s?(k)?"
                  r"(.{0,25})", re.I)


def parse_inr_salary(text) -> tuple[float, float]:
    """Parse annual rupee ranges such as "2,00,000 - 4,00,000 P.A"."""
    match = _INR.search(str(text or ""))
    if not match:
        return np.nan, np.nan
    low, high = (float(g.replace(",", "")) for g in match.groups())
    return (low, high) if 50_000 <= low <= high <= 20_000_000 else (np.nan, np.nan)


def parse_usd_salary(text) -> tuple[float, float]:
    """Parse annual dollar ranges. Hourly and ambiguous amounts are ignored, not converted."""
    for match in _USD.finditer(str(text or "")):
        low, low_t, low_k, high, high_t, high_k, after = match.groups()
        if re.search(r"hour|/ ?hr|\bhr\b|million|billion|\bper day", after, re.I):
            continue
        if not (high_t or high_k):
            continue
        low_value = float(low) * 1000 + float(low_t or 0)
        high_value = float(high) * 1000 + float(high_t or 0)
        if 20_000 <= low_value <= high_value <= 400_000 and high_value <= 3 * low_value:
            return low_value, high_value
    return np.nan, np.nan


# --- Education and certifications ---------------------------------------------------------------------
_DEGREES = [
    ("Doctorate", r"\bph\.?\s?d\b|doctorate(?! not)|doctoral"),
    ("Master's", r"master'?s?(?:'s)? (?:degree|in|of|or)|\bm\.?\s?tech\b|\bmca\b|\bmba\b|\bm\.?sc\b|\bms degree|\bpost ?graduate degree"),
    ("Bachelor's", r"bachelor|\bb\.?\s?tech\b|(?-i:\bB\.?\s?E\b)|\bbca\b|\bb\.?sc\b|\bbs/|\bbs degree|\bba/bs|\bbs\b in|undergraduate degree"
                   r"|college degree|engineering degree|degree in"),
]
_DEGREES = [(name, re.compile(p, re.I)) for name, p in _DEGREES]
CERTIFICATIONS = {
    "CISSP": r"\bcissp\b", "CISM": r"\bcism\b", "CISA": r"\bcisa\b", "CEH": r"\bceh\b", "Security+": r"security\s?\+",
    "CCNA": r"\bccna\b", "CCNP": r"\bccnp\b", "CCIE": r"\bccie\b", "PMP": r"\bpmp\b", "ITIL": r"\bitil\b.{0,20}certif",
    "CSM (Scrum Master)": r"\bcsm\b|certified scrum", "CBAP": r"\bcbap\b", "ISTQB": r"\bistqb\b",
    "AWS certification": r"aws certif|certified (?:aws|solutions architect)", "Azure certification": r"azure certif|\baz-\d{3}\b",
    "MCSE/MCSA": r"\bmcs[ea]\b", "RHCE/RHCSA": r"\brhc(?:e|sa)\b", "Oracle certification": r"\boc[apj]p?\b(?= )|oracle certif",
    "Network+": r"network\s?\+", "Six Sigma": r"six sigma", "GIAC": r"\bgiac\b|\bgcih\b|\bgsec\b", "PRINCE2": r"\bprince ?2\b",
}
_CERTIFICATIONS = {name: re.compile(p, re.I) for name, p in CERTIFICATIONS.items()}


def parse_education(text) -> str:
    """Return the lowest degree mentioned, which is normally the entry requirement."""
    found = [name for name, pattern in _DEGREES if pattern.search(str(text or ""))]
    return found[-1] if found else NOT_STATED


def parse_certifications(text) -> list[str]:
    return [name for name, pattern in _CERTIFICATIONS.items() if pattern.search(str(text or ""))]


# --- Pipeline -------------------------------------------------------------------------------------------
def remove_duplicates(jobs: pd.DataFrame) -> pd.DataFrame:
    """Drop reposts: same title, company and first 400 letters of the description."""
    key = (
        jobs["title"].str.lower().str.replace(r"\W+", "", regex=True)
        + "|" + jobs["company"].fillna("").str.lower().str.replace(r"\W+", "", regex=True)
        + "|" + jobs["description"].fillna("").str.lower().str.replace(r"\W+", "", regex=True).str[:400]
    )
    return jobs[~key.duplicated()].copy()


def enrich(jobs: pd.DataFrame, extractor: SkillExtractor | None = None) -> pd.DataFrame:
    """Derive role, skills, experience level, education and certifications from cleaned text."""
    extractor = extractor or get_extractor()
    jobs = jobs.copy()
    jobs["role"] = jobs["title"].map(assign_role)
    matches = [extractor.extract(f"{t}\n{d}\n{s}") for t, d, s in
               zip(jobs["title"], jobs["description"], jobs.get("skills_text", pd.Series("", index=jobs.index)))]
    jobs["required_skills"] = [[m.skill for m in ms if m.status == REQUIRED] for ms in matches]
    jobs["preferred_skills"] = [[m.skill for m in ms if m.status != REQUIRED] for ms in matches]
    jobs["experience_level"] = jobs["experience_min"].map(experience_level)
    stated = jobs.get("education_text", pd.Series("", index=jobs.index))
    jobs["education"] = (stated + " \n" + jobs["description"]).map(parse_education)
    jobs["certifications"] = jobs["description"].map(parse_certifications)
    jobs["excerpt"] = jobs["description"].map(make_excerpt)
    return jobs
