"""State, cached data and shared page elements."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from src import data_loader
from src.career_recommender import CareerRecommender
from src.job_analyser import ALL, filter_jobs
from src.skill_demand import monthly_trend, skill_combinations
from src.skill_gap import RoleProfile, analyse_gap, build_role_profile
from src.utils import EXPERIENCE_LEVELS, PLANNING_ROLES, SMALL_SAMPLE, categories, load_catalogue

BUNDLED, UPLOADED, COMBINED = "Bundled historical postings", "My uploaded listings", "Both together"

DEFAULTS = {
    "skills": [], "target_role": "Data Analyst", "country": ALL, "experience": ALL, "location": ALL, "level": "Beginner",
    "dataset": BUNDLED, "user_jobs": None, "user_report": None, "resume": None, "resume_name": None, "done": [], "jd_text": "",
    "compare_roles": ["AI/ML Engineer", "Data Scientist"], "upload_round": 0,
}


def init_state() -> None:
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value.copy() if isinstance(value, list) else value


def clear_personal_data() -> None:
    """Button callback: remove the resume, skills, pasted text, uploads and progress from this session."""
    round_number = st.session_state.get("upload_round", 0) + 1
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    init_state()
    st.session_state["upload_round"] = round_number  # gives file uploaders new keys, which empties them


def _store(key: str) -> None:
    st.session_state[key] = st.session_state[f"_{key}"]


def keep(key: str) -> dict:
    """Widget arguments that keep a value when the user changes page.

    Streamlit drops widget state for pages that are not on screen, so the value lives under ``key`` and the
    widget uses ``_key``.
    """
    st.session_state[f"_{key}"] = st.session_state[key]
    return {"key": f"_{key}", "on_change": _store, "args": (key,)}


# --- Data ---------------------------------------------------------------------------------------
def current_jobs() -> pd.DataFrame:
    bundled, uploaded = data_loader.load_bundled_jobs(), st.session_state["user_jobs"]
    if uploaded is None or st.session_state["dataset"] == BUNDLED:
        return bundled
    return uploaded if st.session_state["dataset"] == UPLOADED else pd.concat([bundled, uploaded], ignore_index=True)


def uses_bundled_only() -> bool:
    return st.session_state["user_jobs"] is None or st.session_state["dataset"] == BUNDLED


@st.cache_resource(show_spinner="Preparing role profiles")
def _bundled_recommender() -> CareerRecommender:
    return CareerRecommender(data_loader.load_bundled_jobs())


def recommender() -> CareerRecommender:
    # Results from uploads are never put in the shared cache, so they stay inside the user's session.
    return _bundled_recommender() if uses_bundled_only() else CareerRecommender(current_jobs(), minimum=3)


@st.cache_data(show_spinner=False, max_entries=64)
def _bundled_profile(role: str, country: str, experience: str, location: str) -> RoleProfile:
    return build_role_profile(data_loader.load_bundled_jobs(), role, data_loader.load_onet(), country, experience, location)


def role_profile(role: str, country: str = ALL, experience: str = ALL, location: str = ALL) -> RoleProfile:
    if uses_bundled_only():
        return _bundled_profile(role, country, experience, location)
    return build_role_profile(current_jobs(), role, data_loader.load_onet(), country, experience, location)


def target_profile() -> RoleProfile:
    s = st.session_state
    return role_profile(s["target_role"], s["country"], s["experience"], s["location"])


def target_gap(profile: RoleProfile):
    return analyse_gap(profile, st.session_state["skills"], data_loader.load_onet())


@st.cache_data(show_spinner=False, max_entries=64)
def _bundled_pairs(filters: tuple, minimum: int) -> pd.DataFrame:
    return skill_combinations(filter_jobs(data_loader.load_bundled_jobs(), *filters), minimum=minimum)


def skill_pairs(selected: pd.DataFrame, filters: tuple, minimum: int) -> pd.DataFrame:
    return _bundled_pairs(filters, minimum) if uses_bundled_only() else skill_combinations(selected, minimum=minimum)


@st.cache_data(show_spinner=False, max_entries=32)
def _bundled_trend(skills: tuple) -> pd.DataFrame:
    return monthly_trend(data_loader.load_bundled_jobs(), list(skills))


def skill_trend(jobs: pd.DataFrame, skills: list[str]) -> pd.DataFrame:
    return _bundled_trend(tuple(skills)) if uses_bundled_only() else monthly_trend(jobs, skills)


# --- Inputs ---------------------------------------------------------------------------------------
@st.cache_data
def skill_options() -> list[str]:
    order = categories()
    return [s.name for s in sorted(load_catalogue().values(), key=lambda s: (order.index(s.category), s.name.lower()))]


def skills_input(label: str = "Your skills") -> None:
    st.multiselect(label, skill_options(), placeholder="Type a skill, for example Python", **keep("skills"))


def role_input(label: str = "Target role") -> None:
    st.selectbox(label, PLANNING_ROLES, **keep("target_role"))


def level_options() -> list[str]:
    return [ALL, *EXPERIENCE_LEVELS]


# --- Page elements -----------------------------------------------------------------------------------
CSS = """
<style>
.block-container {max-width: 1180px; padding-top: 4.8rem; padding-bottom: 4rem;}
h1 {letter-spacing: -0.02em; line-height: 1.12; padding-bottom: .2rem;}
h2 {margin-top: 1.1rem;}
.lede {font-size: 1.1rem; line-height: 1.55; max-width: 68ch; color: #34495A; margin: 0 0 .9rem;}
.source {font-size: .88rem; line-height: 1.45; color: #566877; max-width: 88ch; margin: .1rem 0 1rem;}
.route {display: flex; margin: .6rem 0 1.2rem; padding: 0; list-style: none; position: relative;}
.route li {flex: 1 1 0; min-width: 0; text-align: center; position: relative; padding: 24px 3px 0; margin: 0; font-size: .82rem;
  line-height: 1.25; overflow-wrap: break-word; hyphens: auto;}
.route li::before {content: ""; position: absolute; top: 8px; left: 0; right: 0; height: 3px; background: #CBD8DF;}
.route li:first-child::before {left: 50%;} .route li:last-child::before {right: 50%;}
.route li::after {content: ""; position: absolute; top: 1px; left: calc(50% - 8.5px); width: 17px; height: 17px; box-sizing: border-box;
  border-radius: 50%; background: #FFF; border: 3px solid #A3155A;}
.route li.have::after {background: #A3155A;}
.route li.gap {color: #34495A;} .route li.have {font-weight: 700;}
.route small {display: block; color: #566877; font-weight: 400; font-size: .78rem;}
.score {display: flex; align-items: center; gap: .8rem; margin: 0 0 .6rem;}
.score b {font-size: 3rem; font-weight: 800; line-height: 1; letter-spacing: -.02em; white-space: nowrap;}
.score span {color: #34495A; max-width: 32ch; line-height: 1.35;}
.tags {display: flex; flex-wrap: wrap; gap: 6px; margin: .2rem 0 .9rem; padding: 0; list-style: none;}
.tags li {border: 1.5px solid #CBD8DF; border-radius: 3px; padding: 4px 9px 2px; font-size: .92rem; line-height: 1.3; margin: 0;}
.tags.have li {background: #A3155A; border-color: #A3155A; color: #FFF;}
.tags.gap li {border-color: #A3155A;}
.st-key-map {overflow-x: auto;}
.foot {border-top: 1px solid #CBD8DF; margin-top: 3rem; padding-top: .9rem; font-size: .88rem; color: #566877;}
@media (max-width: 760px) {
  .block-container {padding-top: 4rem;}
  .route {flex-direction: column;}
  .route li {text-align: left; padding: 3px 0 9px 28px; font-size: .95rem;}
  .route li::before, .route li:first-child::before, .route li:last-child::before {left: 7px; right: auto; top: 0; width: 3px; height: 100%;}
  .route li::after {left: 0; top: 4px;}
  .st-key-map [data-testid="stPlotlyChart"], .st-key-map > div {min-width: 960px;}
  .route small {display: inline; margin-left: .4rem;}
}
</style>
"""


def text(value) -> str:
    """Escape user or dataset text for Markdown: no HTML, links, formatting or LaTeX."""
    escaped = html.escape(str(value), quote=False)
    for mark in "\\`*_[]$~":
        escaped = escaped.replace(mark, "\\" + mark)
    return escaped


def page_header(title: str, lede: str) -> None:
    st.title(title, anchor=False)
    st.markdown(f'<p class="lede">{html.escape(lede)}</p>', unsafe_allow_html=True)


def note(message: str) -> None:
    st.markdown(f'<p class="source">{html.escape(message)}</p>', unsafe_allow_html=True)


def source_note(jobs: pd.DataFrame, extra: str = "") -> None:
    """State where figures come from, how old they are and how many postings they rest on."""
    parts = [f"Based on {len(jobs):,} postings."]
    sources = set(jobs["source"].dropna()) if len(jobs) else set()
    if "Dice.com (US)" in sources:
        parts.append("Dice.com, US (crawl published 2017).")
    if "Naukri.com (India)" in sources:
        parts.append("Naukri.com, India (January 2015 to January 2017).")
    if any(s.startswith("Uploaded") for s in sources):
        parts.append("Includes your uploaded listings.")
    if sources & set(data_loader.SOURCES):
        parts.append("Historical data, not live vacancies.")
    note(" ".join([*parts, extra]).strip())


def tags(skills, kind: str = "", empty: str = "") -> None:
    skills = list(skills)
    if skills:
        items = "".join(f"<li>{html.escape(s)}</li>" for s in skills)
        st.markdown(f'<ul class="tags {kind}">{items}</ul>', unsafe_allow_html=True)
    elif empty:
        st.markdown(empty)


def route(profile: RoleProfile, have) -> None:
    """Core skills as stops on a line: filled when the user has the skill, hollow when it is a gap."""
    items = []
    for row in profile.core.itertuples():
        owned = row.skill in have
        items.append(f'<li class="{"have" if owned else "gap"}" title="{"You have this" if owned else "Gap"}">'
                     f"{html.escape(row.skill)}<small>{row.share:.0%}</small></li>")
    st.markdown(f'<ol class="route">{"".join(items)}</ol>', unsafe_allow_html=True)


def score_block(score: float, message: str) -> None:
    st.markdown(f'<p class="score"><b>{score:.0f}%</b><span>{html.escape(message)}</span></p>', unsafe_allow_html=True)


def chart(figure, key: str) -> None:
    st.plotly_chart(figure, key=key, theme=None, width="stretch", config={"displayModeBar": False, "responsive": True})


def sample_warning(profile: RoleProfile) -> None:
    names = {"location": "place", "experience": "experience level", "country": "country"}
    if profile.relaxed:
        st.info(f"Fewer than {SMALL_SAMPLE} postings matched every filter, so the {' and '.join(names[r] for r in profile.relaxed)} "
                f"filter was dropped. The figures use {profile.postings:,} postings"
                + (f" ({profile.scope})." if profile.scope else " from all places and levels."))
    if profile.postings < 100:
        st.warning(f"Only {profile.postings} postings were found for {profile.role}. Treat the percentages as rough.")


def link(path: str, label: str) -> None:
    st.page_link(path, label=label, icon=":material/arrow_forward:")
