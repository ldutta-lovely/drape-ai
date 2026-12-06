"""Temperature-scaling calibration and reliability evaluation for multi-head fast-pass logits."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from eval.metrics import compute_ece

from train.dataset import IGNORE_INDEX

HEAD_NAMES: tuple[str, ...] = ("garment", "pattern", "formality", "season", "fabric")


@dataclass(frozen=True)
class HeadCalibrationMetrics:
    head_name: str
    temperature: float
    num_samples: int
    nll_before: float
    nll_after: float
    ece_before: float
    ece_after: float
    brier_before: float
    brier_after: float


@dataclass(frozen=True)
class CalibrationReport:
    temperatures: dict[str, float]
    heads: dict[str, HeadCalibrationMetrics]
    method: str = "temperature_scaling_nll"


def _softmax_2d(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def _classification_stats(logits: np.ndarray, targets: np.ndarray) -> tuple[float, float, float]:
    """Return (NLL, ECE, multi-class Brier score) for valid rows."""
    probs = _softmax_2d(logits)
    n = len(targets)
    row_idx = np.arange(n)
    true_probs = np.clip(probs[row_idx, targets], 1e-12, 1.0)
    nll = float(-np.mean(np.log(true_probs)))

    preds = np.argmax(probs, axis=1)
    confs = np.max(probs, axis=1).tolist()
    corr = [bool(p == t) for p, t in zip(preds, targets, strict=True)]
    ece = float(compute_ece(confs, corr)["ece"])

    one_hot = np.zeros_like(probs)
    one_hot[row_idx, targets] = 1.0
    brier = float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))
    return round(nll, 5), round(ece, 4), round(brier, 5)


def _fit_single_head_temperature(
    v_logits: np.ndarray,
    v_targets: np.ndarray,
    *,
    min_temp: float,
    max_temp: float,
    max_iter: int,
) -> float:
    import torch
    import torch.nn.functional as F

    logits_t = torch.from_numpy(v_logits)
    targets_t = torch.from_numpy(v_targets)
    log_temp = torch.nn.Parameter(torch.zeros(1, dtype=torch.float32))
    optimizer = torch.optim.LBFGS([log_temp], lr=0.1, max_iter=max_iter, line_search_fn="strong_wolfe")

    def _closure() -> torch.Tensor:
        optimizer.zero_grad()
        temp = torch.exp(log_temp).clamp(min=min_temp, max=max_temp)
        loss = F.cross_entropy(logits_t / temp, targets_t)
        loss.backward()
        return loss

    optimizer.step(_closure)
    return float(torch.exp(log_temp.detach()).clamp(min=min_temp, max=max_temp).item())


def fit_temperature_scaling(
    logits_by_head: dict[str, np.ndarray],
    targets_by_head: dict[str, np.ndarray],
    *,
    min_temp: float = 0.25,
    max_temp: float = 10.0,
    max_iter: int = 200,
) -> CalibrationReport:
    """Fit per-head scalar temperature T > 0 on validation logits by minimizing NLL."""
    temperatures: dict[str, float] = {}
    head_reports: dict[str, HeadCalibrationMetrics] = {}

    for head in HEAD_NAMES:
        raw_logits = np.asarray(logits_by_head[head], dtype=np.float32)
        raw_targets = np.asarray(targets_by_head[head], dtype=np.int64)
        n_classes = raw_logits.shape[1]
        valid = (raw_targets != IGNORE_INDEX) & (raw_targets >= 0) & (raw_targets < n_classes)

        if int(np.sum(valid)) < 2:
            temperatures[head] = 1.0
            head_reports[head] = HeadCalibrationMetrics(
                head_name=head,
                temperature=1.0,
                num_samples=int(np.sum(valid)),
                nll_before=0.0,
                nll_after=0.0,
                ece_before=0.0,
                ece_after=0.0,
                brier_before=0.0,
                brier_after=0.0,
            )
            continue

        v_logits = raw_logits[valid]
        v_targets = raw_targets[valid]
        nll_before, ece_before, brier_before = _classification_stats(v_logits, v_targets)

        fitted_temp = _fit_single_head_temperature(
            v_logits,
            v_targets,
            min_temp=min_temp,
            max_temp=max_temp,
            max_iter=max_iter,
        )

        # Keep T=1.0 if numerical optimization did not improve NLL.
        scaled_logits = v_logits / fitted_temp
        nll_after, ece_after, brier_after = _classification_stats(scaled_logits, v_targets)
        if nll_after > nll_before + 1e-6:
            fitted_temp = 1.0
            nll_after, ece_after, brier_after = nll_before, ece_before, brier_before

        fitted_temp = round(fitted_temp, 4)
        temperatures[head] = fitted_temp
        head_reports[head] = HeadCalibrationMetrics(
            head_name=head,
            temperature=fitted_temp,
            num_samples=int(np.sum(valid)),
            nll_before=nll_before,
            nll_after=nll_after,
            ece_before=ece_before,
            ece_after=ece_after,
            brier_before=brier_before,
            brier_after=brier_after,
        )

    return CalibrationReport(temperatures=temperatures, heads=head_reports)


def apply_temperatures_to_logits(
    logits_by_head: dict[str, np.ndarray],
    temperatures: dict[str, float] | None,
) -> dict[str, np.ndarray]:
    """Scale each head's logits by 1 / T_head."""
    if not temperatures:
        return {k: np.asarray(v, dtype=np.float32) for k, v in logits_by_head.items()}
    scaled: dict[str, np.ndarray] = {}
    for head, arr in logits_by_head.items():
        temp = max(float(temperatures.get(head, 1.0)), 1e-4)
        scaled[head] = np.asarray(arr, dtype=np.float32) / temp
    return scaled


def save_calibration_report(report: CalibrationReport, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "method": report.method,
        "temperatures": report.temperatures,
        "heads": {name: asdict(metrics) for name, metrics in report.heads.items()},
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def load_calibration_report(calibration_path: Path) -> dict[str, Any]:
    return json.loads(calibration_path.read_text(encoding="utf-8"))
