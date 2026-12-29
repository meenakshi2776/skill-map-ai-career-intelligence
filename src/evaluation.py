"""Metrics for skill extraction and role ranking."""

from __future__ import annotations

import json
from pathlib import Path

from .skill_extractor import SkillExtractor


def precision_recall_f1(true_positive: int, false_positive: int, false_negative: int) -> dict[str, float]:
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def evaluate_extraction(path: Path, extractor: SkillExtractor) -> dict:
    """Micro-averaged scores against annotated posting excerpts.

    ``recall_all_skills`` also counts annotated skills that the catalogue does not contain, so it shows
    what a user would really miss.
    """
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    tp = fp = fn = outside = status_right = 0
    errors = []
    for record in records:
        gold = {s["skill"]: s["status"] for s in record["skills"]}
        found = {m.skill: m.status for m in extractor.extract(record["text"])}
        hits = gold.keys() & found.keys()
        tp, fp, fn = tp + len(hits), fp + len(found.keys() - gold.keys()), fn + len(gold.keys() - found.keys())
        outside += len(record["outside_catalogue"])
        status_right += sum(gold[s] == found[s] for s in hits)
        if gold.keys() != found.keys():
            errors.append({"job_id": record["job_id"], "missed": sorted(gold.keys() - found.keys()),
                           "extra": sorted(found.keys() - gold.keys())})
    return {
        "excerpts": len(records), "annotated_skills": tp + fn, "outside_catalogue": outside,
        **precision_recall_f1(tp, fp, fn),
        "recall_all_skills": round(tp / (tp + fn + outside), 4) if tp + fn + outside else 0.0,
        "required_or_preferred_accuracy": round(status_right / tp, 4) if tp else 0.0,
        "true_positives": tp, "false_positives": fp, "false_negatives": fn, "errors": errors,
    }


def ranking_metrics(ranks: list[int | None]) -> dict[str, float]:
    """Hit rate at 1, 3 and 5 and mean reciprocal rank. ``None`` means the true role was not ranked."""
    n = max(len(ranks), 1)
    return {
        **{f"hit_at_{k}": round(sum(1 for r in ranks if r and r <= k) / n, 4) for k in (1, 3, 5)},
        "mrr": round(sum(1 / r for r in ranks if r) / n, 4),
        "cases": len(ranks),
    }
