"""Classification, calibration (ECE), ordinal quality, and outfit-ranker evaluation metrics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def compute_classification_metrics(y_true: list[str], y_pred: list[str]) -> dict[str, Any]:
    if not y_true:
        return {"accuracy": 0.0, "macro_f1": 0.0, "total": 0, "per_class": {}}

    labels = sorted(set(y_true) | set(y_pred))
    correct = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == p)
    accuracy = round(correct / len(y_true), 4)

    per_class: dict[str, dict[str, float | int]] = {}
    f1s: list[float] = []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p != label)
        support = sum(1 for t in y_true if t == label)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        if support > 0:
            f1s.append(f1)

        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }

    macro_f1 = round(sum(f1s) / len(f1s), 4) if f1s else 0.0
    return {
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "total": len(y_true),
        "per_class": per_class,
    }


def compute_ece(confidences: list[float], correctness: list[bool], n_bins: int = 10) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE) and reliability bins."""
    if not confidences:
        return {"ece": 0.0, "n_bins": n_bins, "bins": []}

    conf_arr = np.asarray(confidences, dtype=np.float64)
    corr_arr = np.asarray([1.0 if c else 0.0 for c in correctness], dtype=np.float64)
    n = len(conf_arr)

    bins: list[dict[str, Any]] = []
    ece = 0.0
    edges = np.linspace(0.0, 1.0, n_bins + 1)

    for idx in range(n_bins):
        low, high = float(edges[idx]), float(edges[idx + 1])
        if idx == n_bins - 1:
            mask = (conf_arr >= low) & (conf_arr <= high)
        else:
            mask = (conf_arr >= low) & (conf_arr < high)

        count = int(np.sum(mask))
        if count == 0:
            bins.append({"range": [round(low, 2), round(high, 2)], "count": 0, "avg_conf": None, "accuracy": None, "gap": None})
            continue

        avg_conf = float(np.mean(conf_arr[mask]))
        acc = float(np.mean(corr_arr[mask]))
        gap = abs(avg_conf - acc)
        ece += (count / n) * gap
        bins.append(
            {
                "range": [round(low, 2), round(high, 2)],
                "count": count,
                "avg_conf": round(avg_conf, 4),
                "accuracy": round(acc, 4),
                "gap": round(gap, 4),
            }
        )

    return {"ece": round(float(ece), 4), "n_bins": n_bins, "bins": bins}


def compute_quality_metrics(y_true: list[float], y_pred: list[float]) -> dict[str, Any]:
    if not y_true:
        return {"mae": 0.0, "rmse": 0.0, "within_half_point_rate": 0.0, "pearson_r": 0.0, "count": 0}

    t = np.asarray(y_true, dtype=np.float64)
    p = np.asarray(y_pred, dtype=np.float64)
    diffs = np.abs(t - p)
    mae = float(np.mean(diffs))
    rmse = float(np.sqrt(np.mean((t - p) ** 2)))
    within_half = float(np.mean(diffs <= 0.5))

    if len(t) >= 2 and np.std(t) > 1e-9 and np.std(p) > 1e-9:
        pearson = float(np.corrcoef(t, p)[0, 1])
        if math.isnan(pearson):
            pearson = 0.0
    else:
        pearson = 0.0

    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "within_half_point_rate": round(within_half, 4),
        "pearson_r": round(pearson, 4),
        "count": len(y_true),
    }


def _compute_roc_auc(y_true_bin: list[int], scores: list[float]) -> float:
    positives = [s for y, s in zip(y_true_bin, scores, strict=True) if y == 1]
    negatives = [s for y, s in zip(y_true_bin, scores, strict=True) if y == 0]
    if not positives or not negatives:
        return 0.5
    wins = 0.0
    total = len(positives) * len(negatives)
    for pos in positives:
        for neg in negatives:
            if pos > neg:
                wins += 1.0
            elif pos == neg:
                wins += 0.5
    return round(wins / total, 4)


def compute_outfit_ranker_metrics(
    y_true_bin: list[int],
    scores: list[float],
    threshold: float = 0.78,
) -> dict[str, Any]:
    if not y_true_bin:
        return {"agreement_accuracy": 0.0, "f1_good": 0.0, "roc_auc": 0.5, "total": 0}

    preds = [1 if s >= threshold else 0 for s in scores]
    agree = sum(1 for t, p in zip(y_true_bin, preds, strict=True) if t == p)
    tp = sum(1 for t, p in zip(y_true_bin, preds, strict=True) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true_bin, preds, strict=True) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(y_true_bin, preds, strict=True) if t == 1 and p == 0)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    pos_scores = [s for y, s in zip(y_true_bin, scores, strict=True) if y == 1]
    neg_scores = [s for y, s in zip(y_true_bin, scores, strict=True) if y == 0]
    mean_good = round(sum(pos_scores) / len(pos_scores), 4) if pos_scores else 0.0
    mean_bad = round(sum(neg_scores) / len(neg_scores), 4) if neg_scores else 0.0

    return {
        "threshold": round(float(threshold), 4),
        "agreement_accuracy": round(agree / len(y_true_bin), 4),
        "precision_good": round(precision, 4),
        "recall_good": round(recall, 4),
        "f1_good": round(f1, 4),
        "roc_auc": _compute_roc_auc(y_true_bin, scores),
        "mean_good_score": mean_good,
        "mean_bad_score": mean_bad,
        "score_separation": round(mean_good - mean_bad, 4),
        "total": len(y_true_bin),
    }


def select_threshold_on_tune(y_true_bin: list[int], scores: list[float]) -> float:
    """Choose classification threshold strictly from tune labels & scores.

    Evaluates midpoints between adjacent sorted tune scores and picks the cutoff
    that maximizes (agreement_accuracy, f1_good), preferring the center of any
    maximally-scoring plateau so margin between good and bad classes is balanced.
    """
    if not y_true_bin or len(y_true_bin) != len(scores):
        raise ValueError("Tune labels and scores must be non-empty and equal length.")

    unique_sorted = sorted(set(float(s) for s in scores))
    if len(unique_sorted) == 1:
        return round(unique_sorted[0], 4)

    candidates: list[float] = [max(0.0, unique_sorted[0] - 0.01)]
    for i in range(len(unique_sorted) - 1):
        candidates.append((unique_sorted[i] + unique_sorted[i + 1]) / 2.0)
    candidates.append(min(1.0, unique_sorted[-1] + 0.01))

    scored: list[tuple[float, float, float]] = []
    for cand in candidates:
        metrics = compute_outfit_ranker_metrics(y_true_bin, scores, threshold=cand)
        scored.append((float(metrics["agreement_accuracy"]), float(metrics["f1_good"]), cand))

    best_acc = max(item[0] for item in scored)
    top_acc = [item for item in scored if item[0] == best_acc]
    best_f1 = max(item[1] for item in top_acc)
    top_thresholds = [item[2] for item in top_acc if item[1] == best_f1]
    # Midpoint of optimal plateau maximizes margin robustness.
    chosen = (min(top_thresholds) + max(top_thresholds)) / 2.0
    return round(float(chosen), 4)
