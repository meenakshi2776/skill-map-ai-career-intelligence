"""Job description analyser and comparison with the user's skills."""

import streamlit as st

from src.job_description_parser import JobDescriptionError, parse_job_description
from src.resume_parser import MAX_RESUME_MB, ResumeError, improvement_suggestions, read_document, relevant_projects
from src.skill_gap import PREFERRED_WEIGHT, REQUIRED_WEIGHT, match_description
from src.utils import SAMPLE
from views import common

state = st.session_state
common.page_header("Read a job description before you apply",
                   "Paste a vacancy to separate what is required from what is a plus, then compare it with your own skills.")


def use_sample() -> None:
    state["jd_text"] = (SAMPLE / "sample_job_description.txt").read_text(encoding="utf-8")


text_column, file_column = st.columns([3, 1], gap="large")
with file_column:
    file = st.file_uploader("Or upload it (PDF, DOCX, TXT)", type=["pdf", "docx", "txt"], key=f"jd_file_{state['upload_round']}", max_upload_size=MAX_RESUME_MB)
    if file and state.get("jd_file_id") != file.file_id:
        state["jd_file_id"] = file.file_id
        try:
            state["jd_text"] = read_document(file.getvalue(), file.name)[:30_000]
        except ResumeError as error:
            st.error(str(error))
    st.button("Use a sample description", on_click=use_sample)
with text_column:
    st.text_area("Job description", height=260, max_chars=30_000, placeholder="Paste the full text of the vacancy here", **common.keep("jd_text"))
    st.button("Analyse", type="primary")

if not state["jd_text"].strip():
    st.info("Paste or upload a description, or use the sample, to see the breakdown.")
    st.stop()
try:
    job = parse_job_description(state["jd_text"])
except JobDescriptionError as error:
    st.warning(str(error))
    st.stop()

st.header(common.text(job.title), anchor=False)
facts = st.columns(3)
facts[0].markdown(f"**Closest role**  \n{job.role if job.role != 'Other' else 'Not recognised'}")
facts[1].markdown(f"**Experience**  \n{job.experience}")
facts[2].markdown(f"**Certifications named**  \n{', '.join(job.certifications) or 'None'}")
if job.role_source == "description" and job.role_candidates:
    guesses = ", ".join(f"{r} ({p:.0%})" for r, p in job.role_candidates)
    common.note(f"The title did not settle the role, so a trained text classifier read the description. Its estimates: {guesses}.")

technical, soft = set(job.skills(professional=False)), job.skills(professional=True)
required, preferred = st.columns(2, gap="large")
with required:
    st.subheader("Required technical skills", anchor=False)
    common.tags([s for s in job.required if s in technical], empty="None from the skill catalogue were found.")
with preferred:
    st.subheader("Preferred technical skills", anchor=False)
    common.tags([s for s in job.preferred if s in technical], empty="Nothing was worded as a plus.")
if soft:
    st.markdown("**Professional skills:** " + ", ".join(soft))
if job.tools:
    st.markdown("**Tools and technologies among them:** " + ", ".join(job.tools))
duties, education = st.columns([3, 2], gap="large")
with duties:
    st.subheader("Responsibilities", anchor=False)
    st.markdown("\n".join(f"- {common.text(d)}" for d in job.responsibilities) or "No duty statements were recognised.")
with education:
    st.subheader("Education", anchor=False)
    st.markdown("\n".join(f"- {common.text(e)}" for e in job.education) or "No degree requirement was found.")
with st.expander("The text behind each skill"):
    st.dataframe([{"Skill": m.skill, "Read as": m.status.title(), "Text": m.evidence} for m in job.matches], hide_index=True, width="stretch")

st.header("How you compare", anchor=False)
common.skills_input()
if not state["skills"]:
    st.info("Add your skills to compare them with this vacancy, or upload a resume on the My profile page.")
    st.stop()
result = match_description(job.required, job.preferred, state["skills"])
if result["score"] is None:
    st.info("The description names no technical skill from the catalogue, so a match cannot be calculated.")
    st.stop()
common.score_block(result["score"], "of the technical skills in this description are covered")
have, missing = st.columns(2, gap="large")
with have:
    st.markdown("**You have**")
    common.tags([*result["required_have"], *result["preferred_have"]], "have", "None of the listed skills yet.")
    if result["implied"]:
        st.markdown("Credited through another skill: " + ", ".join(f"{s} (from {src})" for s, src in result["implied"].items()))
with missing:
    st.markdown("**Required and missing**")
    common.tags(result["required_missing"], "gap", "Nothing.")
    if result["preferred_missing"]:
        st.markdown("Preferred and missing: " + ", ".join(result["preferred_missing"]))
if result["professional_missing"]:
    st.markdown("Professional skills named here but not in your list: " + ", ".join(result["professional_missing"]))
with st.expander("How this score is calculated"):
    parts = [f"{name} {value:.0%}" for name, value in (("required skills found", result["required_coverage"]),
                                                       ("preferred skills found", result["preferred_coverage"])) if value is not None]
    st.markdown(f"""Score = {REQUIRED_WEIGHT:.0%} x required skills found + {PREFERRED_WEIGHT:.0%} x preferred skills found.
If only one kind is listed, it carries the whole score. Every skill in a group counts equally. Yours: {", ".join(parts)}.

The weights are a design choice, not an industry standard, and the score does not predict whether you will be shortlisted.""")

resume = state["resume"]
if resume is None:
    st.markdown("Upload a resume on the My profile page to see which of its lines fit this vacancy.")
else:
    projects = relevant_projects(resume, [*job.required, *job.preferred])
    if projects:
        st.subheader("Resume lines worth putting forward", anchor=False)
        st.markdown("\n".join(f"- {common.text(p['text'])} ({', '.join(p['skills'])})" for p in projects))
    st.subheader("Before you send this resume", anchor=False)
    st.markdown("\n".join(f"- {tip}" for tip in improvement_suggestions(resume, result["required_missing"])))
