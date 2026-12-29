"""Overview: the skill map and a summary of the market and the user's position."""

import streamlit as st

from src import data_loader, visualizations as viz
from src.job_analyser import counts, summary
from src.roadmap_generator import build_roadmap
from src.role_comparison import shared_and_distinct
from src.skill_demand import load_skill_map, skill_demand
from src.utils import expand_skills
from views import common

jobs = common.current_jobs()
state = st.session_state

common.page_header(
    "Where do your skills sit in the tech job market?",
    "Each dot is a skill employers asked for. Skills that appear in the same postings sit close together. "
    "Add yours to see your position and the nearest gaps for a role.",
)
left, right = st.columns([3, 2], vertical_alignment="bottom")
with left:
    common.skills_input()
with right:
    common.role_input()

known = expand_skills(state["skills"])
profile = common.target_profile()
targets = [*profile.core["skill"], *profile.supporting["skill"]] if state["skills"] else []
common.chart(viz.skill_map(load_skill_map(), known, targets), "map")
common.source_note(data_loader.load_bundled_jobs(), "Dot size shows how many postings mention the skill. Only closeness has meaning, "
                   "not direction. Technical skills with at least 70 postings are drawn.")

if state["skills"]:
    st.header(f"You and the {profile.role} role", anchor=False)
    if not profile.postings:
        st.info(f"The current dataset has no postings for {profile.role}. Pick another role.")
    else:
        gap = common.target_gap(profile)
        score, missing = st.columns([2, 3], gap="large")
        with score:
            common.score_block(gap.score, "of the skill demand for this role is covered by your skills")
            steps = build_roadmap(profile, gap, state["skills"], state["level"])
            done = [s.skill for s in steps if s.skill in state["done"]]
            st.progress(len(done) / len(steps) if steps else 1.0, text=f"Roadmap: {len(done)} of {len(steps)} steps done")
            common.link("views/gap.py", "Open the full skill-gap report")
            common.link("views/roadmap.py", "Open the roadmap")
        with missing:
            st.markdown("**Missing skills to start with**")
            common.tags(gap.missing["skill"].head(6), "gap", "None among the skills tracked for this role.")
            st.markdown("**Roles closest to your skills**")
            matches = common.recommender().recommend(state["skills"], top=3)
            for row in matches.itertuples():
                st.markdown(f"- {row.role}, mainly through {', '.join(row.because[:3])}")
            if matches.empty:
                st.markdown("Add at least one technical skill to get role suggestions.")
        common.route(profile, known)
        common.note("Core skills for the role, most requested first. Filled stops are skills you have.")

st.header("What employers asked for", anchor=False)
facts = summary(jobs)
st.markdown(f"**{facts['postings']:,} postings** from {facts['companies']:,} employers were analysed.")
skills_column, roles_column = st.columns(2, gap="large")
with skills_column:
    st.subheader("Most requested technical skills", anchor=False)
    common.chart(viz.share_bars(skill_demand(jobs, include_professional=False).head(10), "skill", highlight=known), "top_skills")
with roles_column:
    st.subheader("Most advertised roles", anchor=False)
    common.chart(viz.share_bars(counts(jobs, "role", 10), "role", highlight=[state["target_role"]], unit="of recognised titles"),
                 "top_roles")
common.note("Magenta marks your target role" + (" and your skills." if state["skills"] else "."))

st.subheader("Where the postings were", anchor=False)
countries = [c for c, n in jobs["country"].value_counts().items() if n >= 5][:2]
for column, country in zip(st.columns(max(len(countries), 1), gap="large"), countries):
    with column:
        st.markdown(f"**{common.text(country)}**")
        places = counts(jobs[jobs["country"] == country], "location", 6)
        common.chart(viz.share_bars(places, "location", unit="of this country's postings"), f"places_{country}")
common.source_note(jobs, "The sources were collected separately, so their sizes do not compare the two countries.")

first, second = (state["compare_roles"] + ["Data Scientist", "Data Analyst"])[:2]
difference = shared_and_distinct(jobs, first, second)
if any(difference.values()):
    st.header(f"{first} and {second} compared", anchor=False)
    parts = ((f"More common for {first}", first), ("Common to both", "shared"), (f"More common for {second}", second))
    for column, (title, key) in zip(st.columns(3), parts):
        with column:
            st.markdown(f"**{title}**")
            common.tags(difference[key][:6], empty="No clear difference in this data.")
    common.link("views/compare.py", "Compare other roles")
