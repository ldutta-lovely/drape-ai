"""Curated global and South Asian complementary styling catalog for Phase 1."""

from __future__ import annotations

from typing import Any

COMPLEMENTARY_CATALOG: dict[str, list[dict[str, Any]]] = {
    "kurta": [
        {
            "id": "cat-kurta-churidar-linen",
            "title": "Breathable Artisanal Kurta Set",
            "items": [
                {"role": "bottom", "garment_type": "churidar", "color": "Ivory Cream", "fabric": "cotton", "notes": "Tapered ankle gathers balance a straight kurta hem."},
                {"role": "footwear", "garment_type": "mojari", "color": "Tan Leather", "fabric": "leather", "notes": "Grounded artisanal footwear."},
            ],
            "formality": "smart_casual",
            "season": "summer",
            "fabric": "cotton",
            "base_color_harmony": 0.91,
            "base_silhouette_fit": 0.90,
            "silhouette_reason": "Slim tapered churidar ankles elongate the straight-cut kurta hem without adding bulk.",
        },
        {
            "id": "cat-kurta-nehru-festive",
            "title": "Structured Heritage Layering",
            "items": [
                {"role": "outerwear", "garment_type": "nehru_jacket", "color": "Warm Oatmeal", "fabric": "tussar", "notes": "Mandarin collar frames the kurta neckline cleanly."},
                {"role": "bottom", "garment_type": "trousers", "color": "Off-White", "fabric": "linen", "notes": "Clean cropped trouser drape."},
            ],
            "formality": "festive",
            "season": "all_season",
            "fabric": "tussar",
            "base_color_harmony": 0.89,
            "base_silhouette_fit": 0.93,
            "silhouette_reason": "A structured sleeveless bandhgala/Nehru jacket defines the shoulders over a fluid kurta.",
        },
        {
            "id": "cat-kurta-palazzo-relaxed",
            "title": "Relaxed Handloom Daytime Pairing",
            "items": [
                {"role": "bottom", "garment_type": "palazzo", "color": "Sand Beige", "fabric": "khadi", "notes": "Wide-leg airflow complements breathable weave."},
                {"role": "layer", "garment_type": "dupatta", "color": "Muted Rust", "fabric": "muslin", "notes": "Featherlight drape adds vertical movement."},
            ],
            "formality": "casual",
            "season": "summer",
            "fabric": "khadi",
            "base_color_harmony": 0.87,
            "base_silhouette_fit": 0.88,
            "silhouette_reason": "Wide palazzo volume creates an easy A-line proportion that works well in warm climates.",
        },
    ],
    "saree": [
        {
            "id": "cat-saree-raw-silk-blouse",
            "title": "Classic Tailored Silk Contrast",
            "items": [
                {"role": "top", "garment_type": "blouse", "color": "Antique Gold", "fabric": "tussar", "notes": "Elbow-sleeve tailored cut anchors intricate pallu pleats."},
                {"role": "accessory", "garment_type": "potli", "color": "Ivory & Zari", "fabric": "silk", "notes": "Compact heirloom accent."},
            ],
            "formality": "festive",
            "season": "all_season",
            "fabric": "tussar",
            "base_color_harmony": 0.93,
            "base_silhouette_fit": 0.92,
            "silhouette_reason": "Fitted elbow-length blouse lines frame the draped pleats and keep shoulder proportions crisp.",
        },
        {
            "id": "cat-saree-cotton-contemporary",
            "title": "Minimalist Handloom Workday Drape",
            "items": [
                {"role": "top", "garment_type": "blouse", "color": "Charcoal Black", "fabric": "cotton", "notes": "High boat-neck matte cotton blouse lets the weave lead."},
                {"role": "footwear", "garment_type": "kolhapuri", "color": "Espresso Brown", "fabric": "leather", "notes": "Grounded flat silhouette."},
            ],
            "formality": "smart_casual",
            "season": "summer",
            "fabric": "cotton",
            "base_color_harmony": 0.90,
            "base_silhouette_fit": 0.89,
            "silhouette_reason": "A clean boat-neck cotton blouse balances the fluidity of saree pleats with crisp upper structure.",
        },
        {
            "id": "cat-saree-velvet-evening",
            "title": "Evening Reception Rich Drape",
            "items": [
                {"role": "top", "garment_type": "blouse", "color": "Deep Emerald", "fabric": "silk", "notes": "Jewel-toned structured bodice."},
                {"role": "outerwear", "garment_type": "shawl", "color": "Champagne", "fabric": "muslin", "notes": "Light evening shoulder layer."},
            ],
            "formality": "ceremonial",
            "season": "winter",
            "fabric": "silk",
            "base_color_harmony": 0.88,
            "base_silhouette_fit": 0.90,
            "silhouette_reason": "Structured bodice tailoring keeps heavy drape pleats anchored cleanly at the waist.",
        },
    ],
    "default": [
        {
            "id": "cat-default-smart-tailored",
            "title": "Balanced Everyday Tailored Look",
            "items": [
                {"role": "bottom", "garment_type": "trousers", "color": "Stone Khaki", "fabric": "cotton", "notes": "Neutral tapered chinos keep focus on the hero garment."},
                {"role": "footwear", "garment_type": "loafers", "color": "Chestnut Brown", "fabric": "leather", "notes": "Refined low-profile finish."},
            ],
            "formality": "smart_casual",
            "season": "all_season",
            "fabric": "cotton",
            "base_color_harmony": 0.89,
            "base_silhouette_fit": 0.90,
            "silhouette_reason": "A clean tapered trouser line balances upper volume and creates an uncluttered vertical profile.",
        },
        {
            "id": "cat-default-relaxed-linen",
            "title": "Warm-Weather Relaxed Texture Mix",
            "items": [
                {"role": "bottom", "garment_type": "trousers", "color": "Natural Ecru", "fabric": "linen", "notes": "Airy relaxed leg opening."},
                {"role": "outerwear", "garment_type": "overshirt", "color": "Olive Sage", "fabric": "handloom", "notes": "Unstructured breathable third piece."},
            ],
            "formality": "casual",
            "season": "summer",
            "fabric": "linen",
            "base_color_harmony": 0.87,
            "base_silhouette_fit": 0.86,
            "silhouette_reason": "Relaxed straight-leg proportions mirror an easy unstructured layer without feeling boxy.",
        },
        {
            "id": "cat-default-evening-blazer",
            "title": "Elevated Smart-Evening Pairing",
            "items": [
                {"role": "outerwear", "garment_type": "blazer", "color": "Midnight Charcoal", "fabric": "wool", "notes": "Adds crisp shoulder line and evening polish."},
                {"role": "bottom", "garment_type": "trousers", "color": "Slate Navy", "fabric": "cotton", "notes": "Monochrome dark lower frame."},
            ],
            "formality": "business_formal",
            "season": "spring_autumn",
            "fabric": "wool",
            "base_color_harmony": 0.88,
            "base_silhouette_fit": 0.91,
            "silhouette_reason": "Structured jacket lapels draw the eye upward and sharpen waist-to-shoulder proportions.",
        },
    ],
}

# Map regional/South Asian silhouettes to closest curated families
COMPLEMENTARY_CATALOG["lehenga"] = COMPLEMENTARY_CATALOG["saree"]
COMPLEMENTARY_CATALOG["salwar"] = COMPLEMENTARY_CATALOG["kurta"]
COMPLEMENTARY_CATALOG["anarkali"] = COMPLEMENTARY_CATALOG["kurta"]
COMPLEMENTARY_CATALOG["sherwani"] = COMPLEMENTARY_CATALOG["kurta"]
COMPLEMENTARY_CATALOG["dhoti"] = COMPLEMENTARY_CATALOG["kurta"]
COMPLEMENTARY_CATALOG["dupatta"] = COMPLEMENTARY_CATALOG["kurta"]
