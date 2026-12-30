"""Skill demand: rankings, filters, combinations and change over time."""

import streamlit as st

from src import data_loader, visualizations as viz
from src.job_analyser import ALL, experience_distribution, filter_jobs, options
from src.skill_demand import demand_by_group, emerging_skills, skill_demand
from src.utils import CORE_ROLES, EXPERIENCE_LEVELS, NOT_STATED, PROFESSIONAL, categories, expand_skills
from views import common

TECHNICAL = "All technical skills"
jobs = common.current_jobs()
common.page_header("Which skills do employers ask for?",
                   "Filter the postings, then read the ranking. A skill counts once per posting, however often it is repeated.")

row = st.columns(5)
role = row[0].selectbox("Role", options(jobs, "role"))
country = row[1].selectbox("Country", options(jobs, "country"))
in_country = filter_jobs(jobs, country=country)
location = row[2].selectbox("State or city", options(in_country, "location", 10 if len(jobs) > 500 else 1))
experience = row[3].selectbox("Experience", common.level_options())
employment = row[4].selectbox("Employment type", options(in_country, "employment_type"),
                              help="Naukri postings do not state an employment type.")
category_column, size_column = st.columns([3, 2], vertical_alignment="bottom")
category = category_column.selectbox("Skill category", [TECHNICAL, "All skills", *categories()])
size = size_column.segmented_control("Show", ["Top 10", "Top 20"], default="Top 10") or "Top 10"

selected = filter_jobs(jobs, role, country, location, experience, employment)
if selected.empty:
    st.info("No postings match these filters. Set one of them back to All.")
    st.stop()

ranking = skill_demand(selected, None if category in (TECHNICAL, "All skills") else category,
                       include_professional=category in ("All skills", PROFESSIONAL))
known = expand_skills(st.session_state["skills"])
st.header(f"{size} skills", anchor=False)
if ranking.empty:
    st.info("No skills from this category were found in the selected postings.")
else:
    common.chart(viz.share_bars(ranking.head(int(size.split()[1])), "skill", highlight=known), "ranking")
    if known:
        common.note("Magenta marks skills you have.")
common.source_note(selected, "Fewer than 30 postings: treat as anecdotal." if len(selected) < 30 else "")
if not ranking.empty:
    with st.expander("See the table, including required and preferred counts"):
        st.dataframe(ranking.assign(share=ranking["share"] * 100), hide_index=True, width="stretch", column_config={
            "skill": "Skill", "category": "Category", "postings": "Postings", "required": "Required", "preferred": "Preferred",
            "share": st.column_config.NumberColumn("Share of postings", format="%.1f%%")})
        st.download_button("Download as CSV", ranking.to_csv(index=False), "skill_demand.csv", "text/csv")

    st.header("How demand differs", anchor=False)
    view = st.segmented_control("Compare by", ["Role", "Location", "Experience"], default="Role") or "Role"
    top = ranking.head(12)["skill"].tolist()
    column = {"Role": "role", "Location": "location", "Experience": "experience_level"}[view]
    if view == "Role":
        present = filter_jobs(jobs, ALL, country, location, experience, employment)
        groups = st.multiselect("Roles to show", [r for r in options(jobs, "role") if r not in (ALL, "Other")],
                                default=[r for r in CORE_ROLES if (present["role"] == r).sum() >= 10][:6], max_selections=8)
    elif view == "Location":
        present = filter_jobs(jobs, role, country, ALL, experience, employment)
        groups = [v for v, n in present["location"].value_counts().items() if v != NOT_STATED and n >= 10][:8]
    else:
        present = filter_jobs(jobs, role, country, location, ALL, employment)
        groups = [v for v in EXPERIENCE_LEVELS if (present["experience_level"] == v).sum() >= 10]
    if groups:
        common.chart(viz.heatmap(demand_by_group(present, column, top, groups)), "by_group")
        common.note("Each cell is the share of that group's postings that mention the skill.")
    else:
        st.info("No group has at least 10 postings under these filters.")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.header("Skills requested together", anchor=False)
        pairs = common.skill_pairs(selected, (role, country, location, experience, employment), max(3, min(20, len(selected) // 40)))
        if pairs.empty:
            st.info("There are too few postings here to find reliable pairs.")
        else:
            common.chart(viz.share_bars(pairs.head(12), "pair"), "pairs")
            common.note("Ranked by how often the pair appears and by how much more often than chance. "
                        "Pairs true by definition, such as Django and Python, are left out.")
    with right:
        st.header("Experience asked for", anchor=False)
        levels = experience_distribution(selected)
        stated = int(levels["postings"].sum())
        if stated:
            common.chart(viz.share_bars(levels, "experience_level", unit="of postings that state experience"), "levels")
            common.note(f"{stated:,} of {len(selected):,} postings state a minimum.")
        else:
            st.info("None of these postings state experience.")

st.header("Is demand changing?", anchor=False)
index = data_loader.load_postings_index()
st.subheader("Technology postings on Indeed since 2020", anchor=False)
names = {"US": "United States", "GB": "United Kingdom", "CA": "Canada", "AU": "Australia", "DE": "Germany", "FR": "France"}
chosen = st.selectbox("Country for this chart", [c for c in names if c in set(index["country"])], format_func=names.get)
common.chart(viz.trend_lines(index[index["country"] == chosen], "date", "index", "sector", percent=False, baseline=100), "index")
common.note(f"100 is the level on 1 February 2020. Last observation: {index['date'].max():%d %B %Y}. Source: Indeed Hiring Lab "
            "Job Postings Index, CC BY 4.0. The six countries bundled here do not include India.")

st.subheader("Newer skills the older postings miss", anchor=False)
st.markdown("O*NET 30.3, the US Department of Labor's occupation database, lists these as in demand today. They appeared in fewer than 5% "
            "of the bundled 2015 to 2017 postings for the role.")
newer_role = st.selectbox("Role to check", CORE_ROLES, index=CORE_ROLES.index(role) if role in CORE_ROLES else 0)
newer = emerging_skills(data_loader.load_bundled_jobs(), data_loader.load_onet(), newer_role)
if newer.empty:
    st.markdown("Nothing meets that rule for this role.")
else:
    st.dataframe(newer.assign(share=newer["share"] * 100), hide_index=True, width="stretch", column_config={
        "skill": "Skill", "share": st.column_config.NumberColumn("Share of older postings", format="%.1f%%"),
        "occupation": "O*NET occupation that lists it"})
    common.note("The two sources measure demand differently, so read this as a change of direction, not a growth rate. O*NET occupations are "
                "broad: Python Developer, for example, uses the list for all software developers.")

dated = jobs.dropna(subset=["posted"])
if len(dated) >= 500:
    st.subheader("Month by month in the dated postings", anchor=False)
    picks = st.multiselect("Skills to plot", common.skill_options(), default=["Java", "JavaScript", "Python"], max_selections=4)
    trend = common.skill_trend(jobs, picks)
    if picks and len(trend):
        common.chart(viz.trend_lines(trend, "month", "share", "skill", percent=True), "monthly")
        common.note(f"Months with at least 80 postings, from {len(dated):,} dated postings. Dice postings carry no exact date and are left out. "
                    "The crawl was uneven, so small month-to-month moves are noise.")
