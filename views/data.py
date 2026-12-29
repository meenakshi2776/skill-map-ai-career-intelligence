"""Dataset management, sources, methods, evaluation results and privacy."""

import json

import streamlit as st

from src import data_loader, visualizations as viz
from src.data_loader import MAX_UPLOAD_MB, SOURCES, DatasetError, read_user_jobs
from src.skill_extractor import get_extractor
from src.utils import MODELS, PROCESSED, SAMPLE, load_catalogue
from views import common

state = st.session_state
common.page_header("Data and methods", "Where the figures come from, how to use your own listings, and how well each method performed when tested.")

st.header("Use your own job listings", anchor=False)
st.markdown(f"Upload a CSV with at least a **title** and a **description** column (up to {MAX_UPLOAD_MB} MB). These columns are used when present: "
            "company, location, country, experience, employment_type, skills, salary_min, salary_max, currency, date_posted, source.")


def load(data: bytes, name: str) -> None:
    try:
        with st.spinner("Cleaning listings and extracting skills"):
            state["user_jobs"], state["user_report"] = read_user_jobs(data, name)
        state["dataset"] = common.UPLOADED
    except DatasetError as error:
        st.error(str(error))


def remove_listings() -> None:
    state["user_jobs"], state["user_report"], state["dataset"] = None, None, common.BUNDLED
    state["upload_round"] += 1


sample = (SAMPLE / "synthetic_job_listings.csv").read_bytes()
file = st.file_uploader("Job listings (CSV)", type=["csv"], key=f"jobs_file_{state['upload_round']}", max_upload_size=MAX_UPLOAD_MB)
if file and state.get("jobs_file_id") != file.file_id:
    state["jobs_file_id"] = file.file_id
    load(file.getvalue(), file.name)
with st.container(horizontal=True):
    if st.button("Try 12 synthetic listings", help="Made-up rows that show how uploads behave. They are not real vacancies."):
        load(sample, "synthetic_job_listings.csv")
    st.download_button("Download them as a template", sample, "synthetic_job_listings.csv", "text/csv")
if state["user_jobs"] is not None:
    report = state["user_report"]
    st.success(f"{report['rows_kept']:,} listings are ready. {report['rows_read']:,} rows were read, {report['dropped_incomplete']:,} lacked a title or "
               f"description and {report['dropped_duplicates']:,} were duplicates.")
    st.radio("Postings used across the app", [common.BUNDLED, common.UPLOADED, common.COMBINED], horizontal=True, **common.keep("dataset"))
    st.dataframe(state["user_jobs"][["title", "role", "location", "experience_level", "required_skills", "preferred_skills"]].head(100),
                 hide_index=True, width="stretch")
    st.button("Remove my listings", on_click=remove_listings)

st.header("Sources", anchor=False)
build = json.loads((PROCESSED / "build_report.json").read_text())
for key, (name, source) in zip(("dice", "naukri"), SOURCES.items()):
    n = build[key]
    st.markdown(f"**{name}**: {source['description']}. Licence: {source['licence']}. {source['period']} [Dataset page]({source['url']})  \n"
                f"{n['raw_rows']:,} raw rows, {n['in_scope']:,} in scope, {n['duplicates']:,} duplicates removed, "
                f"**{n['kept']:,} used**. {n['with_salary']:,} state a usable annual salary.")
latest = data_loader.load_postings_index()["date"].max()
st.markdown(f"""
**O*NET 30.3 Database**: technology skills flagged as in demand, and occupation descriptions. U.S. Department of Labor, Employment and Training
Administration. CC BY 4.0. [Licence page](https://www.onetcenter.org/license_db.html)

**Indeed Hiring Lab Job Postings Index**: technology sectors in six countries, last observation {latest:%d %B %Y}. CC BY 4.0.
[Repository](https://github.com/hiring-lab/job_postings_tracker)
""")
common.note("The bundled postings are historical and are not live vacancies. The Naukri data may be used for non-commercial purposes only.")

st.header("Methods", anchor=False)
matcher = "spaCy phrase matching" if get_extractor().engine == "spacy" else "Phrase matching (built-in equivalent of the spaCy matcher)"
st.markdown(f"""
| Component | Kind | How it works |
|---|---|---|
| Skill extraction | Rule-based NLP, not trained | {matcher} against {len(load_catalogue())} skills, with context rules for names such as R, C and Go |
| Required or preferred | Rule-based | Wording such as "is a plus" and headings such as "Nice to have" |
| Job title to role | Rule-based | Ordered keyword rules |
| Description to role | Trained model | TF-IDF features and logistic regression, used when a title does not settle the role |
| Career recommendations | Statistical | Cosine similarity between your skills and each role's average, weighted by inverse document frequency |
| Match scores | Formula | Weighted coverage, explained beside every score |
| Skill map | Unsupervised learning | Co-occurrence (PPMI), a t-SNE layout and clustering |
| Roadmap order | Rule-based | Demand, O*NET flags and prerequisites |
""")

metrics = json.loads((MODELS / "metrics.json").read_text())
st.header("Test results", anchor=False)
extraction, classifier, ranking = metrics["skill_extraction"]["heldout"], metrics["role_classifier"], metrics["career_recommender"]
st.table([
    {"Component": "Skill extraction", "Result": f"Precision {extraction['precision']:.2f}, recall {extraction['recall']:.2f}, F1 {extraction['f1']:.2f}",
     "Tested on": f"{extraction['excerpts']} held-out excerpts with {extraction['annotated_skills']} annotated skills"},
    {"Component": "Role classifier", "Result": f"Macro F1 {classifier['macro_f1']:.2f}, accuracy {classifier['accuracy']:.2f}, top-3 {classifier['top_3_accuracy']:.2f}",
     "Tested on": f"{classifier['test_postings']:,} postings from employers not in training. Always guessing the largest role: macro F1 {classifier['baseline_macro_f1']:.2f}"},
    {"Component": "Career recommendations", "Result": f"Right role first {ranking['hit_at_1']:.0%}, in the top 3 {ranking['hit_at_3']:.0%}, MRR {ranking['mrr']:.2f}",
     "Tested on": f"{ranking['cases']:,} held-out postings. Ranking by role size: {ranking['baseline_most_common_role']['hit_at_3']:.0%} in the top 3"},
])
st.markdown(f"""
- The extractor is careful rather than complete: it is usually right when it names a skill, but it misses some. Counting skills outside the catalogue too,
  it found {extraction['recall_all_skills']:.0%} of what was annotated. The annotated set is small and had one AI-assisted annotation pass.
- Role labels come from job titles, so the classifier scores measure agreement with those rules, not with a human judge.
- Recommendations were tested by hiding a posting's title and ranking roles from its skills. That is easier than advising a person.
""")
with st.expander("Role classifier: confusion matrix and scores by role"):
    common.chart(viz.confusion(**classifier["confusion_matrix"]), "confusion")
    st.dataframe([{"Role": r, "Precision": s["precision"], "Recall": s["recall"], "F1": s["f1"], "Test postings": s["test_postings"]}
                  for r, s in classifier["per_role"].items()], hide_index=True, width="stretch")

st.header("Privacy", anchor=False)
st.markdown("""
- Resumes, descriptions and listings you add are held in the server's memory for your session. The app does not write them to disk or a database, and
  does not send them to any other service.
- They disappear when the session ends. **Clear my data** removes them at once.
- There are no accounts, and progress is not stored unless you download it.
- The hosting provider may keep ordinary request logs. Leave out ID numbers and other details a resume does not need.
""")
st.button("Clear my data", on_click=common.clear_personal_data)
