"""Salary insights from postings that state pay."""

import streamlit as st

from src import visualizations as viz
from src.job_analyser import ALL
from src.salary_analysis import (
    MINIMUM_SAMPLE, available_currencies, coverage_note, format_money, salary_by, salary_by_pair, salary_by_skill, salary_records,
)
from src.utils import EXPERIENCE_LEVELS
from views import common

jobs = common.current_jobs()
common.page_header("What did postings say about pay?",
                   "Only listings that state an annual range are used. Nothing is estimated, and currencies are never mixed.")
currencies = available_currencies(jobs)
if not currencies:
    st.info(f"Salary analysis is hidden because fewer than {MINIMUM_SAMPLE} postings in this dataset state an annual salary range with a currency. "
            "Uploaded files need salary_min, salary_max and currency columns.")
    st.stop()

names = {"INR": "Indian rupees (India)", "USD": "US dollars (United States)"}
left, right = st.columns(2)
currency = left.selectbox("Currency", currencies, format_func=lambda c: names.get(c, c))
level = right.selectbox("Experience", [ALL, *EXPERIENCE_LEVELS])
records = salary_records(jobs, currency)
scope = jobs[jobs["country"].isin(set(records["country"]))]
if level != ALL:
    records, scope = records[records["experience_level"] == level], scope[scope["experience_level"] == level]
st.warning(f"{coverage_note(scope, records)}. Employers that publish pay are not typical of all employers, and the bundled data dates from 2015 to 2017. "
           "Use this to compare roles with each other, not to set an expected salary today.")
if len(records) < MINIMUM_SAMPLE:
    st.info(f"Fewer than {MINIMUM_SAMPLE} postings match. Set experience back to All.")
    st.stop()
st.markdown(f"The middle of the stated range was **{format_money(records['midpoint'].median(), currency)}** a year for the median posting.")


def section(title: str, table, label: str, key: str, caption: str = "") -> None:
    st.header(title, anchor=False)
    if table.empty:
        st.info("No group has enough postings with a stated salary.")
        return
    common.chart(viz.salary_ranges(table, label, currency), key)
    if caption:
        common.note(caption)


section("By role", salary_by(records, "role"), "role", "salary_role",
        "The dot and the figure are the median. The bar covers the middle half of postings. n is the number of postings. "
        f"Roles with fewer than {MINIMUM_SAMPLE} are left out.")
section("By experience", salary_by(records, "experience_level"), "experience_level", "salary_level")
section("By location", salary_by(records, "location").head(12), "location", "salary_place",
        "Differences also reflect which roles and levels were advertised in each place.")
section("Skills in the better-paid postings", salary_by_skill(records), "skill", "salary_skill",
        "Postings that mention the skill, at least 15 each. This is an association: senior roles list more skills, so it does not mean that "
        "learning a skill raises pay by this amount.")
section("Skill combinations", salary_by_pair(records), "pair", "salary_pair", "Pairs in at least 12 postings with a stated salary. The same caution applies.")
with st.expander("See the postings behind these figures"):
    st.dataframe(records[["title", "company", "role", "location", "experience_level", "salary_min", "salary_max", "posted", "source"]],
                 hide_index=True, width="stretch")
common.source_note(records, f"Currency: {currency}. Hourly and monthly pay is excluded.")
