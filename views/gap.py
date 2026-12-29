"""Skill gap: compare the user's skills with a role."""

import streamlit as st

from src.career_recommender import similar_postings
from src.job_analyser import ALL, filter_jobs, options
from src.skill_gap import CORE_WEIGHT, SUPPORTING_WEIGHT, gap_summary, language_credit
from src.utils import PROFESSIONAL, expand_skills, is_professional, load_catalogue
from views import common

state, jobs = st.session_state, common.current_jobs()
common.page_header("What is missing for the role you want?",
                   "Your skills are compared with what employers asked for in real postings for that role.")

first = st.columns([2, 1, 1, 1])
with first[0]:
    common.role_input()
countries = options(jobs, "country")
if state["country"] not in countries:
    state["country"] = ALL
first[1].selectbox("Country", countries, **common.keep("country"))
places = options(filter_jobs(jobs, role=state["target_role"], country=state["country"]), "location", 5)
if state["location"] not in places:
    state["location"] = ALL
first[2].selectbox("Preferred location", places, **common.keep("location"))
first[3].selectbox("Experience level", common.level_options(), **common.keep("experience"))

def profile_jobs(profile):
    """The postings behind a profile, after any filters were relaxed."""
    filters = {k: (ALL if k in profile.relaxed else state[k]) for k in ("country", "experience", "location")}
    return filter_jobs(jobs, role=profile.role, **filters)


soft = [s for s, item in load_catalogue().items() if item.category == PROFESSIONAL]


def merge() -> None:
    state["skills"] = [*state["_technical"], *state["_professional"]]


state["_technical"] = [s for s in state["skills"] if not is_professional(s)]
state["_professional"] = [s for s in state["skills"] if is_professional(s)]
technical, professional = st.columns([3, 2])
technical.multiselect("Your technical skills", [s for s in common.skill_options() if s not in soft], key="_technical", on_change=merge,
                      placeholder="Type a skill, for example SQL")
professional.multiselect("Your professional skills", soft, key="_professional", on_change=merge, placeholder="For example Communication")

profile = common.target_profile()
if not profile.postings:
    st.info(f"The current dataset has no postings for {profile.role}. Pick another role or switch dataset on the Data and methods page.")
    st.stop()
common.sample_warning(profile)
if not state["skills"]:
    st.info("Add your skills above, or read them from a resume on the My profile page, to see your match.")
    st.subheader(f"Core skills for {profile.role}", anchor=False)
    common.route(profile, {})
    st.stop()

gap, known = common.target_gap(profile), expand_skills(state["skills"])
st.header("Your match", anchor=False)
common.score_block(gap.score, "of the skill demand for this role is covered by your technical skills")
st.markdown(gap_summary(profile, gap))
common.route(profile, known)
common.note("Core skills, most requested first. A filled stop is a skill you have. The percentage is the share of postings that mention it.")
common.source_note(profile_jobs(profile))

with st.expander("How this score is calculated"):
    st.markdown(f"""
Score = {CORE_WEIGHT:.0%} x core coverage + {SUPPORTING_WEIGHT:.0%} x supporting coverage

| Part | Meaning | You |
|---|---|---|
| Core coverage | Up to 12 technical skills in at least 15% of postings, weighted by how often each is requested | {gap.core_coverage:.0%} |
| Supporting coverage | Up to 12 more in at least 5% of postings, weighted the same way | {gap.supporting_coverage:.0%} |

- Programming languages count as one skill, because postings usually accept any of several. The most requested one gives full credit and
  others give credit in proportion to their demand. Your language credit is {language_credit(profile, known):.0%}.
- A specific skill also counts as the general one it depends on: Django counts as Python.
- Professional skills are listed separately and do not change the score, because so many postings name them.
- The 80/20 split and the 15% and 5% limits are design choices of this project, not an industry standard.

A high score does not predict an interview or an offer. Employers also weigh experience, projects, communication and fit.""")

have, missing = st.columns(2, gap="large")
with have:
    st.header("Skills you already have", anchor=False)
    common.tags(gap.matched["skill"], "have", "None of the skills tracked for this role yet.")
    if gap.implied:
        st.markdown("Credited through another skill: " + ", ".join(f"{s} (from {source})" for s, source in gap.implied.items()))
    if gap.other_skills:
        st.markdown("Yours, but rarely requested for this role: " + ", ".join(gap.other_skills))
with missing:
    st.header("Important missing skills", anchor=False)
    common.tags(gap.missing[gap.missing["tier"] == "Core"]["skill"], "gap", "You cover every core skill for this role.")
    support = gap.missing[gap.missing["tier"] == "Supporting"]["skill"]
    if len(support):
        st.markdown("Supporting skills, less often requested: " + ", ".join(support))

if len(gap.missing):
    st.header("Suggested learning priorities", anchor=False)
    st.dataframe(
        [{"Priority": i, "Skill": r.skill, "Postings that ask for it": r.share * 100, "Worded as a plus": r.preferred / r.postings * 100,
          "In demand today (O*NET)": "Yes" if r.current else "Not listed"} for i, r in enumerate(gap.missing.head(10).itertuples(), 1)],
        hide_index=True, width="stretch",
        column_config={"Postings that ask for it": st.column_config.NumberColumn(format="%.0f%%"),
                       "Worded as a plus": st.column_config.NumberColumn(format="%.0f%%", help="Share of mentions that are preferred, not required")})
    common.note("Priority is the share of postings, raised by half when O*NET lists the skill as in demand today. It is lowered when you already "
                "know a close substitute, such as another programming language, database, cloud or dashboard tool.")
if len(gap.current_additions):
    st.subheader("In demand today but rare in the older postings", anchor=False)
    common.tags(gap.current_additions["skill"].head(8))
    common.note("From O*NET 30.3. These do not affect the score. The roadmap includes some of them.")
table = profile.skills[profile.skills["tier"] != "Professional"]
preferred = table[(table["preferred"] >= 3) & (table["preferred"] >= 0.2 * table["postings"])]
if len(preferred):
    st.subheader("Skills often worded as a plus", anchor=False)
    common.tags(preferred["skill"].head(8))
st.subheader("Professional skills in these postings", anchor=False)
common.tags(gap.professional_have, "have")
if gap.professional_missing:
    st.markdown("Requested, but not in your list: " + ", ".join(gap.professional_missing))

report = "\n".join([
    f"# Skill-gap report: {profile.role}", "",
    f"Match: {gap.score:.0f}% of technical skill demand" + (f" ({profile.scope})" if profile.scope else ""), "", gap_summary(profile, gap), "",
    "## Skills you have", *[f"- {s}" for s in gap.matched["skill"]], "", "## Missing, in priority order",
    *[f"- {r.skill}: in {r.share:.0%} of postings" + (", in demand today (O*NET)" if r.current else "") for r in gap.missing.itertuples()], "",
    "## In demand today, rare in the older postings", *[f"- {s}" for s in gap.current_additions["skill"].head(8)], "",
    f"Score = {CORE_WEIGHT:.0%} core coverage + {SUPPORTING_WEIGHT:.0%} supporting coverage. Bundled postings date from 2015 to 2017. "
    "The score does not predict interviews or job offers.",
])
st.download_button("Download this report", report, "skill_gap_report.md", "text/markdown")
common.link("views/roadmap.py", "Turn the gaps into a roadmap")

with st.expander("Postings that most resemble your skills"):
    similar = similar_postings(filter_jobs(jobs, role=state["target_role"]), state["skills"])
    if similar.empty:
        st.markdown("No posting shares a technical skill with you yet.")
    else:
        st.dataframe([{"Title": r.title, "Employer": r.company, "Place": f"{r.location}, {r.country}", "Shared skills": ", ".join(r.shared),
                       "Overlap": r.overlap * 100, "Source": r.source} for r in similar.itertuples()], hide_index=True, width="stretch",
                     column_config={"Overlap": st.column_config.NumberColumn(format="%.0f%%")})
        common.note("Historical postings, shown as examples of real requirements. Bundled ones are closed and cannot be applied for.")
