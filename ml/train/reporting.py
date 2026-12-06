"""Held-out evaluation, slice fairness parity checks, and Stage B promotion gating."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from eval.metrics import compute_classification_metrics, compute_ece

from train.calibration import HEAD_NAMES, apply_temperatures_to_logits
from train.dataset import HEAD_TAXONOMIES, IGNORE_INDEX, GarmentSample

SLICE_DIMENSIONS: tuple[str, ...] = (
    "cultural_category",
    "lighting_condition",
    "garment_region",
    "monk_skin_tone_bin",
    "background_type",
)


@dataclass(frozen=True)
class PromotionGateConfig:
    min_garment_accuracy: float = 0.70
    min_fabric_accuracy: float = 0.60
    min_garment_macro_f1: float = 0.60
    max_garment_ece: float = 0.12
    max_fabric_ece: float = 0.15
    max_slice_accuracy_gap: float = 0.20
    min_slice_support: int = 3
    baseline_garment_accuracy: float | None = None
    baseline_fabric_accuracy: float | None = None
    min_improvement_over_baseline: float = 0.05


@dataclass(frozen=True)
class PromotionGateResult:
    passed: bool
    checks: list[dict[str, Any]]
    failures: list[str]


def _softmax_2d(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def evaluate_model_on_samples(
    logits_by_head: dict[str, np.ndarray],
    samples: list[GarmentSample],
    *,
    temperatures: dict[str, float] | None = None,
    min_slice_support: int = 3,
) -> dict[str, Any]:
    """Compute per-head classification/ECE metrics and slice fairness breakdown on samples."""
    scaled = apply_temperatures_to_logits(logits_by_head, temperatures)
    n = len(samples)

    head_reports: dict[str, Any] = {}
    per_sample_correct: dict[str, list[bool | None]] = {}

    for head in HEAD_NAMES:
        labels_tuple = HEAD_TAXONOMIES[head]
        probs = _softmax_2d(scaled[head])
        pred_indices = np.argmax(probs, axis=1)
        confs = np.max(probs, axis=1)

        y_true: list[str] = []
        y_pred: list[str] = []
        y_conf: list[float] = []
        y_corr: list[bool] = []
        row_flags: list[bool | None] = []

        for idx, sample in enumerate(samples):
            t_idx = sample.targets.get(head, IGNORE_INDEX)
            if t_idx == IGNORE_INDEX or not (0 <= t_idx < len(labels_tuple)):
                row_flags.append(None)
                continue
            p_idx = int(pred_indices[idx])
            gt_label = labels_tuple[t_idx]
            pred_label = labels_tuple[p_idx]
            ok = gt_label == pred_label
            y_true.append(gt_label)
            y_pred.append(pred_label)
            y_conf.append(float(confs[idx]))
            y_corr.append(ok)
            row_flags.append(ok)

        per_sample_correct[head] = row_flags
        head_reports[head] = {
            **compute_classification_metrics(y_true, y_pred),
            "calibration": compute_ece(y_conf, y_corr),
        }

    slices_out: dict[str, Any] = {}
    worst_gap = 0.0
    worst_gap_dim: str | None = None

    for dim in SLICE_DIMENSIONS:
        grouped: dict[str, list[int]] = defaultdict(list)
        for idx, sample in enumerate(samples):
            grouped[sample.slices.get(dim, "unknown")].append(idx)

        dim_stats: dict[str, dict[str, Any]] = {}
        eligible_accs: list[float] = []
        for slice_val, indices in sorted(grouped.items()):
            g_vals = [per_sample_correct["garment"][i] for i in indices if per_sample_correct["garment"][i] is not None]
            f_vals = [per_sample_correct["fabric"][i] for i in indices if per_sample_correct["fabric"][i] is not None]
            g_acc = round(sum(1 for v in g_vals if v) / len(g_vals), 4) if g_vals else None
            f_acc = round(sum(1 for v in f_vals if v) / len(f_vals), 4) if f_vals else None
            dim_stats[slice_val] = {
                "count": len(indices),
                "garment_accuracy": g_acc,
                "fabric_accuracy": f_acc,
            }
            if g_acc is not None and len(g_vals) >= min_slice_support:
                eligible_accs.append(g_acc)

        gap = round(max(eligible_accs) - min(eligible_accs), 4) if len(eligible_accs) >= 2 else 0.0
        if gap > worst_gap:
            worst_gap = gap
            worst_gap_dim = dim
        slices_out[dim] = {
            "groups": dim_stats,
            "eligible_slice_count": len(eligible_accs),
            "garment_accuracy_gap": gap,
        }

    return {
        "evaluated_samples": n,
        "calibrated": bool(temperatures),
        "temperatures": dict(temperatures or {}),
        "heads": head_reports,
        "slices": slices_out,
        "fairness_summary": {
            "min_slice_support": min_slice_support,
            "max_garment_accuracy_gap": worst_gap,
            "worst_gap_dimension": worst_gap_dim,
        },
    }


def check_promotion_gate(
    eval_report: dict[str, Any],
    gate: PromotionGateConfig | None = None,
) -> PromotionGateResult:
    """Verify accuracy, ECE calibration, baseline lift, and slice parity before replacing stubs/VLM."""
    cfg = gate or PromotionGateConfig()
    checks: list[dict[str, Any]] = []
    failures: list[str] = []

    garment = eval_report["heads"]["garment"]
    fabric = eval_report["heads"]["fabric"]

    def _record(name: str, observed: float, threshold: float, op: str) -> None:
        ok = observed >= threshold if op == ">=" else observed <= threshold
        checks.append({"check": name, "observed": observed, "op": op, "threshold": threshold, "passed": ok})
        if not ok:
            failures.append(f"{name}: observed {observed} does not satisfy {op} {threshold}")

    _record("garment_accuracy", float(garment["accuracy"]), cfg.min_garment_accuracy, ">=")
    _record("garment_macro_f1", float(garment["macro_f1"]), cfg.min_garment_macro_f1, ">=")
    _record("garment_ece", float(garment["calibration"]["ece"]), cfg.max_garment_ece, "<=")
    _record("fabric_accuracy", float(fabric["accuracy"]), cfg.min_fabric_accuracy, ">=")
    _record("fabric_ece", float(fabric["calibration"]["ece"]), cfg.max_fabric_ece, "<=")
    _record(
        "max_slice_garment_accuracy_gap",
        float(eval_report["fairness_summary"]["max_garment_accuracy_gap"]),
        cfg.max_slice_accuracy_gap,
        "<=",
    )

    if cfg.baseline_garment_accuracy is not None:
        lift = round(float(garment["accuracy"]) - cfg.baseline_garment_accuracy, 4)
        _record("garment_lift_vs_baseline", lift, cfg.min_improvement_over_baseline, ">=")
    if cfg.baseline_fabric_accuracy is not None:
        lift = round(float(fabric["accuracy"]) - cfg.baseline_fabric_accuracy, 4)
        _record("fabric_lift_vs_baseline", lift, cfg.min_improvement_over_baseline, ">=")

    return PromotionGateResult(passed=not failures, checks=checks, failures=failures)


def promotion_gate_to_dict(result: PromotionGateResult) -> dict[str, Any]:
    return asdict(result)
