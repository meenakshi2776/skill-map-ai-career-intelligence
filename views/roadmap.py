"""Learning roadmap built from the user's gaps."""

import json

import streamlit as st

from src.roadmap_generator import LEVELS, build_roadmap, roadmap_table
from src.utils import PLANNING_ROLES, load_catalogue
from views import common

state = st.session_state
common.page_header("What to learn, and in what order",
                   "The plan starts from your gaps, puts prerequisites first and adds skills that are in demand today.")


def toggle(skill: str) -> None:
    state["done"] = sorted(set(state["done"]) ^ {skill})


def add_finished(skills: list[str]) -> None:
    state["skills"] = [*state["skills"], *skills]


def restore() -> None:
    file = state[f"progress_{state['upload_round']}"]
    if not file:
        return
    try:
        saved, catalogue = json.loads(file.getvalue()), load_catalogue()
        skills, done = ([s for s in saved[key] if s in catalogue] for key in ("skills", "done"))
        level, role = saved["level"], saved["target_role"]
        if level not in LEVELS or role not in PLANNING_ROLES:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        state["restore_error"] = True
        return
    state["skills"], state["done"], state["level"], state["target_role"] = skills, done, level, role


role_column, level_column = st.columns([3, 2], vertical_alignment="bottom")
with role_column:
    common.role_input()
with level_column:
    st.selectbox("Your current level", LEVELS, **common.keep("level"))
common.skills_input("Skills you already have")
with st.expander("Continue a saved plan"):
    st.file_uploader("Progress file (JSON) saved from this page", type=["json"], key=f"progress_{state['upload_round']}", on_change=restore)
    if state.pop("restore_error", False):
        st.error("This is not a SkillMap progress file. Choose the JSON file you saved from this page.")

profile = common.target_profile()
if not profile.postings:
    st.info(f"The current dataset has no postings for {profile.role}, so there is nothing to plan from.")
    st.stop()
gap = common.target_gap(profile)
steps = build_roadmap(profile, gap, state["skills"], state["level"])
if not steps:
    st.success("You cover every skill tracked for this role. Build a larger project that combines them, or pick a neighbouring role.")
    st.stop()
if not state["skills"]:
    st.info("No skills are listed, so this plan assumes a fresh start. Add what you know to shorten it.")
common.sample_warning(profile)

finished = [s.skill for s in steps if s.skill in state["done"]]
st.progress(len(finished) / len(steps), text=f"{len(finished)} of {len(steps)} steps done")
if finished:
    st.button("Move finished steps to my skills", on_click=add_finished, args=(finished,),
              help="Updates your match score and replaces these steps with the next gaps")
common.note("No durations are given, because the time a skill takes depends on your background and how deep you go. "
            "Finishing the plan does not guarantee a job.")

for step in steps:
    with st.container(border=True):
        name, tick = st.columns([5, 1], vertical_alignment="center")
        name.markdown(f"### {step.order}. {step.skill}")
        state[f"_done_{step.skill}"] = step.skill in state["done"]
        tick.checkbox("Done", key=f"_done_{step.skill}", on_change=toggle, args=(step.skill,))
        st.markdown(f"**Why this role needs it.** {step.reason}  \n**Why it is useful.** {step.why}")
        with st.expander("Prerequisites, project and resource"):
            ready = {p for p in step.prerequisites if p not in step.missing_prerequisites}
            first = ", ".join(p + (" (you have it)" if p in ready else "") for p in step.prerequisites)
            st.markdown(f"**Learn first:** {first or 'nothing specific'}")
            st.markdown(f"**Practice project:** {step.project}")
            st.markdown(f"**Resource:** [{step.resource}]({step.url})" if step.url
                        else "**Resource:** none is listed for this skill yet. Start with its official documentation.")

st.header("Keep your plan", anchor=False)
common.note("Progress lives only in this browser session. Save it to continue another day.")
saved = {"skills": state["skills"], "target_role": state["target_role"], "level": state["level"], "done": state["done"]}
with st.container(horizontal=True):
    st.download_button("Save progress (JSON)", json.dumps(saved, indent=1), "skillmap_progress.json", "application/json")
    st.download_button("Download plan (CSV)", roadmap_table(steps, state["done"]).to_csv(index=False), "roadmap.csv", "text/csv")
