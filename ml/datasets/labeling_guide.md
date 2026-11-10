# Annotator Labeling Guide — South Asian Garments & Textile Quality

## 1. Distinguishing Key Indian Handlooms (Macro Inspection)
- **Khadi**: Hand-spun slub irregularities of varying thickness along both warp and weft; soft matte handfeel.
- **Muslin (Mulmul / Bengal Muslin)**: Ultra-fine high-count translucent cotton weave; crisp light halo on macro edges.
- **Jamdani**: Discontinuous supplementary weft motifs woven directly into translucent muslin/cotton base — motif edges blend into the warp without long floating threads on the reverse (unless cutwork).
- **Tussar Silk**: Golden-beige natural wild silk with characteristic short crisp slubs and dry-textured sheen.
- **Murshidabad Silk**: Lightweight mulberry silk with smooth fine grain, subtle fluid drape, often block-printed or kantha-worked.
- **Banarasi**: Dense brocade or katan silk with metallic zari or resham interlocking patterns; inspect reverse side for `kadwa` vs `cutwork` floats.

## 2. Quality Grading Checklist
1. **Do NOT assign 5/5 weave density without checking the `macro_image_path`.** If only a wide shot exists, mark `quality_confidence_flag = low_no_macro`.
2. **Handloom irregularity != defect**: Natural khadi/tussar slubs are normal weave character — do not penalize `stitching` or `weave_density` for characteristic hand-spun texture.
3. **Care Label Ground Truth**: Transcribe exact fiber composition verbatim from `label_image_path` into `label_fiber_text` and normalize into JSON percentages.
4. **Privacy & Consent**: Strip all EXIF GPS tags prior to uploading to annotation storage; record `consent_release_id` for any worn photos.
