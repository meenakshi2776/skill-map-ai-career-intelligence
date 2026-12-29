"""Compare two or more roles."""

import streamlit as st

from src import data_loader, visualizations as viz
from src.role_comparison import GROUPS, compare_facts, compare_skills, load_responsibilities, shared_and_distinct
from src.utils import PLANNING_ROLES
from views import common

jobs = common.current_jobs()
common.page_header("How do these roles differ?",
                   "Compare what employers asked for in two to four roles. The first part is counted from postings; general guidance follows separately.")
st.multiselect("Roles", PLANNING_ROLES, max_selections=4, **common.keep("compare_roles"))
sizes = jobs["role"].value_counts()
roles = [r for r in st.session_state["compare_roles"] if sizes.get(r, 0)]
absent = [r for r in st.session_state["compare_roles"] if r not in roles]
if absent:
    st.info(f"The current dataset has no postings for {', '.join(absent)}.")
if len(roles) < 2:
    st.info("Choose at least two roles that have postings.")
    st.stop()
small = [f"{r} ({sizes[r]})" for r in roles if sizes[r] < 120]
if small:
    st.warning(f"Small samples: {', '.join(small)} postings. Differences of a few points mean little here.")

st.header("Observed in the postings", anchor=False)
st.table(compare_facts(jobs, roles).T.astype(str))
common.note("A role counts as open to 0-1 years when the stated minimum is below two years.")

st.subheader(f"{roles[0]} and {roles[1]}: overlap and difference", anchor=False)
difference = shared_and_distinct(jobs, roles[0], roles[1])
parts = ((f"At least twice as common for {roles[0]}", roles[0]), ("Common to both", "shared"),
         (f"At least twice as common for {roles[1]}", roles[1]))
for column, (title, key) in zip(st.columns(3), parts):
    with column:
        st.markdown(f"**{title}**")
        common.tags(difference[key], empty="None in this data.")

group = st.selectbox("Skill group", list(GROUPS))
matrix = compare_skills(jobs, roles, group)
if matrix.empty:
    st.info("These roles' postings mention nothing in this group.")
else:
    common.chart(viz.grouped_bars(matrix), "comparison")
common.source_note(jobs[jobs["role"].isin(roles)])

st.subheader("Recurring responsibilities", anchor=False)
responsibilities = load_responsibilities()
for column, role in zip(st.columns(len(roles), gap="medium"), roles):
    with column:
        st.markdown(f"**{role}**")
        items = responsibilities.get(role, {}).get("items", [])[:5]
        st.markdown("\n".join(f"- **{i['topic'].capitalize()}** ({i['postings']} postings): \u201c{common.text(i['example'])}\u201d" for i in items)
                    or "No topic stood out for this role.")
common.note("Topics that duty statements mention more often for this role than for others, each with one sentence from a real posting. Bundled "
            "postings only. Counts are low because employers word the same duty in many ways.")

st.header("General career guidance", anchor=False)
st.markdown("These descriptions come from O*NET, a US Department of Labor reference. They cover broad occupations and are not derived from the postings above.")
occupations = data_loader.load_onet_occupations()
for column, role in zip(st.columns(len(roles), gap="medium"), roles):
    with column:
        st.markdown(f"**{role}**")
        for row in occupations[occupations["role"] == role].itertuples():
            st.markdown(f"*{row.occupation}*" + (f": {row.description}" if isinstance(row.description, str) else ""))
common.note("Includes information from the O*NET 30.3 Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), "
            "used under CC BY 4.0. O*NET is a trademark of USDOL/ETA. The mapping of occupations to roles is this project's own.")
