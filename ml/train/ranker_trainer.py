"""Trainable pairwise outfit compatibility trainer exporting pure-NumPy JSON weights."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from drape_ml.interfaces import AttributePrediction, ColorPrediction, FabricPrediction
from drape_ml.ranker import (
    FEATURE_NAMES,
    LearnedOutfitCompatibilityRanker,
    extract_outfit_pair_features,
)
from drape_ml.taxonomy import classify_cultural_category
from eval.metrics import compute_outfit_ranker_metrics, select_threshold_on_tune


@dataclass(frozen=True)
class RankerTrainConfig:
    hidden_dim: int = 0
    epochs: int = 120
    lr: float = 0.05
    weight_decay: float = 0.05
    seed: int = 42
    calibrate_temperature: bool = True


def _parse_pair_row(row: dict[str, str]) -> tuple[np.ndarray, int, float]:
    raw_rating = row["human_rating"].strip().lower()
    if raw_rating in {"1", "good", "true", "yes", "positive"}:
        label = 1
    elif raw_rating in {"0", "bad", "false", "no", "negative"}:
        label = 0
    else:
        raise ValueError(f"Unsupported human_rating '{row['human_rating']}'")

    anchor_type = row["anchor_type"].strip().lower()
    attrs = AttributePrediction(
        garment_type=anchor_type,
        cultural_category=classify_cultural_category(anchor_type),
        colors=[ColorPrediction(name=row.get("anchor_color") or "Neutral", hex="#444444", role="primary", confidence=0.9)],
        pattern=row.get("anchor_pattern") or "solid",
        style="artisanal_heritage" if classify_cultural_category(anchor_type) == "south_asian" else "classic",
        formality=(row.get("anchor_formality") or "smart_casual").strip().lower(),
        season=(row.get("anchor_season") or "all_season").strip().lower(),
        confidence=0.9,
    )
    fabric = FabricPrediction(
        primary_fabric=(row.get("anchor_fabric") or "cotton").strip().lower(),
        blend=[],
        texture_notes="",
        confidence=0.9,
    )
    cand: dict[str, Any] = {
        "id": row.get("pair_id") or "pair",
        "garment_type": row["candidate_type"].strip().lower(),
        "color": row.get("candidate_color") or "",
        "formality": (row.get("candidate_formality") or "smart_casual").strip().lower(),
        "season": (row.get("candidate_season") or "all_season").strip().lower(),
        "fabric": (row.get("candidate_fabric") or "cotton").strip().lower(),
    }
    if row.get("base_color_harmony"):
        cand["base_color_harmony"] = float(row["base_color_harmony"])
    if row.get("base_silhouette_fit"):
        cand["base_silhouette_fit"] = float(row["base_silhouette_fit"])

    ctx = {"occasion": row.get("occasion") or attrs.formality, "season": attrs.season}
    feats, _ = extract_outfit_pair_features(attrs, fabric, cand, context=ctx)
    weight = float(row.get("sample_weight") or 1.0)
    return feats, label, weight


def _fit_binary_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    import torch
    import torch.nn.functional as F

    if len(logits) < 4 or len(set(labels.tolist())) < 2:
        return 1.0

    log_t = torch.nn.Parameter(torch.zeros(1, dtype=torch.float32))
    x_t = torch.from_numpy(logits.astype(np.float32))
    y_t = torch.from_numpy(labels.astype(np.float32))
    opt = torch.optim.LBFGS([log_t], lr=0.1, max_iter=100, line_search_fn="strong_wolfe")

    def _closure() -> torch.Tensor:
        opt.zero_grad()
        t = torch.exp(log_t).clamp(min=0.35, max=5.0)
        loss = F.binary_cross_entropy_with_logits(x_t / t, y_t)
        loss.backward()
        return loss

    opt.step(_closure)
    return round(float(torch.exp(log_t.detach()).clamp(min=0.35, max=5.0).item()), 4)


def train_outfit_ranker(
    pairs_csv: Path,
    output_path: Path,
    *,
    config: RankerTrainConfig | None = None,
) -> dict[str, Any]:
    """Train pairwise outfit compatibility model on tune/train split and evaluate on test split."""
    import torch
    import torch.nn.functional as F
    from torch import nn

    if not pairs_csv.is_file():
        raise FileNotFoundError(f"Outfit pairs CSV not found: {pairs_csv}")

    cfg = config or RankerTrainConfig()
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)

    with pairs_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    train_rows = [r for r in rows if (r.get("split") or "train").strip().lower() in {"train", "tune"}]
    test_rows = [r for r in rows if (r.get("split") or "").strip().lower() == "test"]
    if not train_rows:
        raise ValueError("No training/tune rows found in pairs_csv.")

    parsed_train = [_parse_pair_row(r) for r in train_rows]
    x_tr = np.stack([p[0] for p in parsed_train], axis=0)
    y_tr = np.array([p[1] for p in parsed_train], dtype=np.float32)
    w_tr = np.array([p[2] for p in parsed_train], dtype=np.float32)

    mean = np.mean(x_tr, axis=0)
    raw_std = np.std(x_tr, axis=0)
    # Keep unit scale for features constant in train so unseen values never explode by 1e3x.
    std = np.where(raw_std < 1e-4, 1.0, raw_std)
    x_tr_norm = (x_tr - mean) / std

    in_dim = len(FEATURE_NAMES)
    if cfg.hidden_dim > 0:
        model: nn.Module = nn.Sequential(
            nn.Linear(in_dim, cfg.hidden_dim),
            nn.GELU(),
            nn.Linear(cfg.hidden_dim, 1),
        )
    else:
        model = nn.Sequential(nn.Linear(in_dim, 1))

    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    x_tensor = torch.from_numpy(x_tr_norm)
    y_tensor = torch.from_numpy(y_tr[:, None])
    w_tensor = torch.from_numpy(w_tr[:, None])

    model.train()
    for _ in range(cfg.epochs):
        optimizer.zero_grad()
        logits = model(x_tensor)
        loss_vec = F.binary_cross_entropy_with_logits(logits, y_tensor, reduction="none") * w_tensor
        loss = loss_vec.mean()
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        train_logits = model(x_tensor).squeeze(1).numpy()

    temperature = _fit_binary_temperature(train_logits, y_tr) if cfg.calibrate_temperature else 1.0

    layers_serialized: list[dict[str, Any]] = []
    for mod in model:
        if isinstance(mod, nn.Linear):
            layers_serialized.append(
                {
                    "weight": mod.weight.detach().cpu().numpy().round(6).tolist(),
                    "bias": mod.bias.detach().cpu().numpy().round(6).tolist(),
                }
            )

    artifact = {
        "model_name": "learned_pairwise_ranker_v1",
        "feature_names": list(FEATURE_NAMES),
        "feature_mean": mean.round(6).tolist(),
        "feature_std": std.round(6).tolist(),
        "temperature": temperature,
        "layers": layers_serialized,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")

    ranker = LearnedOutfitCompatibilityRanker(artifact_path=output_path)

    def _eval_split(split_rows: list[dict[str, str]]) -> tuple[list[int], list[float]]:
        ys: list[int] = []
        scores: list[float] = []
        for r in split_rows:
            _, label, _ = _parse_pair_row(r)
            anchor_type = r["anchor_type"].strip().lower()
            attrs = AttributePrediction(
                garment_type=anchor_type,
                cultural_category=classify_cultural_category(anchor_type),
                colors=[ColorPrediction(name=r.get("anchor_color") or "Neutral", hex="#444444", role="primary", confidence=0.9)],
                pattern=r.get("anchor_pattern") or "solid",
                style="artisanal_heritage" if classify_cultural_category(anchor_type) == "south_asian" else "classic",
                formality=(r.get("anchor_formality") or "smart_casual").strip().lower(),
                season=(r.get("anchor_season") or "all_season").strip().lower(),
                confidence=0.9,
            )
            fabric = FabricPrediction(
                primary_fabric=(r.get("anchor_fabric") or "cotton").strip().lower(),
                blend=[],
                texture_notes="",
                confidence=0.9,
            )
            cand: dict[str, Any] = {
                "id": r.get("pair_id") or "pair",
                "garment_type": r["candidate_type"].strip().lower(),
                "color": r.get("candidate_color") or "",
                "formality": (r.get("candidate_formality") or "smart_casual").strip().lower(),
                "season": (r.get("candidate_season") or "all_season").strip().lower(),
                "fabric": (r.get("candidate_fabric") or "cotton").strip().lower(),
            }
            if r.get("base_color_harmony"):
                cand["base_color_harmony"] = float(r["base_color_harmony"])
            if r.get("base_silhouette_fit"):
                cand["base_silhouette_fit"] = float(r["base_silhouette_fit"])
            sc = ranker.score(attrs, fabric, cand, context={"occasion": r.get("occasion") or attrs.formality, "season": attrs.season})
            ys.append(label)
            scores.append(float(sc.compatibility_score))
        return ys, scores

    tr_y, tr_scores = _eval_split(train_rows)
    threshold = select_threshold_on_tune(tr_y, tr_scores)
    train_metrics = compute_outfit_ranker_metrics(tr_y, tr_scores, threshold=threshold)

    test_metrics: dict[str, Any] | None = None
    if test_rows:
        te_y, te_scores = _eval_split(test_rows)
        test_metrics = compute_outfit_ranker_metrics(te_y, te_scores, threshold=threshold)

    return {
        "artifact_path": str(output_path),
        "train_count": len(train_rows),
        "test_count": len(test_rows),
        "temperature": temperature,
        "threshold_selected_on_train": threshold,
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Train DrapeAI pairwise outfit compatibility ranker.")
    parser.add_argument("--pairs-csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/outfit_ranker.json"))
    parser.add_argument("--hidden-dim", type=int, default=0)
    parser.add_argument("--epochs", type=int, default=120)
    parser.add_argument("--lr", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    res = train_outfit_ranker(
        args.pairs_csv,
        args.output,
        config=RankerTrainConfig(hidden_dim=args.hidden_dim, epochs=args.epochs, lr=args.lr, seed=args.seed),
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
