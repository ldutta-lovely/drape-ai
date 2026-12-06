"""Trainable pairwise outfit compatibility ranker with pure-NumPy inference & JSON weight artifacts."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from drape_ml.interfaces import (
    AttributePrediction,
    FabricPrediction,
    OutfitCandidateScore,
    OutfitCompatibilityRanker,
)
from drape_ml.taxonomy import FORMALITY_LEVELS, classify_cultural_category

FEATURE_NAMES: tuple[str, ...] = (
    "color_harmony",
    "silhouette_fit",
    "slot_complementary",
    "formality_match",
    "occasion_match",
    "season_match",
    "fabric_season_fit",
    "texture_contrast",
    "cultural_coherence",
    "embedding_similarity",
    "same_fabric_indicator",
    "ceremonial_casual_clash",
)

GARMENT_SLOTS: dict[str, str] = {
    "kurta": "upper",
    "shirt": "upper",
    "t_shirt": "upper",
    "blouse": "upper",
    "sweater": "upper",
    "sherwani": "upper",
    "trousers": "bottom",
    "jeans": "bottom",
    "churidar": "bottom",
    "salwar": "bottom",
    "dhoti": "bottom",
    "skirt": "bottom",
    "shorts": "bottom",
    "palazzo": "bottom",
    "saree": "full_body",
    "lehenga": "full_body",
    "anarkali": "full_body",
    "dress": "full_body",
    "jacket": "outerwear",
    "blazer": "outerwear",
    "coat": "outerwear",
    "nehru_jacket": "outerwear",
    "dupatta": "layer",
    "scarf": "layer",
}

_HEAVY_WINTER_FABRICS = frozenset({"wool", "cashmere", "velvet"})
_LIGHT_WARM_FABRICS = frozenset({"linen", "muslin", "khadi", "cotton", "chiffon", "georgette"})
_ARTISANAL_FABRICS = frozenset({"khadi", "handloom", "tussar", "banarasi", "jamdani", "chanderi", "kanjeevaram", "muslin"})
_SYNTHETIC_FABRICS = frozenset({"polyester", "nylon"})
_NEUTRAL_COLORS = ("white", "ivory", "cream", "black", "charcoal", "grey", "gray", "beige", "oatmeal", "sand", "tan")

# Reasonable domain-calibrated fallback linear weights when no trained JSON artifact is loaded.
_DEFAULT_LINEAR_WEIGHTS: dict[str, float] = {
    "color_harmony": 2.2,
    "silhouette_fit": 2.0,
    "slot_complementary": 1.6,
    "formality_match": 1.8,
    "occasion_match": 1.4,
    "season_match": 1.6,
    "fabric_season_fit": 1.4,
    "texture_contrast": 0.9,
    "cultural_coherence": 1.4,
    "embedding_similarity": 0.6,
    "same_fabric_indicator": -0.1,
    "ceremonial_casual_clash": -2.2,
}
_DEFAULT_BIAS: float = -10.2


def infer_garment_slot(garment_type: str) -> str:
    return GARMENT_SLOTS.get(garment_type.strip().lower(), "upper")


def are_slots_complementary(type_a: str, type_b: str) -> bool:
    a = type_a.strip().lower()
    b = type_b.strip().lower()
    if not a or not b or a == b:
        return False
    slot_a, slot_b = infer_garment_slot(a), infer_garment_slot(b)
    if slot_a in {"upper", "bottom"} and slot_b in {"upper", "bottom"}:
        return slot_a != slot_b
    # Saree + blouse is a classic valid pairing even though saree is full_body and blouse is upper.
    return not (slot_a == "full_body" and slot_b == "full_body")


def _estimate_color_harmony(color_a: str, color_b: str) -> float:
    a = color_a.strip().lower()
    b = color_b.strip().lower()
    if not a or not b:
        return 0.80
    if any(n in a for n in _NEUTRAL_COLORS) or any(n in b for n in _NEUTRAL_COLORS):
        return 0.90
    if a == b:
        return 0.82
    return 0.78


def _resolve_candidate_type(candidate: dict[str, Any]) -> str:
    if candidate.get("garment_type"):
        return str(candidate["garment_type"]).strip().lower()
    items = candidate.get("items") or []
    if items and isinstance(items[0], dict) and items[0].get("garment_type"):
        return str(items[0]["garment_type"]).strip().lower()
    return "trousers"


def _resolve_candidate_color(candidate: dict[str, Any]) -> str:
    if candidate.get("color"):
        return str(candidate["color"]).strip()
    items = candidate.get("items") or []
    if items and isinstance(items[0], dict) and items[0].get("color"):
        return str(items[0]["color"]).strip()
    return ""


def extract_outfit_pair_features(
    source_attributes: AttributePrediction,
    source_fabric: FabricPrediction,
    candidate: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, float]]:
    """Extract the 12-d interpretable pairwise compatibility vector and 5 axis sub-scores."""
    ctx = context or {}
    src_type = source_attributes.garment_type.strip().lower()
    cand_type = _resolve_candidate_type(candidate)
    src_fab = source_fabric.primary_fabric.strip().lower()
    cand_fab = str(candidate.get("fabric") or "cotton").strip().lower()

    src_color = source_attributes.colors[0].name if source_attributes.colors else ""
    cand_color = _resolve_candidate_color(candidate)
    color_harmony = float(candidate.get("base_color_harmony") or _estimate_color_harmony(src_color, cand_color))

    slot_ok = are_slots_complementary(src_type, cand_type)
    raw_sil = float(candidate.get("base_silhouette_fit") or (0.88 if slot_ok else 0.45))
    silhouette_fit = raw_sil if slot_ok else min(raw_sil, 0.55)

    formality_idx = {lvl: idx for idx, lvl in enumerate(FORMALITY_LEVELS)}
    src_f = formality_idx.get(source_attributes.formality.strip().lower(), 1)
    cand_f = formality_idx.get(str(candidate.get("formality") or "smart_casual").strip().lower(), 1)
    occ_str = str(ctx.get("occasion") or source_attributes.formality).strip().lower()
    occ_f = formality_idx.get(occ_str, src_f)

    formality_match = 1.0 - abs(src_f - cand_f) / 4.0
    occasion_match = 1.0 - max(abs(occ_f - src_f), abs(occ_f - cand_f)) / 4.0

    src_season = source_attributes.season.strip().lower()
    cand_season = str(candidate.get("season") or "all_season").strip().lower()
    target_season = str(ctx.get("season") or src_season).strip().lower()

    if cand_season in {target_season, "all_season"} or target_season == "all_season":
        season_match = 0.95
    elif {cand_season, target_season} == {"summer", "winter"}:
        season_match = 0.15
    else:
        season_match = 0.68

    # Fabric-season weight fit
    if target_season == "summer" and (cand_fab in _HEAVY_WINTER_FABRICS or src_fab in _HEAVY_WINTER_FABRICS):
        fabric_season_fit = 0.15
    elif target_season == "winter" and cand_fab in _LIGHT_WARM_FABRICS and src_fab in _LIGHT_WARM_FABRICS:
        fabric_season_fit = 0.55
    else:
        fabric_season_fit = 0.90

    # Texture contrast
    if (src_fab in _ARTISANAL_FABRICS and cand_fab in _SYNTHETIC_FABRICS) or (
        cand_fab in _ARTISANAL_FABRICS and src_fab in _SYNTHETIC_FABRICS
    ):
        texture_contrast = 0.55
    elif src_fab != cand_fab:
        texture_contrast = 0.92
    else:
        texture_contrast = 0.78

    # Cultural coherence (allows common smart-casual crossovers like kurta + jeans/trousers)
    src_cult = classify_cultural_category(src_type)
    cand_cult = classify_cultural_category(cand_type)
    crossover_ok = {src_type, cand_type} in (
        {"kurta", "jeans"},
        {"kurta", "trousers"},
        {"kurta", "jacket"},
        {"dupatta", "dress"},
    )
    if src_cult == cand_cult or crossover_ok:
        cultural_coherence = 0.95
    elif {src_type, cand_type} & {"saree", "lehenga", "dhoti"} and {src_type, cand_type} & {"shorts", "blazer", "coat"}:
        cultural_coherence = 0.25
    else:
        cultural_coherence = 0.70

    emb_sim = float(candidate.get("embedding_similarity", 0.75))
    same_fab = 1.0 if src_fab == cand_fab else 0.0
    ceremonial_clash = 1.0 if (max(src_f, cand_f) >= 3 and min(src_f, cand_f) == 0) else 0.0

    vec = np.array(
        [
            color_harmony,
            silhouette_fit,
            1.0 if slot_ok else 0.0,
            formality_match,
            occasion_match,
            season_match,
            fabric_season_fit,
            texture_contrast,
            cultural_coherence,
            emb_sim,
            same_fab,
            ceremonial_clash,
        ],
        dtype=np.float32,
    )
    axis_scores = {
        "color_harmony_score": round(max(0.0, min(1.0, color_harmony)), 3),
        "texture_contrast_score": round(max(0.0, min(1.0, texture_contrast)), 3),
        "silhouette_score": round(max(0.0, min(1.0, silhouette_fit)), 3),
        "formality_score": round(max(0.0, min(1.0, 0.6 * formality_match + 0.4 * occasion_match)), 3),
        "season_score": round(max(0.0, min(1.0, 0.6 * season_match + 0.4 * fabric_season_fit)), 3),
    }
    return vec, axis_scores


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


class LearnedOutfitCompatibilityRanker(OutfitCompatibilityRanker):
    """Calibrated pure-NumPy pairwise outfit ranker backed by JSON weights or domain defaults."""

    def __init__(self, artifact_path: Path | None = None, *, artifact_dict: dict[str, Any] | None = None) -> None:
        self.artifact_path = artifact_path
        self._layers: list[tuple[np.ndarray, np.ndarray]] = []
        self._mean = np.zeros(len(FEATURE_NAMES), dtype=np.float32)
        self._std = np.ones(len(FEATURE_NAMES), dtype=np.float32)
        self._temperature = 1.0
        self.model_source = "domain_default_pairwise"

        payload: dict[str, Any] | None = artifact_dict
        if payload is None and artifact_path is not None and artifact_path.is_file():
            payload = json.loads(artifact_path.read_text(encoding="utf-8"))

        if payload is not None:
            feat_names = tuple(payload.get("feature_names", FEATURE_NAMES))
            if feat_names != FEATURE_NAMES:
                raise ValueError(f"Ranker artifact feature mismatch: expected {FEATURE_NAMES}, got {feat_names}")
            self._mean = np.asarray(payload["feature_mean"], dtype=np.float32)
            self._std = np.maximum(np.asarray(payload["feature_std"], dtype=np.float32), 1e-5)
            self._temperature = max(float(payload.get("temperature", 1.0)), 1e-4)
            self._layers = [
                (np.asarray(layer["weight"], dtype=np.float32), np.asarray(layer["bias"], dtype=np.float32))
                for layer in payload["layers"]
            ]
            self.model_source = str(payload.get("model_name", "learned_pairwise_ranker"))
        else:
            w = np.array([[_DEFAULT_LINEAR_WEIGHTS[name] for name in FEATURE_NAMES]], dtype=np.float32)
            b = np.array([_DEFAULT_BIAS], dtype=np.float32)
            self._layers = [(w, b)]

    def _predict_logit(self, features: np.ndarray) -> float:
        x = (features - self._mean) / self._std
        for idx, (weight, bias) in enumerate(self._layers):
            x = weight @ x + bias
            if idx < len(self._layers) - 1:
                # Smooth GELU activation for hidden MLP layers
                x = 0.5 * x * (1.0 + np.tanh(math.sqrt(2.0 / math.pi) * (x + 0.044715 * (x**3))))
        return float(x[0]) / self._temperature

    def score(
        self,
        source_attributes: AttributePrediction,
        source_fabric: FabricPrediction,
        candidate: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> OutfitCandidateScore:
        features, axis_scores = extract_outfit_pair_features(
            source_attributes,
            source_fabric,
            candidate,
            context=context,
        )
        logit = self._predict_logit(features)
        prob = round(_sigmoid(logit), 4)
        return OutfitCandidateScore(
            candidate_id=str(candidate["id"]),
            compatibility_score=prob,
            color_harmony_score=axis_scores["color_harmony_score"],
            texture_contrast_score=axis_scores["texture_contrast_score"],
            silhouette_score=axis_scores["silhouette_score"],
            formality_score=axis_scores["formality_score"],
            season_score=axis_scores["season_score"],
        )
