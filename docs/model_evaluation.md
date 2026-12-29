# Model evaluation

All figures are written to `models/metrics.json` by `scripts/train_and_evaluate.py`. A test fails if the published extraction scores no longer match the code.

## Skill extraction

| | Development | Held out |
|---|---|---|
| Excerpts | 37 | 30 |
| Annotated skills in the catalogue | 175 | 146 |
| Precision | 0.95 | **0.97** |
| Recall | 0.91 | **0.77** |
| F1 | 0.93 | **0.85** |
| Recall including skills outside the catalogue | 0.82 | 0.67 |
| Required or preferred correct | 0.90 | 0.91 |

How the sets were made:

- Excerpts of up to 650 characters were drawn at random from the cleaned postings.
- The first run on the development set gave precision 0.95, recall 0.82 and F1 0.88. General fixes followed: restoring lost line breaks and adding aliases.
- The held-out excerpts were annotated before those fixes and were not used to tune the extractor. Two later bug fixes (headings on the next line, "react to") did not change the scores.
- Annotation was a single, AI-assisted pass without a second annotator. Treat the scores as indicative. A larger set with two human annotators would be better.

Most misses are skills described rather than named, such as "work with cross-functionality teams".

## Role classifier

16,306 postings, split 80/20 by employer so that near-identical adverts do not fall on both sides.

| | Model | Always the largest role |
|---|---|---|
| Accuracy | **0.81** | 0.21 |
| Macro precision | 0.77 | |
| Macro recall | 0.76 | |
| Macro F1 | **0.76** | 0.02 |
| Right role in the top 3 | 0.95 | |

Strong: Mobile Developer (F1 0.92), Cybersecurity Analyst (0.90). Weak: Data Scientist (0.52 on 19 test postings) and Full Stack Developer (0.59), which overlaps with its neighbours.
The full confusion matrix is in the app and in `notebooks/model_evaluation.ipynb`. The labels come from title rules, so these scores measure agreement with those rules.

## Career recommender

For 2,325 held-out postings with at least four technical skills, the title was hidden and roles were ranked from the skills.

| | Recommender | Ranking by role size |
|---|---|---|
| Right role first | **67%** | 24% |
| In the top 3 | **90%** | 42% |
| In the top 5 | 96% | 53% |
| Mean reciprocal rank | 0.79 | 0.39 |

Recommending roles to a person is harder than recovering a posting's role, because people's skills are less tidy than job adverts.

## Clustering experiment

K-means on the same TF-IDF vectors agreed poorly with the title-based roles (adjusted Rand index 0.20), so clusters are not used to assign roles.

## Reproduce

```bash
pip install -r requirements-dev.txt
python scripts/build_dataset.py --raw path/to/raw --with-text full.parquet
python scripts/train_and_evaluate.py --text full.parquet
```
