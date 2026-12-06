"""Non-circular outfit-quality evaluation: tune threshold on tune split, evaluate on held-out test split."""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import Any

from drape_ml.interfaces import (
    AttributePrediction,
    ColorPrediction,
    FabricPrediction,
    OutfitCompatibilityRanker,
)
from drape_ml.ranker import LearnedOutfitCompatibilityRanker
from drape_ml.stubs import StubOutfitCompatibilityRanker
from drape_ml.taxonomy import classify_cultural_category

from eval.metrics import compute_outfit_ranker_metrics, select_threshold_on_tune

DEFAULT_PAIRS_CSV = Path(__file__).resolve().parent / "gold" / "outfit_pairs.csv"


def _parse_rating(raw: str) -> int:
    val = raw.strip().lower()
    if val in {"1", "good", "true", "yes", "positive"}:
        return 1
    if val in {"0", "bad", "false", "no", "negative"}:
        return 0
    raise ValueError(f"Unsupported human_rating '{raw}'. Expected 'good'/'bad' or '1'/'0'.")


def _score_row(ranker: OutfitCompatibilityRanker, row: dict[str, str]) -> tuple[int, float]:
    label = _parse_rating(row["human_rating"])
    anchor_type = row["anchor_type"].strip().lower()
    attrs = AttributePrediction(
        garment_type=anchor_type,
        cultural_category=classify_cultural_category(anchor_type),
        colors=[ColorPrediction(name=row["anchor_color"], hex="#444444", role="primary", confidence=0.9)],
        pattern=row.get("anchor_pattern", "solid"),
        style="artisanal_heritage" if classify_cultural_category(anchor_type) == "south_asian" else "classic",
        formality=row["anchor_formality"].strip().lower(),
        season=row["anchor_season"].strip().lower(),
        confidence=0.9,
    )
    fabric = FabricPrediction(
        primary_fabric=row["anchor_fabric"].strip().lower(),
        blend=[],
        texture_notes="",
        confidence=0.9,
    )
    cand = {
        "id": row["pair_id"],
        "garment_type": row["candidate_type"].strip().lower(),
        "color": row.get("candidate_color", ""),
        "formality": row["candidate_formality"].strip().lower(),
        "season": row["candidate_season"].strip().lower(),
        "fabric": row["candidate_fabric"].strip().lower(),
        "base_color_harmony": float(row.get("base_color_harmony") or 0.85),
        "base_silhouette_fit": float(row.get("base_silhouette_fit") or 0.85),
    }
    ctx = {"occasion": row.get("occasion") or attrs.formality, "season": attrs.season}
    score_obj = ranker.score(attrs, fabric, cand, context=ctx)
    return label, float(score_obj.compatibility_score)


def _split_tune_test(
    rows: list[dict[str, str]],
    tune_ratio: float = 0.5,
    seed: int = 42,
) -> tuple[list[dict[str, str]], list[dict[str, str]], str]:
    """Split pairs into tune and test sets explicitly via 'split' column or deterministic stratified fallback."""
    explicit_splits = {(r.get("split") or "").strip().lower() for r in rows} - {""}
    if explicit_splits:
        if not explicit_splits.issubset({"tune", "test"}):
            raise ValueError(f"Invalid split values {explicit_splits}; expected 'tune' and 'test'.")
        tune_rows = [r for r in rows if (r.get("split") or "").strip().lower() == "tune"]
        test_rows = [r for r in rows if (r.get("split") or "").strip().lower() == "test"]
        if not tune_rows or not test_rows:
            raise ValueError("Both 'tune' and 'test' splits must be non-empty.")
        return tune_rows, test_rows, "explicit_csv_split_column"

    pos_rows = [r for r in rows if _parse_rating(r["human_rating"]) == 1]
    neg_rows = [r for r in rows if _parse_rating(r["human_rating"]) == 0]
    rng = random.Random(seed)
    rng.shuffle(pos_rows)
    rng.shuffle(neg_rows)

    n_pos_tune = max(1, min(len(pos_rows) - 1, round(len(pos_rows) * tune_ratio)))
    n_neg_tune = max(1, min(len(neg_rows) - 1, round(len(neg_rows) * tune_ratio)))
    tune_rows = pos_rows[:n_pos_tune] + neg_rows[:n_neg_tune]
    test_rows = pos_rows[n_pos_tune:] + neg_rows[n_neg_tune:]
    if not tune_rows or not test_rows:
        raise ValueError("Need at least 2 positive and 2 negative pairs to construct a stratified tune/test split.")
    return tune_rows, test_rows, f"stratified_random_seed_{seed}"


def _build_split_result(
    rows: list[dict[str, str]],
    y_true: list[int],
    scores: list[float],
    threshold: float,
) -> dict[str, Any]:
    disagreements: list[dict[str, Any]] = []
    per_pair: list[dict[str, Any]] = []
    for row, label, score in zip(rows, y_true, scores, strict=True):
        pred_bin = 1 if score >= threshold else 0
        entry = {
            "pair_id": row["pair_id"],
            "human_rating": "good" if label == 1 else "bad",
            "predicted_rating": "good" if pred_bin == 1 else "bad",
            "score": score,
            "agreed": pred_bin == label,
            "notes": row.get("notes", ""),
        }
        per_pair.append(entry)
        if pred_bin != label:
            disagreements.append(entry)

    return {
        "metrics": compute_outfit_ranker_metrics(y_true, scores, threshold=threshold),
        "disagreements": disagreements,
        "results": per_pair,
    }


def evaluate_outfit_pairs(
    pairs_csv: Path = DEFAULT_PAIRS_CSV,
    *,
    backend: str = "stub",
    ranker_path: Path | None = None,
    fixed_threshold: float | None = None,
    tune_ratio: float = 0.5,
    seed: int = 42,
) -> dict[str, Any]:
    """Tune cutoff strictly on 'tune' split (unless fixed_threshold given) and report held-out 'test' split."""
    if not pairs_csv.is_file():
        raise FileNotFoundError(f"Outfit pairs CSV not found: {pairs_csv}")

    with pairs_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    tune_rows, test_rows, split_source = _split_tune_test(rows, tune_ratio=tune_ratio, seed=seed)
    if backend == "learned":
        ranker: OutfitCompatibilityRanker = LearnedOutfitCompatibilityRanker(artifact_path=ranker_path)
    elif backend == "stub":
        ranker = StubOutfitCompatibilityRanker()
    else:
        raise ValueError(f"Unsupported ranker backend '{backend}'. Expected 'stub' or 'learned'.")

    tune_scored = [_score_row(ranker, r) for r in tune_rows]
    tune_y = [pair[0] for pair in tune_scored]
    tune_scores = [pair[1] for pair in tune_scored]

    if fixed_threshold is not None:
        selected_threshold = round(float(fixed_threshold), 4)
        selection_method = "manual_fixed_threshold"
    else:
        selected_threshold = select_threshold_on_tune(tune_y, tune_scores)
        selection_method = "tune_only_grid_midpoint"

    test_scored = [_score_row(ranker, r) for r in test_rows]
    test_y = [pair[0] for pair in test_scored]
    test_scores = [pair[1] for pair in test_scored]

    return {
        "pairs_csv": str(pairs_csv),
        "backend": backend,
        "split_source": split_source,
        "selection_method": selection_method,
        "threshold_selected_on_tune": selected_threshold,
        "tune": _build_split_result(tune_rows, tune_y, tune_scores, selected_threshold),
        "test": _build_split_result(test_rows, test_y, test_scores, selected_threshold),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate outfit ranker using separate tune and test splits.")
    parser.add_argument("--pairs-csv", type=Path, default=DEFAULT_PAIRS_CSV)
    parser.add_argument("--backend", choices=["stub", "learned"], default="stub")
    parser.add_argument("--ranker-path", type=Path, default=None)
    parser.add_argument(
        "--fixed-threshold",
        type=float,
        default=None,
        help="Optional fixed threshold; when omitted, threshold is tuned strictly on the tune split.",
    )
    parser.add_argument("--tune-ratio", type=float, default=0.5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    report = evaluate_outfit_pairs(
        args.pairs_csv,
        backend=args.backend,
        ranker_path=args.ranker_path,
        fixed_threshold=args.fixed_threshold,
        tune_ratio=args.tune_ratio,
        seed=args.seed,
    )
    rendered = json.dumps(report, indent=2)
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
