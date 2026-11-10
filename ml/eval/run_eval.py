"""Gold-set evaluation harness with stub, ONNX, real VLM baseline, and side-by-side comparison."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from drape_ml.stubs import StubAttributeClassifier, StubFabricClassifier, StubQualityAssessor

from eval.metrics import compute_classification_metrics, compute_ece, compute_quality_metrics
from eval.vlm_baseline import (
    AsyncLLMProviderLike,
    infer_mime_type,
    resolve_llm_provider,
    score_with_vlm_provider,
)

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


async def evaluate_gold_set_async(
    gold_dir: Path = DEFAULT_GOLD_DIR,
    *,
    backend: str = "stub",
    onnx_path: Path | None = None,
    vlm_provider: str | None = None,
    vlm_client: AsyncLLMProviderLike | None = None,
    use_notes_hint: bool = False,
) -> dict[str, Any]:
    """Evaluate a single backend ('stub', 'onnx', or 'vlm') against gold_dir/labels.csv."""
    labels_csv = gold_dir / "labels.csv"
    if not labels_csv.is_file():
        raise FileNotFoundError(f"Gold labels CSV not found: {labels_csv}")

    with labels_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    attr_cls = StubAttributeClassifier()
    fab_cls = StubFabricClassifier()
    qual_assessor = StubQualityAssessor()

    onnx_runner = None
    active_vlm: AsyncLLMProviderLike | None = None
    backend_label = backend

    if backend == "onnx":
        if onnx_path is None:
            raise ValueError("onnx_path must be provided when backend='onnx'")
        from drape_ml.fast_pass_onnx import OnnxFastPassRunner

        onnx_runner = OnnxFastPassRunner(onnx_path)
    elif backend == "vlm":
        active_vlm = vlm_client or resolve_llm_provider(vlm_provider)
        backend_label = f"vlm:{getattr(active_vlm, 'provider_name', vlm_provider or 'custom')}"
    elif backend != "stub":
        raise ValueError(f"Unsupported backend '{backend}'. Expected 'stub', 'onnx', or 'vlm'.")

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
    item_predictions: list[dict[str, Any]] = []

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

        if active_vlm is not None:
            vlm_res = await score_with_vlm_provider(
                active_vlm,
                img_bytes,
                mime_type=infer_mime_type(img_path),
                context=ctx,
            )
            pred_garment = vlm_res["garment_type"]
            pred_garment_conf = vlm_res["garment_conf"]
            pred_fabric = vlm_res["primary_fabric"]
            fab_conf = vlm_res["fabric_conf"]
            pred_quality = vlm_res["quality_score"]
        elif onnx_runner is not None:
            attrs, pred_fabric, _ = onnx_runner.predict(img_bytes)
            pred_garment = attrs.garment_type.lower()
            pred_garment_conf = float(attrs.confidence)
            fab_conf = float(attrs.confidence)
            quality = qual_assessor.assess(img_bytes)
            pred_quality = float(quality.overall_score)
        else:
            attrs = attr_cls.predict(img_bytes, context=ctx)
            fab_res = fab_cls.predict(img_bytes)
            pred_garment = attrs.garment_type.lower()
            pred_garment_conf = float(attrs.confidence)
            pred_fabric = fab_res.primary_fabric.lower()
            fab_conf = float(fab_res.confidence)
            quality = qual_assessor.assess(img_bytes, fabric=fab_res)
            pred_quality = float(quality.overall_score)

        gt_garment = row["garment_type"].strip().lower()
        gt_fabric = row["fabric"].strip().lower()
        gt_quality = float(row["quality_rating"])

        g_ok = pred_garment == gt_garment
        f_ok = pred_fabric == gt_fabric

        g_true.append(gt_garment)
        g_pred.append(pred_garment)
        g_conf.append(pred_garment_conf)
        g_corr.append(g_ok)

        f_true.append(gt_fabric)
        f_pred.append(pred_fabric)
        f_conf.append(float(fab_conf))
        f_corr.append(f_ok)

        q_true.append(gt_quality)
        q_pred.append(pred_quality)

        item_predictions.append(
            {
                "item_id": row["item_id"],
                "image_path": row["image_path"],
                "garment_true": gt_garment,
                "garment_pred": pred_garment,
                "garment_conf": round(pred_garment_conf, 4),
                "garment_correct": g_ok,
                "fabric_true": gt_fabric,
                "fabric_pred": pred_fabric,
                "fabric_conf": round(float(fab_conf), 4),
                "fabric_correct": f_ok,
                "quality_true": gt_quality,
                "quality_pred": pred_quality,
            }
        )

        slice_records.append(
            {
                "cultural_category": row.get("cultural_category", "unknown"),
                "lighting_condition": row.get("lighting_condition", "unknown"),
                "garment_region": row.get("garment_region", "unknown"),
                "monk_skin_tone_bin": row.get("monk_skin_tone_bin", "unknown"),
                "garment_correct": g_ok,
                "fabric_correct": f_ok,
                "quality_true": gt_quality,
                "quality_pred": pred_quality,
            }
        )

        if not g_ok or not f_ok or abs(gt_quality - pred_quality) > 0.75:
            failure_cases.append(item_predictions[-1])

    return {
        "gold_dir": str(gold_dir),
        "backend": backend_label,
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
        "predictions": item_predictions,
        "failure_cases": failure_cases,
    }


def _extract_headline(report: dict[str, Any]) -> dict[str, float]:
    return {
        "garment_accuracy": float(report["garment_classification"]["accuracy"]),
        "garment_macro_f1": float(report["garment_classification"]["macro_f1"]),
        "garment_ece": float(report["garment_classification"]["calibration"]["ece"]),
        "fabric_accuracy": float(report["fabric_classification"]["accuracy"]),
        "fabric_macro_f1": float(report["fabric_classification"]["macro_f1"]),
        "fabric_ece": float(report["fabric_classification"]["calibration"]["ece"]),
        "quality_mae": float(report["quality_regression"]["mae"]),
        "quality_rmse": float(report["quality_regression"]["rmse"]),
        "quality_within_half_point": float(report["quality_regression"]["within_half_point_rate"]),
    }


async def compare_stub_vs_vlm_async(
    gold_dir: Path = DEFAULT_GOLD_DIR,
    *,
    vlm_provider: str | None = None,
    vlm_client: AsyncLLMProviderLike | None = None,
    use_notes_hint_for_stub: bool = False,
) -> dict[str, Any]:
    """Run stub baseline and VLM baseline on the same gold set and return side-by-side results."""
    stub_report = await evaluate_gold_set_async(
        gold_dir=gold_dir,
        backend="stub",
        use_notes_hint=use_notes_hint_for_stub,
    )
    vlm_report = await evaluate_gold_set_async(
        gold_dir=gold_dir,
        backend="vlm",
        vlm_provider=vlm_provider,
        vlm_client=vlm_client,
        use_notes_hint=False,
    )

    stub_summary = _extract_headline(stub_report)
    vlm_summary = _extract_headline(vlm_report)
    deltas = {key: round(vlm_summary[key] - stub_summary[key], 4) for key in stub_summary}

    vlm_by_id = {p["item_id"]: p for p in vlm_report["predictions"]}
    per_item: list[dict[str, Any]] = []
    for sp in stub_report["predictions"]:
        vp = vlm_by_id.get(sp["item_id"], {})
        per_item.append(
            {
                "item_id": sp["item_id"],
                "ground_truth": {
                    "garment_type": sp["garment_true"],
                    "fabric": sp["fabric_true"],
                    "quality_rating": sp["quality_true"],
                },
                "stub": {
                    "garment_pred": sp["garment_pred"],
                    "garment_correct": sp["garment_correct"],
                    "fabric_pred": sp["fabric_pred"],
                    "fabric_correct": sp["fabric_correct"],
                    "quality_pred": sp["quality_pred"],
                },
                "vlm": {
                    "garment_pred": vp.get("garment_pred"),
                    "garment_correct": vp.get("garment_correct"),
                    "fabric_pred": vp.get("fabric_pred"),
                    "fabric_correct": vp.get("fabric_correct"),
                    "quality_pred": vp.get("quality_pred"),
                },
            }
        )

    return {
        "gold_dir": str(gold_dir),
        "mode": "stub_vs_vlm_side_by_side",
        "vlm_backend": vlm_report["backend"],
        "evaluated_samples": stub_report["evaluated_samples"],
        "side_by_side_summary": {
            "stub": stub_summary,
            "vlm": vlm_summary,
            "vlm_minus_stub": deltas,
        },
        "per_item_comparison": per_item,
        "stub_report": stub_report,
        "vlm_report": vlm_report,
    }


def evaluate_gold_set(
    gold_dir: Path = DEFAULT_GOLD_DIR,
    *,
    backend: str = "stub",
    onnx_path: Path | None = None,
    vlm_provider: str | None = None,
    vlm_client: AsyncLLMProviderLike | None = None,
    use_notes_hint: bool = False,
) -> dict[str, Any]:
    if backend == "compare":
        return asyncio.run(
            compare_stub_vs_vlm_async(
                gold_dir=gold_dir,
                vlm_provider=vlm_provider,
                vlm_client=vlm_client,
                use_notes_hint_for_stub=use_notes_hint,
            )
        )
    return asyncio.run(
        evaluate_gold_set_async(
            gold_dir=gold_dir,
            backend=backend,
            onnx_path=onnx_path,
            vlm_provider=vlm_provider,
            vlm_client=vlm_client,
            use_notes_hint=use_notes_hint,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DrapeAI gold-set evaluation harness.")
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    parser.add_argument("--backend", choices=["stub", "onnx", "vlm", "compare"], default="stub")
    parser.add_argument("--onnx-path", type=Path, default=None)
    parser.add_argument(
        "--vlm-provider",
        choices=["gemini", "claude", "mock"],
        default=None,
        help="LLMProvider backend when --backend is 'vlm' or 'compare' (defaults to LLM_PROVIDER env or 'gemini').",
    )
    parser.add_argument(
        "--compare-vlm",
        action="store_true",
        help="Shorthand for --backend compare (runs stub vs VLM baseline side by side).",
    )
    parser.add_argument("--use-notes-hint", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    effective_backend = "compare" if args.compare_vlm else args.backend
    report = evaluate_gold_set(
        gold_dir=args.gold_dir,
        backend=effective_backend,
        onnx_path=args.onnx_path,
        vlm_provider=args.vlm_provider,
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
