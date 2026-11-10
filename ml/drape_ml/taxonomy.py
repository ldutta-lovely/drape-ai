"""Canonical garment, South Asian textile, and quality taxonomy for DrapeAI."""

from __future__ import annotations

SOUTH_ASIAN_GARMENTS: tuple[str, ...] = (
    "saree",
    "kurta",
    "lehenga",
    "salwar",
    "dhoti",
    "dupatta",
    "blouse",
    "sherwani",
    "churidar",
    "anarkali",
)

GLOBAL_GARMENTS: tuple[str, ...] = (
    "shirt",
    "t_shirt",
    "trousers",
    "jeans",
    "dress",
    "jacket",
    "blazer",
    "skirt",
    "sweater",
    "coat",
    "shorts",
    "scarf",
)

GARMENT_TYPES: tuple[str, ...] = SOUTH_ASIAN_GARMENTS + GLOBAL_GARMENTS

SOUTH_ASIAN_TEXTILES: tuple[str, ...] = (
    "khadi",
    "muslin",
    "tussar",
    "murshidabad_silk",
    "handloom",
    "banarasi",
    "jamdani",
    "chanderi",
    "kanjeevaram",
)

GLOBAL_TEXTILES: tuple[str, ...] = (
    "cotton",
    "linen",
    "silk",
    "wool",
    "denim",
    "polyester",
    "viscose",
    "rayon",
    "nylon",
    "cashmere",
    "velvet",
    "chiffon",
    "georgette",
)

FABRIC_TYPES: tuple[str, ...] = SOUTH_ASIAN_TEXTILES + GLOBAL_TEXTILES

PATTERNS: tuple[str, ...] = (
    "solid",
    "striped",
    "checked",
    "floral",
    "block_print",
    "ikat",
    "brocade",
    "jamdani_motif",
    "bandhani",
    "paisley",
    "geometric",
    "embroidered",
)

FORMALITY_LEVELS: tuple[str, ...] = (
    "casual",
    "smart_casual",
    "business_formal",
    "festive",
    "ceremonial",
)

SEASONS: tuple[str, ...] = (
    "summer",
    "monsoon",
    "winter",
    "spring_autumn",
    "all_season",
)

QUALITY_DIMENSIONS: tuple[str, ...] = (
    "weave_density",
    "pilling",
    "stitching",
    "drape",
    "sheen",
    "wrinkle_tendency",
    "durability",
    "expected_wash_life",
)

EMBEDDING_DIM: int = 768


def classify_cultural_category(garment_type: str) -> str:
    """Return 'south_asian' when the garment type belongs to South Asian attire."""
    return "south_asian" if garment_type in SOUTH_ASIAN_GARMENTS else "global"
