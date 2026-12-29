"""Trained text classifier that predicts a role from a job description.

Labels are weak: they come from keyword rules on job titles (``data_cleaning.assign_role``), not from human
annotation. The title is removed from the training text, so the model has to rely on the description.
"""

from __future__ import annotations

import re
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from .utils import MODELS, PLANNING_ROLES

MODEL_PATH = MODELS / "role_classifier.joblib"
SEED = 42


def training_text(title: str, description: str) -> str:
    """Description with the literal job title removed."""
    title = str(title or "").strip()
    text = str(description or "")
    return re.sub(re.escape(title), " ", text, flags=re.I) if len(title) > 3 else text


def build_pipeline(max_features: int = 12_000) -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, stop_words="english", ngram_range=(1, 2), min_df=5, max_df=0.6,
                                  max_features=max_features, sublinear_tf=True, dtype=np.float32,
                                  token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z+#.]*[a-zA-Z+#]\b")),
        ("model", LogisticRegression(C=4.0, class_weight="balanced", max_iter=1000, random_state=SEED)),
    ])


def training_frame(jobs: pd.DataFrame) -> pd.DataFrame:
    """Planning-role postings with enough text to learn from."""
    table = jobs[jobs["role"].isin(PLANNING_ROLES) & (jobs["description"].str.len() >= 200)]
    text = [training_text(t, d) for t, d in zip(table["title"], table["description"])]
    return table.assign(text=text, group=table["company"].fillna("unknown").str.lower().str.strip())


def save(pipeline: Pipeline) -> None:
    pipeline["model"].coef_ = pipeline["model"].coef_.astype(np.float32)
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(pipeline, MODEL_PATH, compress=3)


@lru_cache(maxsize=1)
def load() -> Pipeline | None:
    """Return the saved model, or None if it is missing or was saved by an incompatible version."""
    try:
        return joblib.load(MODEL_PATH)
    except (FileNotFoundError, AttributeError, ModuleNotFoundError, ValueError, KeyError):
        return None


def predict_roles(text: str, top: int = 3) -> list[tuple[str, float]]:
    """Most likely roles with model probabilities. Empty when the text is too short or no model is available."""
    model = load()
    if model is None or len(str(text or "").split()) < 25:
        return []
    probabilities = model.predict_proba([str(text)])[0]
    order = np.argsort(-probabilities)[:top]
    return [(str(model.classes_[i]), float(probabilities[i])) for i in order]
