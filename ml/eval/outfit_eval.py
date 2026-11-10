"""Outfit-quality evaluation comparing ranker scores against human good/bad pair ratings."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from drape_ml.interfaces import AttributePrediction, ColorPrediction, FabricPrediction
from drape_ml.stubs import StubOutfitCompatibilityRanker
from drape_ml.taxonomy import classify_cultural_category

from eval.metrics import compute_outfit_ranker_metrics

DEFAULT_PAIRS_CSV = Path(__file__).resolve().parent / "gold" / "outfit_pairs.csv"


def _parse_rating(raw: str) -> int:
    val = raw.strip().lower()
    if val in {"1", "good", "true", "yes", "positive"}:
        return 1
    if val in {"0", "bad", "false", "no", "negative"}:
        return 0
    raise ValueError(f"Unsupported human_rating '{raw}'. Expected 'good'/'bad' or '1'/'0'.")


def evaluate_outfit_pairs(
    pairs_csv: Path = DEFAULT_PAIRS_CSV,
    *,
    threshold: float = 0.78,
) -> dict[str, Any]:
    if not pairs_csv.is_file():
        raise FileNotFoundError(f"Outfit pairs CSV not found: {pairs_csv}")

    with pairs_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    ranker = StubOutfitCompatibilityRanker()
    y_true: list[int] = []
    scores: list[float] = []
    disagreements: list[dict[str, Any]] = []
    per_pair: list[dict[str, Any]] = []

    for row in rows:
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
            "formality": row["candidate_formality"].strip().lower(),
            "season": row["candidate_season"].strip().lower(),
            "fabric": row["candidate_fabric"].strip().lower(),
            "base_color_harmony": float(row.get("base_color_harmony") or 0.85),
            "base_silhouette_fit": float(row.get("base_silhouette_fit") or 0.85),
        }
        ctx = {"occasion": row.get("occasion") or attrs.formality, "season": attrs.season}
        score_obj = ranker.score(attrs, fabric, cand, context=ctx)
        pred_bin = 1 if score_obj.compatibility_score >= threshold else 0

        y_true.append(label)
        scores.append(score_obj.compatibility_score)
        entry = {
            "pair_id": row["pair_id"],
            "human_rating": "good" if label == 1 else "bad",
            "predicted_rating": "good" if pred_bin == 1 else "bad",
            "score": score_obj.compatibility_score,
            "agreed": pred_bin == label,
            "notes": row.get("notes", ""),
        }
        per_pair.append(entry)
        if pred_bin != label:
            disagreements.append(entry)

    return {
        "pairs_csv": str(pairs_csv),
        "metrics": compute_outfit_ranker_metrics(y_true, scores, threshold=threshold),
        "disagreements": disagreements,
        "results": per_pair,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate outfit ranker agreement with human ratings.")
    parser.add_argument("--pairs-csv", type=Path, default=DEFAULT_PAIRS_CSV)
    parser.add_argument("--threshold", type=float, default=0.78)
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    report = evaluate_outfit_pairs(args.pairs_csv, threshold=args.threshold)
    rendered = json.dumps(report, indent=2)
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
