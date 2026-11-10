"""Fabric-specific garment care guidance covering global and South Asian textiles."""

from __future__ import annotations

from app.schemas.garment import CareGuidance

CARE_RULES: dict[str, dict] = {
    "khadi": {
        "washing": "Hand wash gently in cold water (<=30°C) using mild pH-neutral detergent; avoid harsh scrubbing or wringing.",
        "drying": "Reshape while damp and dry flat or hang in shade away from direct sunlight to prevent indigo/natural dye fade.",
        "ironing": "Steam or press on medium-high cotton setting while slightly damp for crisp handspun finish.",
        "storage": "Store folded in a breathable cotton muslin cover; avoid plastic bags.",
        "special_warnings": ["Natural dyes may bleed during first 2–3 washes; wash separately.", "Avoid tumble drying to prevent uneven shrinkage."],
    },
    "muslin": {
        "washing": "Gentle cold hand wash only; soak briefly (<10 min) with mild liquid cleanser without optical brighteners.",
        "drying": "Press excess water in a clean towel and line dry in shade; never twist or wring fine Bengal muslin.",
        "ironing": "Press on low-medium cotton heat over a damp pressing cloth.",
        "storage": "Fold loosely wrapped in unbleached cotton cloth; refold every few months.",
        "special_warnings": ["Ultra-fine yarns snag easily on zippers or jewelry; wash in a mesh bag if machine delicate cycle is used."],
    },
    "jamdani": {
        "washing": "Dry clean recommended for silk-blend or zari Jamdani; pure cotton Jamdani may be cold hand-washed with mild soap.",
        "drying": "Dry flat in shade over a cotton sheet without wringing supplementary weft motifs.",
        "ironing": "Iron on reverse at low-to-medium heat using a protective cotton cloth.",
        "storage": "Wrap in soft mulmul/muslin away from moisture; avoid wire hangers which stretch extra-weft motifs.",
        "special_warnings": ["Never brush or scrub discontinuous jamdani motifs.", "Keep away from perfume sprays directly on motifs."],
    },
    "banarasi": {
        "washing": "Strict specialist dry clean only; never water-wash pure katan silk or metallic zari weaves.",
        "drying": "Air out in indirect shade for 1–2 hours after wear before folding.",
        "ironing": "Steam lightly on reverse at lowest silk setting with a cotton pressing cloth; never touch hot iron directly to zari.",
        "storage": "Fold with zari facing inward inside breathable muslin bags; refold every 3–4 months along alternate creases.",
        "special_warnings": ["Avoid naphthalene balls directly against zari (can tarnish silver/gold threads); use dried neem leaves or silica packets indirectly."],
    },
    "tussar": {
        "washing": "Dry clean first few times; subsequent washes may be quick cold hand wash with mild silk shampoo if unembroidered.",
        "drying": "Pat dry in towel and dry in complete shade; direct UV embrittles wild tussar fibers.",
        "ironing": "Press on reverse at low silk setting while lightly misted.",
        "storage": "Store flat in breathable cotton bag; avoid damp closets.",
        "special_warnings": ["Do not soak tussar silk; prolonged water exposure softens natural sericin crispness."],
    },
    "murshidabad_silk": {
        "washing": "Dry clean preferred for printed or kantha-worked pieces; plain mulberry silk may be cold hand-washed gently.",
        "drying": "Shade dry only without twisting.",
        "ironing": "Low silk setting on reverse side while slightly damp.",
        "storage": "Fold with acid-free tissue or soft mulmul.",
        "special_warnings": ["Avoid spot-rubbing wet stains, which can create water rings on fine mulberry silk."],
    },
    "handloom": {
        "washing": "Cold hand wash separately in mild detergent; avoid spin cycles above 400 RPM.",
        "drying": "Line dry in shade to preserve natural slub structure and artisanal dyes.",
        "ironing": "Medium heat with light steam.",
        "storage": "Fold in cool, dry, ventilated wardrobe.",
        "special_warnings": ["Color fastness varies across artisanal hand-dyed batches; perform a damp white-cloth spot check before first wash."],
    },
    "silk": {
        "washing": "Dry clean or cold delicate hand wash using silk-safe pH-neutral wash.",
        "drying": "Roll in clean towel to absorb moisture; dry flat in shade.",
        "ironing": "Low silk setting on reverse without high direct steam.",
        "storage": "Padded hanger or breathable muslin fold out of direct sunlight.",
        "special_warnings": ["Never bleach or tumble dry."],
    },
    "cotton": {
        "washing": "Machine wash cold or warm (30–40°C) on gentle cycle with similar colors.",
        "drying": "Line dry in shade or tumble dry low; remove promptly to minimize creasing.",
        "ironing": "Medium-high cotton setting with steam.",
        "storage": "Fold or hang on wide wooden hangers.",
        "special_warnings": ["Dark dyed cottons retain color longest when washed inside-out in cold water."],
    },
    "linen": {
        "washing": "Cool gentle machine or hand wash (<=30°C) with mild liquid detergent; avoid overloading drum.",
        "drying": "Line dry slightly damp; avoid high-heat tumble drying which causes shrinkage and stiffness.",
        "ironing": "High steam press while damp for crisp drape, or embrace relaxed natural texture.",
        "storage": "Hang on broad hangers or roll gently to soften crease lines.",
        "special_warnings": ["Avoid chlorine bleach, which weakens bast flax fibers."],
    },
    "denim": {
        "washing": "Wash infrequently inside-out in cold water (<=30°C) with mild detergent to preserve indigo and elastane recovery.",
        "drying": "Hang dry by waistband in shade; avoid hot dryers.",
        "ironing": "Warm iron inside-out only if needed.",
        "storage": "Hang by belt loops or fold neatly.",
        "special_warnings": ["Indigo dye may crock onto light-colored upholstery or tops initially."],
    },
    "wool": {
        "washing": "Hand wash cold (<=20°C) with lanolin wool wash or dry clean; never agitate to prevent felting.",
        "drying": "Reshape flat on a dry towel away from radiators or direct sun.",
        "ironing": "Low wool steam press using damp cloth.",
        "storage": "Fold cleanly (never hang heavy knits) in cedar/lavender-protected breathable bag.",
        "special_warnings": ["Allow 24 hours rest between wears for natural keratin fiber recovery."],
    },
}

DEFAULT_CARE = {
    "washing": "Cold gentle wash (<=30°C) inside-out with mild detergent; verify stitched care label if available.",
    "drying": "Dry flat or hang in shade away from direct heat.",
    "ironing": "Use low-to-medium heat on reverse side first to test finish.",
    "storage": "Store clean and completely dry in a cool, ventilated closet.",
    "special_warnings": ["Without a verified care label, test an inconspicuous hem before wet washing."],
}


def build_care_guidance(
    primary_fabric: str,
    ocr_care_symbols: list[str] | None = None,
    extra_notes: list[str] | None = None,
) -> CareGuidance:
    key = primary_fabric.lower().strip()
    if key in {"chanderi", "kanjeevaram"}:
        rule = CARE_RULES["banarasi"] if key == "kanjeevaram" else CARE_RULES["jamdani"]
    else:
        rule = CARE_RULES.get(key, DEFAULT_CARE)

    warnings = list(rule["special_warnings"])
    if ocr_care_symbols:
        warnings.append(f"Detected care-label cues: {', '.join(ocr_care_symbols)}.")
    if extra_notes:
        for note in extra_notes:
            if note and note not in warnings:
                warnings.append(note)

    return CareGuidance(
        washing=rule["washing"],
        drying=rule["drying"],
        ironing=rule["ironing"],
        storage=rule["storage"],
        special_warnings=warnings,
        fabric_basis=key,
    )
