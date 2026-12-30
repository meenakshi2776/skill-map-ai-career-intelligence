# SkillMap AI – Job Market & Career Intelligence Platform

**Understand the Job Market. Identify Skill Gaps. Build Your Career.**

**Live application: [skill-map-ai-career-intelligence.streamlit.app](https://skill-map-ai-career-intelligence.streamlit.app/)**

Backup copy: [skillmap-ai-czu4.onrender.com](https://skillmap-ai-czu4.onrender.com). It runs on a small free server that sleeps when unused, so its first page can take a minute or more.

![Skill map with the skills from a sample resume](docs/screenshots/overview.png)

## Overview

SkillMap AI reads job postings, works out which skills employers ask for and compares them with yours. It shows what you already cover for a role, what is missing and a sensible order to learn it in.
Every figure states its source, age and sample size.

It is not a chatbot. The results come from 26,483 real postings, documented rules, statistics and one trained classifier.

## Problem statement

Many people who want a technology career do not know which skills are in demand, how roles differ, what they lack or what to learn first. Job adverts hold the answer, but nobody can read thousands of them.

## Objectives

- Turn job descriptions into structured, comparable skill data.
- Show skill gaps with a score that can be explained and checked.
- Give a learning order that respects prerequisites.
- Say plainly what the data can and cannot support.

## Target users

Students, fresh graduates, job seekers, internship applicants, working professionals and career switchers.

## Main features

| Page | What it does |
|---|---|
| Overview | A map of 174 skills, placed by how often employers ask for them together, with your skills and gaps marked |
| Skill demand | Rankings with filters, comparison by role, place and experience, skill combinations, trends |
| My profile | Reads PDF, DOCX and TXT resumes, lets you correct the skills, compares them with a role, suggests document fixes |
| Skill gap | Match score with its calculation, missing skills, learning priorities, downloadable report |
| Job description | Separates required from preferred skills, finds experience, education and duties, compares with your skills |
| Roadmap | Ordered steps for 18 roles and three levels, with reasons, prerequisites, projects and resources; progress can be saved |
| Compare roles | Two to four roles side by side, with observed data kept apart from general guidance |
| Salaries | Pay by role, experience, place and skill, only from postings that state an annual range |
| Data and methods | Your own CSV listings, sources, methods, test results, privacy |

## Screenshots

| | |
|---|---|
| ![Skill gap](docs/screenshots/skill_gap.png) Skill gap | ![Resume](docs/screenshots/resume.png) Resume and skills |
| ![Job description](docs/screenshots/job_description.png) Job description | ![Roadmap](docs/screenshots/roadmap.png) Roadmap |
| ![Skill demand](docs/screenshots/skill_demand.png) Skill demand | ![Compare roles](docs/screenshots/compare_roles.png) Compare roles |
| ![Salaries](docs/screenshots/salaries.png) Salaries | |

The screenshots use the fictional sample resume in `data/sample`.

## Technology stack

Python 3.13, Streamlit, Pandas, NumPy, scikit-learn, SciPy, spaCy, Plotly, PyMuPDF, python-docx, Pytest. Matplotlib is used in the notebooks.

## Architecture

```
app.py                entry point and navigation
views/                one file per page
src/                  cleaning, extraction, analysis, parsers, charts
scripts/              build_dataset.py, train_and_evaluate.py
data/processed        cleaned postings        data/reference   skills, O*NET, Hiring Lab
data/evaluation       annotated excerpts      data/sample      fictional resume, job description, listings
models/               role classifier and metrics
notebooks/            data analysis, NLP development, evaluation
tests/  docs/
```

Details: [docs/architecture.md](docs/architecture.md)

## Dataset sources and licences

| Source | Used for | Period | Licence |
|---|---|---|---|
| [Dice.com jobs](https://www.kaggle.com/datasets/PromptCloudHQ/us-technology-jobs-on-dicecom), PromptCloud | 19,557 US postings | Published 2017 | CC BY-SA 4.0 |
| [Naukri.com jobs](https://www.kaggle.com/datasets/PromptCloudHQ/jobs-on-naukricom), PromptCloud | 6,926 Indian postings | Jan 2015 to Jan 2017 | CC BY-NC-SA 4.0, **non-commercial** |
| [O*NET 30.3](https://www.onetcenter.org/database.html), U.S. Department of Labor | Skills in demand today, occupation descriptions | 2026 | CC BY 4.0 |
| [Job Postings Index](https://github.com/hiring-lab/job_postings_tracker), Indeed Hiring Lab | Technology hiring trend | Feb 2020 to Dec 2026 | CC BY 4.0 |

The postings are historical and are **not live vacancies**. Attribution and licence duties: [docs/data_sources.md](docs/data_sources.md)

## Data preprocessing

Markup and boilerplate removal, duplicate removal, normalisation of roles, places, experience and pay, then skill extraction. Missing values stay marked as not stated. Uploaded files go through the same steps.
Details: [docs/data_processing.md](docs/data_processing.md)

## NLP methodology

| Rule-based | Statistical | Trained |
|---|---|---|
| Skill extraction, required or preferred, resume sections, title to role | Role recommendations (IDF weights and cosine similarity), skill map (PPMI, clustering, t-SNE) | Description to role (TF-IDF and logistic regression) |

Details: [docs/nlp_methodology.md](docs/nlp_methodology.md)

## Skill extraction methodology

spaCy phrase matching against a catalogue of 213 skills and their aliases, with context rules for names such as R, C, Go and Excel. It is not a trained model. A built-in matcher with identical results is used
where spaCy is missing or memory is short. To add a skill, add an entry to `data/reference/skills.json`.

## Skill matching methodology

```
role match = 100 x (0.80 x core coverage + 0.20 x supporting coverage)
job match  = 100 x (0.80 x required skills found + 0.20 x preferred skills found)
```

Coverage is weighted by how often employers ask for each skill. The weights are design choices, not an industry standard, and a score does not predict interviews or offers.
Details: [docs/recommendation_methodology.md](docs/recommendation_methodology.md)

## Model evaluation

| Component | Result | Tested on | Baseline |
|---|---|---|---|
| Skill extraction | Precision 0.97, recall 0.77, F1 0.85 | 30 held-out excerpts, 146 skills | |
| Role classifier | Macro F1 0.76, accuracy 0.81 | 3,080 postings from unseen employers | Macro F1 0.02, accuracy 0.21 |
| Career recommender | Right role first 67%, in the top 3 90% | 2,325 held-out postings | 24% and 42% |

The annotated set is small and had one AI-assisted annotation pass. Classifier labels come from title rules. Details: [docs/model_evaluation.md](docs/model_evaluation.md)

## Installation

```bash
git clone https://github.com/meenakshi2776/skill-map-ai-career-intelligence.git
cd skill-map-ai-career-intelligence
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run locally

```bash
streamlit run app.py
```

The app opens at http://localhost:8501. No keys or downloads are needed. For tests: `pip install -r requirements-dev.txt`, then `pytest`. See [docs/testing.md](docs/testing.md).

## Upload a resume

1. Open **My profile** and upload a PDF, DOCX or TXT file of up to 5 MB, or press **Try a sample resume**.
2. Check the extracted skills. Remove mistakes and add what was missed.
3. Choose a target role there, or open **Skill gap** for the full report.

Scanned, image-only and password-protected files cannot be read.

## Upload job listings

1. Open **Data and methods** and upload a CSV of up to 10 MB and 20,000 rows. `title` and `description` are required.
2. Optional columns: `company`, `location`, `country`, `experience`, `employment_type`, `skills`, `salary_min`, `salary_max`, `currency`, `date_posted`, `source`.
3. Choose whether the app uses your listings, the bundled ones or both.

`data/sample/synthetic_job_listings.csv` is a working template with made-up rows.

## Privacy

Uploads stay in memory for the session. The app does not save them or send them to other services, and **Clear my data** removes them at once. Details: [docs/privacy.md](docs/privacy.md)

## Limitations

- The postings date from 2015 to 2017. O*NET flags show what is in demand today, but the percentages describe that period.
- AI/ML Engineer (82) and Data Scientist (111) rest on few postings.
- The extractor misses skills that are described rather than named, and skills outside the catalogue.
- Few postings state pay: 972 in rupees and 316 in dollars.
- Resume sections are found by their headings, so unusual layouts may be split wrongly.
- English text only.

## Future improvements

- Recent postings from a licensed source or API.
- A larger evaluation set with two human annotators.
- A trained skill recogniser to complement the rules.
- Hindi and other Indian languages.

## Deployment

Deployed on Streamlit Community Cloud, with a second copy on Render. Setup steps: [docs/deployment.md](docs/deployment.md).

## Author

**Meenakshi Singanamala** ([@meenakshi2776](https://github.com/meenakshi2776))
