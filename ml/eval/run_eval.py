"""Gold-set evaluation harness reporting accuracy, per-class metrics, ECE, slices, and failures."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from drape_ml.stubs import StubAttributeClassifier, StubFabricClassifier, StubQualityAssessor

from eval.metrics import compute_classification_metrics, compute_ece, compute_quality_metrics

DEFAULT_GOLD_DIR = Path(__file__).resolve().parent / "gold"


def _compute_slices(
    records: list[dict[str, Any]],
    slice_field: str,
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        key = str(rec.get(slice_field) or "unknown")
        grouped[key].append(rec)

    out: dict[str, dict[str, Any]] = {}
    for slice_val, items in sorted(grouped.items()):
        g_acc = sum(1 for r in items if r["garment_correct"]) / len(items)
        f_acc = sum(1 for r in items if r["fabric_correct"]) / len(items)
        q_mae = sum(abs(r["quality_true"] - r["quality_pred"]) for r in items) / len(items)
        out[slice_val] = {
            "count": len(items),
            "garment_accuracy": round(g_acc, 4),
            "fabric_accuracy": round(f_acc, 4),
            "quality_mae": round(q_mae, 4),
        }
    return out


def evaluate_gold_set(
    gold_dir: Path = DEFAULT_GOLD_DIR,
    *,
    backend: str = "stub",
    onnx_path: Path | None = None,
    use_notes_hint: bool = False,
) -> dict[str, Any]:
    labels_csv = gold_dir / "labels.csv"
    if not labels_csv.is_file():
        raise FileNotFoundError(f"Gold labels CSV not found: {labels_csv}")

    with labels_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    attr_cls = StubAttributeClassifier()
    fab_cls = StubFabricClassifier()
    qual_assessor = StubQualityAssessor()

    onnx_runner = None
    if backend == "onnx":
        if onnx_path is None:
            raise ValueError("onnx_path must be provided when backend='onnx'")
        from drape_ml.fast_pass_onnx import OnnxFastPassRunner

        onnx_runner = OnnxFastPassRunner(onnx_path)

    g_true: list[str] = []
    g_pred: list[str] = []
    g_conf: list[float] = []
    g_corr: list[bool] = []

    f_true: list[str] = []
    f_pred: list[str] = []
    f_conf: list[float] = []
    f_corr: list[bool] = []

    q_true: list[float] = []
    q_pred: list[float] = []

    slice_records: list[dict[str, Any]] = []
    failure_cases: list[dict[str, Any]] = []

    for row in rows:
        img_path = gold_dir / row["image_path"]
        if not img_path.is_file():
            failure_cases.append(
                {
                    "item_id": row["item_id"],
                    "image_path": row["image_path"],
                    "error": "missing_image_file",
                }
            )
            continue

        img_bytes = img_path.read_bytes()
        ctx = {"notes": row.get("notes", "")} if use_notes_hint else None

        if onnx_runner is not None:
            attrs, pred_fabric, _ = onnx_runner.predict(img_bytes)
            fab_conf = attrs.confidence
            quality = qual_assessor.assess(img_bytes)
        else:
            attrs = attr_cls.predict(img_bytes, context=ctx)
            fab_res = fab_cls.predict(img_bytes)
            pred_fabric = fab_res.primary_fabric
            fab_conf = fab_res.confidence
            quality = qual_assessor.assess(img_bytes, fabric=fab_res)

        gt_garment = row["garment_type"].strip().lower()
        gt_fabric = row["fabric"].strip().lower()
        gt_quality = float(row["quality_rating"])

        g_ok = attrs.garment_type.lower() == gt_garment
        f_ok = pred_fabric.lower() == gt_fabric

        g_true.append(gt_garment)
        g_pred.append(attrs.garment_type.lower())
        g_conf.append(float(attrs.confidence))
        g_corr.append(g_ok)

        f_true.append(gt_fabric)
        f_pred.append(pred_fabric.lower())
        f_conf.append(float(fab_conf))
        f_corr.append(f_ok)

        q_true.append(gt_quality)
        q_pred.append(float(quality.overall_score))

        slice_records.append(
            {
                "cultural_category": row.get("cultural_category", "unknown"),
                "lighting_condition": row.get("lighting_condition", "unknown"),
                "garment_region": row.get("garment_region", "unknown"),
                "monk_skin_tone_bin": row.get("monk_skin_tone_bin", "unknown"),
                "garment_correct": g_ok,
                "fabric_correct": f_ok,
                "quality_true": gt_quality,
                "quality_pred": float(quality.overall_score),
            }
        )

        if not g_ok or not f_ok or abs(gt_quality - float(quality.overall_score)) > 0.75:
            failure_cases.append(
                {
                    "item_id": row["item_id"],
                    "image_path": row["image_path"],
                    "garment_true": gt_garment,
                    "garment_pred": attrs.garment_type.lower(),
                    "garment_conf": round(float(attrs.confidence), 4),
                    "fabric_true": gt_fabric,
                    "fabric_pred": pred_fabric.lower(),
                    "fabric_conf": round(float(fab_conf), 4),
                    "quality_true": gt_quality,
                    "quality_pred": float(quality.overall_score),
                }
            )

    return {
        "gold_dir": str(gold_dir),
        "backend": backend,
        "evaluated_samples": len(g_true),
        "garment_classification": {
            **compute_classification_metrics(g_true, g_pred),
            "calibration": compute_ece(g_conf, g_corr),
        },
        "fabric_classification": {
            **compute_classification_metrics(f_true, f_pred),
            "calibration": compute_ece(f_conf, f_corr),
        },
        "quality_regression": compute_quality_metrics(q_true, q_pred),
        "slices": {
            "cultural_category": _compute_slices(slice_records, "cultural_category"),
            "lighting_condition": _compute_slices(slice_records, "lighting_condition"),
            "garment_region": _compute_slices(slice_records, "garment_region"),
            "monk_skin_tone_bin": _compute_slices(slice_records, "monk_skin_tone_bin"),
        },
        "failure_cases": failure_cases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DrapeAI gold-set evaluation harness.")
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    parser.add_argument("--backend", choices=["stub", "onnx"], default="stub")
    parser.add_argument("--onnx-path", type=Path, default=None)
    parser.add_argument("--use-notes-hint", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    report = evaluate_gold_set(
        gold_dir=args.gold_dir,
        backend=args.backend,
        onnx_path=args.onnx_path,
        use_notes_hint=args.use_notes_hint,
    )
    rendered = json.dumps(report, indent=2)
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
