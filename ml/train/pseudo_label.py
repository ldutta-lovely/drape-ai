"""VLM-assisted pseudo-labeling & active-learning review queue generator for /ml/data/custom/."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from drape_ml.color import extract_dominant_colors
from drape_ml.ocr import PaddleCareLabelOCR
from drape_ml.segmentation import SalientGarmentSegmenter
from drape_ml.taxonomy import (
    FABRIC_TYPES,
    FORMALITY_LEVELS,
    GARMENT_TYPES,
    PATTERNS,
    SEASONS,
    classify_cultural_category,
)
from eval.vlm_baseline import (
    AsyncLLMProviderLike,
    infer_mime_type,
    resolve_llm_provider,
)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

ANNOTATION_CSV_COLUMNS: tuple[str, ...] = (
    "item_id",
    "primary_image_path",
    "macro_image_path",
    "label_image_path",
    "garment_type",
    "cultural_category",
    "primary_fabric",
    "fiber_blend_json",
    "craft_technique",
    "pattern",
    "primary_color",
    "formality",
    "season",
    "garment_region",
    "lighting_condition",
    "background_type",
    "monk_skin_tone_bin",
    "weave_density_score",
    "pilling_score",
    "stitching_score",
    "drape_score",
    "sheen_score",
    "wrinkle_tendency_score",
    "durability_score",
    "expected_wash_life_score",
    "quality_confidence_flag",
    "annotator_id",
    "consent_release_id",
    "vlm_confidence",
    "review_priority",
    "review_status",
    "review_notes",
)


def discover_garment_items(input_dir: Path) -> list[dict[str, Any]]:
    """Discover images in input_dir and group _primary/_macro/_label views by item_id."""
    if not input_dir.is_dir():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    grouped: dict[str, dict[str, Path]] = defaultdict(dict)
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        rel = path.relative_to(input_dir)
        stem = path.stem
        lower_stem = stem.lower()
        if lower_stem.endswith("_primary"):
            base_id = str(rel.with_name(stem[: -len("_primary")])).replace("\\", "/")
            grouped[base_id]["primary"] = path
        elif lower_stem.endswith("_macro"):
            base_id = str(rel.with_name(stem[: -len("_macro")])).replace("\\", "/")
            grouped[base_id]["macro"] = path
        elif lower_stem.endswith("_label"):
            base_id = str(rel.with_name(stem[: -len("_label")])).replace("\\", "/")
            grouped[base_id]["label"] = path
        else:
            base_id = str(rel.with_suffix("")).replace("\\", "/")
            grouped[base_id]["primary"] = path

    items: list[dict[str, Any]] = []
    for item_id in sorted(grouped):
        views = grouped[item_id]
        primary = views.get("primary") or views.get("macro")
        if primary is None:
            continue
        items.append(
            {
                "item_id": item_id.replace("/", "_"),
                "primary": primary,
                "macro": views.get("macro"),
                "label": views.get("label"),
            }
        )
    return items


def _normalize_taxonomy(raw: str | None, allowed: tuple[str, ...], fallback: str) -> tuple[str, bool]:
    val = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    if val in allowed:
        return val, True
    return fallback, False


def _infer_craft_technique(fabric: str, pattern: str) -> str:
    if fabric == "jamdani" or pattern == "jamdani_motif":
        return "jamdani_extra_weft"
    if fabric == "banarasi":
        return "banarasi_kadwa"
    if fabric in {"khadi", "handloom", "tussar", "chanderi", "kanjeevaram"}:
        return "handloom"
    if pattern in {"block_print", "ikat"}:
        return pattern
    return "plain"


async def pseudo_label_directory_async(
    *,
    input_dir: Path,
    output_csv: Path,
    vlm_provider: str | None = None,
    vlm_client: AsyncLLMProviderLike | None = None,
    annotator_id: str = "vlm_pseudo_draft",
    default_region: str = "pan_india",
    min_confidence: float = 0.75,
    resume: bool = True,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run segmentation + OCR + VLM fast/deep pass on raw photos to emit draft annotations CSV."""
    items = discover_garment_items(input_dir)
    if limit is not None and limit > 0:
        items = items[:limit]

    existing_rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    if resume and output_csv.is_file():
        with output_csv.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                existing_rows.append(row)
                if row.get("item_id"):
                    seen_ids.add(row["item_id"])

    provider = vlm_client or resolve_llm_provider(vlm_provider)
    segmenter = SalientGarmentSegmenter()
    ocr = PaddleCareLabelOCR(fallback_to_stub=True)

    new_rows: list[dict[str, Any]] = []
    for item in items:
        item_id = item["item_id"]
        if item_id in seen_ids:
            continue

        primary_path: Path = item["primary"]
        macro_path: Path | None = item["macro"]
        label_path: Path | None = item["label"]

        primary_bytes = primary_path.read_bytes()
        macro_bytes = macro_path.read_bytes() if macro_path else None
        label_bytes = label_path.read_bytes() if label_path else None

        seg = segmenter.segment(primary_bytes)
        dom_colors = extract_dominant_colors(primary_bytes, mask_png_bytes=seg.mask_png_bytes, max_colors=1)
        primary_color = dom_colors[0].name if dom_colors else "Slate Grey"

        ocr_data: dict[str, Any] | None = None
        if label_bytes is not None:
            ocr_data = ocr.extract(label_bytes).model_dump()

        mime = infer_mime_type(primary_path)
        fast_out = await provider.analyze_fast(primary_bytes, mime)
        deep_out = await provider.analyze_deep(
            primary_image_bytes=primary_bytes,
            mime_type=mime,
            macro_image_bytes=macro_bytes,
            label_image_bytes=label_bytes,
            fast_output=fast_out,
            ocr_data=ocr_data,
        )

        review_reasons: list[str] = []
        garment_type, g_valid = _normalize_taxonomy(deep_out.garment_type, GARMENT_TYPES, "shirt")
        if not g_valid:
            review_reasons.append(f"unmapped_garment:{deep_out.garment_type}")
        primary_fabric, f_valid = _normalize_taxonomy(deep_out.primary_fabric, FABRIC_TYPES, "cotton")
        if not f_valid:
            review_reasons.append(f"unmapped_fabric:{deep_out.primary_fabric}")
        pattern, p_valid = _normalize_taxonomy(deep_out.pattern, PATTERNS, "solid")
        if not p_valid:
            review_reasons.append(f"unmapped_pattern:{deep_out.pattern}")
        formality, form_valid = _normalize_taxonomy(deep_out.formality, FORMALITY_LEVELS, "smart_casual")
        if not form_valid:
            review_reasons.append(f"unmapped_formality:{deep_out.formality}")
        season, s_valid = _normalize_taxonomy(deep_out.season, SEASONS, "all_season")
        if not s_valid:
            review_reasons.append(f"unmapped_season:{deep_out.season}")

        if ocr_data and ocr_data.get("fiber_composition"):
            blend_dict = {str(k): int(v) for k, v in ocr_data["fiber_composition"].items()}
            top_ocr = max(blend_dict.items(), key=lambda kv: kv[1])[0]
            if top_ocr != primary_fabric:
                review_reasons.append(f"ocr_fabric_mismatch:{top_ocr}_vs_{primary_fabric}")
        elif deep_out.blend:
            blend_dict = {str(b.material).lower(): int(b.percentage) for b in deep_out.blend}
        else:
            blend_dict = {primary_fabric: 100}

        vlm_conf = round(min(float(fast_out.confidence), float(deep_out.fabric_confidence)), 3)
        if vlm_conf < min_confidence:
            review_reasons.append(f"low_confidence:{vlm_conf}")
        if macro_path is None:
            review_reasons.append("missing_macro_view")

        if any(r.startswith(("unmapped_", "ocr_fabric_mismatch", "low_confidence")) for r in review_reasons):
            priority = "high"
        elif review_reasons:
            priority = "medium"
        else:
            priority = "low"

        q = deep_out.quality
        rel_primary = str(primary_path.relative_to(input_dir)).replace("\\", "/")
        rel_macro = str(macro_path.relative_to(input_dir)).replace("\\", "/") if macro_path else ""
        rel_label = str(label_path.relative_to(input_dir)).replace("\\", "/") if label_path else ""

        new_rows.append(
            {
                "item_id": item_id,
                "primary_image_path": rel_primary,
                "macro_image_path": rel_macro,
                "label_image_path": rel_label,
                "garment_type": garment_type,
                "cultural_category": classify_cultural_category(garment_type),
                "primary_fabric": primary_fabric,
                "fiber_blend_json": json.dumps(blend_dict),
                "craft_technique": _infer_craft_technique(primary_fabric, pattern),
                "pattern": pattern,
                "primary_color": primary_color,
                "formality": formality,
                "season": season,
                "garment_region": default_region,
                "lighting_condition": "unknown",
                "background_type": "unknown",
                "monk_skin_tone_bin": "na_flat_lay",
                "weave_density_score": round(float(q.weave_density.score), 1),
                "pilling_score": round(float(q.pilling.score), 1),
                "stitching_score": round(float(q.stitching.score), 1),
                "drape_score": round(float(q.drape.score), 1),
                "sheen_score": round(float(q.sheen.score), 1),
                "wrinkle_tendency_score": round(float(q.wrinkle_tendency.score), 1),
                "durability_score": round(float(q.durability.score), 1),
                "expected_wash_life_score": round(float(q.expected_wash_life.score), 1),
                "quality_confidence_flag": "needs_review_with_macro" if macro_path else "needs_review_no_macro",
                "annotator_id": f"{annotator_id}:{getattr(provider, 'provider_name', 'vlm')}",
                "consent_release_id": f"draft_{item_id}",
                "vlm_confidence": vlm_conf,
                "review_priority": priority,
                "review_status": "pending_review",
                "review_notes": ";".join(review_reasons) if review_reasons else "ready_for_spot_check",
            }
        )

    all_rows = [*existing_rows, *new_rows]
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(ANNOTATION_CSV_COLUMNS))
        writer.writeheader()
        writer.writerows(all_rows)

    priority_counts = Counter(str(r["review_priority"]) for r in all_rows)
    garment_counts = Counter(str(r["garment_type"]) for r in all_rows)
    fabric_counts = Counter(str(r["primary_fabric"]) for r in all_rows)

    summary = {
        "input_dir": str(input_dir),
        "output_csv": str(output_csv),
        "provider": getattr(provider, "provider_name", vlm_provider or "custom"),
        "total_rows": len(all_rows),
        "newly_labeled": len(new_rows),
        "skipped_existing": len(existing_rows),
        "review_priority_counts": dict(priority_counts),
        "garment_distribution": dict(garment_counts),
        "fabric_distribution": dict(fabric_counts),
    }
    summary_path = output_csv.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def pseudo_label_directory(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(pseudo_label_directory_async(**kwargs))


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap /ml/data/custom/ annotations using VLM + OCR + Segmentation.")
    parser.add_argument("--input-dir", type=Path, required=True, help="Folder of raw garment images.")
    parser.add_argument("--output-csv", type=Path, required=True, help="Destination draft CSV path.")
    parser.add_argument("--vlm-provider", choices=["gemini", "claude", "mock"], default=None)
    parser.add_argument("--annotator-id", default="vlm_pseudo_draft")
    parser.add_argument("--default-region", default="pan_india")
    parser.add_argument("--min-confidence", type=float, default=0.75)
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    summary = pseudo_label_directory(
        input_dir=args.input_dir,
        output_csv=args.output_csv,
        vlm_provider=args.vlm_provider,
        annotator_id=args.annotator_id,
        default_region=args.default_region,
        min_confidence=args.min_confidence,
        resume=not args.no_resume,
        limit=args.limit,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
