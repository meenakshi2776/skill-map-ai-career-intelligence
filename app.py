"""SkillMap AI: Job Market & Career Intelligence Platform.

Run with: streamlit run app.py
"""

import streamlit as st

from src.utils import AUTHOR, REPO_URL
from views import common

st.set_page_config(page_title="SkillMap AI", page_icon="static/icon.png", layout="wide", initial_sidebar_state="collapsed")
common.init_state()
st.html(common.CSS)
st.logo("static/logo.svg", size="large")

page = st.navigation(
    [
        st.Page("views/overview.py", title="Overview", default=True),
        st.Page("views/demand.py", title="Skill demand", url_path="demand"),
        st.Page("views/profile.py", title="My profile", url_path="profile"),
        st.Page("views/gap.py", title="Skill gap", url_path="skill-gap"),
        st.Page("views/job_description.py", title="Job description", url_path="job-description"),
        st.Page("views/roadmap.py", title="Roadmap", url_path="roadmap"),
        st.Page("views/compare.py", title="Compare roles", url_path="compare"),
        st.Page("views/salaries.py", title="Salaries", url_path="salaries"),
        st.Page("views/data.py", title="Data and methods", url_path="data"),
    ],
    position="top",
)
page.run()

st.markdown(
    f'<div class="foot">SkillMap AI by {AUTHOR}. <a href="{REPO_URL}">Source code</a>. '
    "Uploaded files are processed in memory and are not saved.</div>",
    unsafe_allow_html=True,
)
