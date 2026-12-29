# Architecture

SkillMap AI is a Streamlit application with a separate offline pipeline. The app never downloads data or trains models.

```mermaid
flowchart LR
  subgraph Offline
    R[Raw public files] --> B[scripts/build_dataset.py]
    B --> P[data/processed and data/reference]
    B --> T[scripts/train_and_evaluate.py]
    T --> M[models/role_classifier.joblib and metrics.json]
  end
  subgraph App
    P --> L[data_loader]
    U[Resume, job description or CSV] --> X[resume_parser, job_description_parser, data_loader]
    X --> E[skill_extractor]
    L --> A[Analysis modules]
    E --> A
    M --> X
    A --> V[visualizations] --> W[views/*.py pages]
  end
```

| Module | Responsibility |
|---|---|
| `src/utils.py` | Paths, role lists, the skill catalogue and implied skills |
| `src/data_cleaning.py` | Text cleaning, title rules, experience, pay, location and degree parsing, duplicate removal |
| `src/data_loader.py` | Bundled data and validation of uploaded CSV files |
| `src/skill_extractor.py` | Phrase matching, context rules, required or preferred status |
| `src/job_analyser.py` | Filters and summary counts |
| `src/skill_demand.py` | Demand, combinations, trends, newer skills, skill map |
| `src/skill_gap.py` | Role profiles and match scores |
| `src/career_recommender.py` | Role ranking and similar postings |
| `src/roadmap_generator.py` | Ordered learning plans |
| `src/role_comparison.py`, `src/salary_analysis.py` | Role and pay comparisons |
| `src/resume_parser.py`, `src/job_description_parser.py` | Document reading |
| `src/role_classifier.py`, `src/evaluation.py` | Trained classifier and metrics |
| `src/visualizations.py` | All Plotly figures |
| `views/` | One file per page. `views/common.py` holds session state and shared elements |

Design decisions:

- **State.** Streamlit drops widget values when a page is left. `views/common.keep` stores each value under its own key, so skills, role and progress survive navigation.
- **Caching.** Only results from bundled data are cached between users. Anything computed from an upload stays in the session that uploaded it.
- **Memory.** The app peaked at about 375 MB in a local walk through every page with the built-in matcher, and about 440 MB with spaCy.
- **No database.** Nothing has to persist on the server, so SQLite was not needed.
