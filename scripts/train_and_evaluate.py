"""Train the role classifier and evaluate every NLP and ML component.

Usage:
    python scripts/build_dataset.py --raw RAW --with-text full.parquet
    python scripts/train_and_evaluate.py --text full.parquet

Results are written to models/metrics.json, which the app and the documentation read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    accuracy_score, adjusted_rand_score, classification_report, confusion_matrix, f1_score, normalized_mutual_info_score,
)
from sklearn.model_selection import GroupShuffleSplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import role_classifier as rc  # noqa: E402
from src.career_recommender import CareerRecommender  # noqa: E402
from src.evaluation import evaluate_extraction, ranking_metrics  # noqa: E402
from src.skill_demand import skill_sets  # noqa: E402
from src.skill_extractor import SkillExtractor  # noqa: E402
from src.utils import DATA, MODELS, PLANNING_ROLES, is_professional  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--text", type=Path, required=True)
    jobs = pd.read_parquet(parser.parse_args().text)
    table = rc.training_frame(jobs).reset_index(drop=True)
    # Splitting by company keeps near-identical adverts from one employer on one side.
    train_index, test_index = next(GroupShuffleSplit(1, test_size=0.2, random_state=rc.SEED).split(
        table, groups=table["group"]))
    train, test = table.iloc[train_index], table.iloc[test_index]
    metrics: dict = {}

    pipeline = rc.build_pipeline().fit(train["text"], train["role"])
    predicted = pipeline.predict(test["text"])
    probabilities = pipeline.predict_proba(test["text"])
    ranks = [list(pipeline.classes_[row.argsort()[::-1]]).index(role) + 1 for row, role in zip(probabilities, test["role"])]
    baseline = DummyClassifier(strategy="most_frequent").fit(train["text"], train["role"]).predict(test["text"])
    labels = [r for r in PLANNING_ROLES if r in set(test["role"])]
    report = classification_report(test["role"], predicted, labels=labels, output_dict=True, zero_division=0)
    metrics["role_classifier"] = {
        "algorithm": "TF-IDF (1-2 grams) + multinomial logistic regression",
        "labels": "weak labels from job-title rules",
        "train_postings": len(train), "test_postings": len(test), "split": "80/20 grouped by company",
        "accuracy": round(accuracy_score(test["role"], predicted), 4),
        "macro_precision": round(report["macro avg"]["precision"], 4),
        "macro_recall": round(report["macro avg"]["recall"], 4),
        "macro_f1": round(report["macro avg"]["f1-score"], 4),
        "weighted_f1": round(report["weighted avg"]["f1-score"], 4),
        "top_3_accuracy": ranking_metrics(ranks)["hit_at_3"],
        "baseline_accuracy": round(accuracy_score(test["role"], baseline), 4),
        "baseline_macro_f1": round(f1_score(test["role"], baseline, average="macro", zero_division=0), 4),
        "per_role": {r: {"precision": round(report[r]["precision"], 3), "recall": round(report[r]["recall"], 3),
                         "f1": round(report[r]["f1-score"], 3), "test_postings": int(report[r]["support"])} for r in labels},
        "confusion_matrix": {"labels": labels, "rows": confusion_matrix(test["role"], predicted, labels=labels).tolist()},
    }
    print({k: v for k, v in metrics["role_classifier"].items() if k not in ("per_role", "confusion_matrix")}, flush=True)

    # Recommender: fit on training companies, then rank roles for unseen postings from their skills alone.
    recommender = CareerRecommender(train)
    ranks, cases = [], []
    for role, skills in zip(test["role"], skill_sets(test)):
        technical = [s for s in skills if not is_professional(s)]
        if len(technical) >= 4 and role in recommender.roles:
            order = recommender.recommend(technical, top=len(recommender.roles), expand=False)["role"].tolist()
            cases.append(role)
            ranks.append(order.index(role) + 1 if role in order else None)
    popular = [r for r in train["role"].value_counts().index if r in recommender.roles]
    metrics["career_recommender"] = {
        "algorithm": "IDF-weighted skill vectors, cosine similarity to role centroids",
        "task": "rank roles from the skills of a held-out posting (4 or more technical skills)",
        **ranking_metrics(ranks),
        "baseline_most_common_role": ranking_metrics([popular.index(r) + 1 for r in cases]),
    }
    print(metrics["career_recommender"], flush=True)

    # Could unsupervised clusters replace the title rules? Measured here, not used in the app.
    clusters = KMeans(len(PLANNING_ROLES), n_init=5, random_state=rc.SEED).fit_predict(
        pipeline["tfidf"].transform(table["text"]))
    metrics["role_clustering_experiment"] = {
        "algorithm": "k-means on TF-IDF vectors, k = number of roles",
        "adjusted_rand_index": round(adjusted_rand_score(table["role"], clusters), 4),
        "normalised_mutual_information": round(normalized_mutual_info_score(table["role"], clusters), 4),
        "used_in_app": False,
    }
    print(metrics["role_clustering_experiment"], flush=True)

    extractor = SkillExtractor()
    metrics["skill_extraction"] = {
        "algorithm": "rule-based phrase matching with context rules (not trained)",
        "heldout": evaluate_extraction(DATA / "evaluation" / "skills_heldout.json", extractor),
        "development": evaluate_extraction(DATA / "evaluation" / "skills_development.json", extractor),
    }
    for split in ("heldout", "development"):
        metrics["skill_extraction"][split].pop("errors")
    MODELS.mkdir(exist_ok=True)
    (MODELS / "metrics.json").write_text(json.dumps(metrics, indent=1))
    # The shipped model is the evaluated one, so the published scores describe what users get.
    rc.save(pipeline)


if __name__ == "__main__":
    main()
