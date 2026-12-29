"""My profile: resume upload, review of extracted skills and comparison with a role."""

import streamlit as st

from src.resume_parser import MAX_RESUME_MB, ResumeError, improvement_suggestions, parse_resume, relevant_projects
from src.utils import SAMPLE, is_professional, skill_category
from views import common

state = st.session_state
common.page_header("Your skills and resume",
                   "Upload a resume to read the skills from it, or pick them by hand. Check the list before you use it, "
                   "because every other page works from it.")


def load(data: bytes, name: str) -> None:
    try:
        resume = parse_resume(data, name)
    except ResumeError as error:
        st.error(str(error))
        return
    state["resume"], state["resume_name"] = resume, name
    state["skills"] = [s for s in common.skill_options() if s in set(resume.skills)]


upload, manual = st.columns(2, gap="large")
with upload:
    file = st.file_uploader(f"Resume (PDF, DOCX or TXT, up to {MAX_RESUME_MB} MB)", type=["pdf", "docx", "txt"],
                            key=f"resume_file_{state['upload_round']}", max_upload_size=MAX_RESUME_MB)
    if file and state.get("resume_file_id") != file.file_id:
        state["resume_file_id"] = file.file_id
        load(file.getvalue(), file.name)
    if st.button("Try a sample resume", help="A fictional student, used for testing"):
        load((SAMPLE / "sample_resume.txt").read_bytes(), "sample_resume.txt")
with manual:
    common.skills_input("Your skills (edit freely)")
    st.markdown("Remove anything that was read wrongly and add what is missing.")
    st.button("Clear my data", on_click=common.clear_personal_data,
              help="Removes the resume, skills, pasted text, uploaded listings and roadmap progress")
common.note("The file is read in memory for this session only. It is not saved, shared or used for training. "
            "Clear my data removes it at once.")

resume = state["resume"]
if not state["skills"] and resume is None:
    st.info("Nothing here yet. Upload a resume, try the sample or type a few skills to start.")
    st.stop()

if state["skills"]:
    technical = sum(not is_professional(s) for s in state["skills"])
    st.header(f"{technical} technical and {len(state['skills']) - technical} professional skills", anchor=False)
    for category in dict.fromkeys(skill_category(s) for s in state["skills"]):
        st.markdown(f"**{category}**")
        common.tags(s for s in state["skills"] if skill_category(s) == category)

if resume is not None:
    st.header(f"What was read from {common.text(state['resume_name'])}", anchor=False)
    sections = [s for s in ("Education", "Experience", "Projects", "Certifications") if resume.sections.get(s)]
    if sections:
        for tab, name in zip(st.tabs(sections), sections):
            with tab:
                st.markdown("\n".join(f"- {common.text(line)}" for line in resume.sections[name][:25]))
                if name == "Certifications" and resume.certifications:
                    st.markdown(f"Recognised certifications: {', '.join(resume.certifications)}")
                if len(resume.sections[name]) > 25:
                    st.markdown(f"{len(resume.sections[name]) - 25} more lines are not shown.")
    else:
        st.warning("No standard sections were recognised. Skills were still read from the full text.")
    with st.expander("Where each skill was found"):
        st.dataframe([{"Skill": m.skill, "Category": skill_category(m.skill), "Text": m.evidence} for m in resume.matches],
                     hide_index=True, width="stretch")

st.header("Compare with a role", anchor=False)
common.role_input()
profile = common.role_profile(state["target_role"])
if not profile.postings:
    st.info(f"The current dataset has no postings for {profile.role}.")
    st.stop()
gap = common.target_gap(profile)
common.score_block(gap.score, f"of the skill demand for {profile.role} is covered by the skills above")
have, missing = st.columns(2, gap="large")
with have:
    st.markdown("**Matched skills**")
    common.tags(gap.matched["skill"], "have", "None yet.")
with missing:
    st.markdown("**Missing skills**")
    common.tags(gap.missing["skill"].head(12), "gap", "None among the skills tracked for this role.")
common.link("views/gap.py", "See how the score is built")
common.link("views/job_description.py", "Compare with one specific vacancy instead")

if resume is not None:
    st.subheader("Lines that already support this role", anchor=False)
    projects = relevant_projects(resume, [*profile.core["skill"], *profile.supporting["skill"]])
    if projects:
        st.markdown("\n".join(f"- {common.text(p['text'])} ({p['section']}: {', '.join(p['skills'])})" for p in projects))
    else:
        st.markdown("No project or experience line mentions a skill this role asks for.")
    st.subheader("Suggestions for the document", anchor=False)
    st.markdown("\n".join(f"- {tip}" for tip in improvement_suggestions(resume, gap.missing["skill"].tolist())))
