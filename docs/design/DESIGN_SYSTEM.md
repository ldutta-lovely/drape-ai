# DrapeAI Editorial Design System

> **Mood:** An independent fashion magazine meets a precision textile tool — textile swatch books, tailor's chalk marks, hang tags, and stitched edges.  
> **Scope:** Shared visual & motion specification across **Web Studio** (`web/src/`) and **Flutter Mobile** (`mobile/lib/`).

---

## 1. Color Tokens & WCAG AA Contrast Matrix

Light mode is the default editorial surface; Dark mode is a deep-indigo textile archival variant (never a CSS invert).

### Named Palette

| Token | Hex | Role |
| :--- | :--- | :--- |
| **Bone** | `#F4EFE6` | Light canvas background |
| **Linen** | `#EAE3D5` | Swatch cards, elevated surfaces |
| **Ink Indigo** | `#1B1F3B` | Primary text (light), primary canvas (dark) |
| **Deep Atelier** | `#252A4A` | Elevated card surface (dark) |
| **Indigo Mid** | `#3D4D9A` | Secondary headings, radar charts, indigo textile references |
| **Marigold** | `#E9A93B` | **Single bright accent** (CTAs, active states, max 1–2 per screen) |
| **Madder** | `#B5473A` | Skip/dislike, retake/warning badges (used sparingly) |
| **Madder Ink** | `#9B392E` | Small Madder text on Linen when `>= 4.5:1` is needed |
| **Sage** | `#8FA58B` | Positive confirmation (saved, worn, high confidence) |
| **Mist** | `#C9C6DD` | 1px borders, dividers, stitched motif, disabled states |

**Hard Surface Rules:**
- Maximum 1–2 `Marigold` elements per viewport.
- Zero neon colors, zero purple-to-blue gradients, zero glassmorphism, zero heavy drop shadows (use `1px Mist` borders and Bone/Linen tonal layering).
- Subtle fabric weave texture overlay stays `< 4%` opacity (`rgba(27, 31, 59, 0.035)`).

### Verified WCAG AA Contrast Pairs

| Foreground | Background | Ratio | Compliance |
| :--- | :--- | :--- | :--- |
| `Ink Indigo #1B1F3B` | `Bone #F4EFE6` | **14.04:1** | AA & AAA Normal |
| `Ink Indigo #1B1F3B` | `Linen #EAE3D5` | **12.60:1** | AA & AAA Normal |
| `Indigo Mid #3D4D9A` | `Bone #F4EFE6` | **6.72:1** | AA Normal |
| `Indigo Mid #3D4D9A` | `Linen #EAE3D5` | **6.03:1** | AA Normal |
| `Ink Indigo #1B1F3B` | `Marigold #E9A93B` | **7.81:1** | AA & AAA Normal *(required instead of white)* |
| `Ink Indigo #1B1F3B` | `Sage #8FA58B` | **6.07:1** | AA Normal *(required instead of white)* |
| `Madder #B5473A` | `Bone #F4EFE6` | **4.67:1** | AA Normal |
| `White #FFFFFF` | `Madder #B5473A` | **5.35:1** | AA Normal *(for filled Madder badges/buttons)* |
| `Bone #F4EFE6` | `Ink Indigo #1B1F3B` | **14.04:1** | AA & AAA Dark Canvas |
| `Bone #F4EFE6` | `Deep Atelier #252A4A` | **12.15:1** | AA & AAA Dark Surface |
| `Mist #C9C6DD` | `Ink Indigo #1B1F3B` | **9.65:1** | AA Secondary Text (Dark) |
| `Marigold #E9A93B` | `Ink Indigo #1B1F3B` | **7.81:1** | AA & AAA Accent (Dark) |
| `Sage #8FA58B` | `Ink Indigo #1B1F3B` | **6.07:1** | AA Accent (Dark) |

> **Contrast Guardrails:** Never place `#FFFFFF` text on `Marigold` (`2.06:1`) or `Sage` (`2.65:1`). Always use `Ink Indigo #1B1F3B` foregrounds on Marigold CTAs and Sage status pills. Keep `Mist #C9C6DD` strictly for borders/dividers on light backgrounds (`1.45:1`).

---

## 2. Typography Scale

- **Display / Editorial Serif:** `Fraunces` (fallback: `Cormorant Garamond`, `Georgia`) for titles, numeric quality scores, and garment headings.
- **Body / UI Sans:** `DM Sans` (fallback: `Plus Jakarta Sans`, system sans) for UI controls, body copy, and chips.
- **Numeric Precision:** `tabular-nums` (`font-variant-numeric: tabular-nums`) on all scores, confidence percentages, fabric blend ratios, and timings.
- **Casing:** Sentence case across all headings, buttons, and tabs. Tiny `11px` eyebrow metadata labels may use uppercase with `+8%` (`0.08em`) tracking.

| Token | Size / Line | Family | Weight | Usage |
| :--- | :--- | :--- | :--- | :--- |
| `display` | `32px / 38px` | Fraunces | `600–700` | Screen titles, hero garment names, big scores |
| `title` | `22px / 28px` | Fraunces | `600` | Section titles, primary fabric labels |
| `heading` | `17px / 23px` | DM Sans | `600` | Card headers, modal headings |
| `body` | `15px / 22px` | DM Sans | `400–500` | Descriptions, care instructions, notes |
| `caption` | `12px / 16px` | DM Sans | `500` | Badges, chips, metadata (`11px` uppercase `+0.08em` micro-eyebrows) |

---

## 3. Shape, Spacing & Iconography

- **4pt Spacing Scale:** `4, 8, 12, 16, 20, 24, 32, 40, 48`. Generous breathing room inside swatch cards (`20–24px` padding).
- **Corner Radii System:**
  - `12px`: chips, buttons, form inputs, color swatches
  - `20px`: swatch cards, garment cards, scan panels
  - `28px`: bottom sheets, full-width drawers, onboarding panels
- **Icons:** Single consistent `1.5px` stroke line icon set (`lucide-react` on Web, Lucide/Phosphor on Mobile). Zero emoji icons.
- **Signature Detail — Stitched Swatch Card:** Garment imagery sits inside a `Linen` swatch card (`20px` radius) framed by a `1px` solid `Mist` outer edge and a dashed `1px` `Mist` inner stitch line inset by `6px`. Reused strictly on garment swatch cards, the scan frame, and exported lookbook cards.

### Microcopy Guidelines
- Warm, concise, atelier-voiced copy: `"Reading the weave…"` rather than `"Processing…"`.
- Every ML-derived fabric, blend, or quality rating explicitly retains an `"estimated"` badge/caption.

---

## 4. Motion Tokens & Reduced-Motion Rules

| Token | Duration | Curve / Physics | Usage |
| :--- | :--- | :--- | :--- |
| `micro` | `180ms` (`150–250ms`) | `cubic-bezier(0.22, 1, 0.36, 1)` | Button press, chip toggle, stamp fade (`>40px`) |
| `standard` | `340ms` (`300–400ms`) | Spring (`stiffness: 320, damping: 28`) | Card settle, stitched border draw, accordion reveal |
| `reveal` | `580ms` (`500–700ms`) | `easeOutCubic` (`cubic-bezier(0.33, 1, 0.68, 1)`) | Fast/Deep result stagger (`80ms`, `+12px` lift), radar draw |

- **Accessibility (`prefers-reduced-motion` / `MediaQuery.disableAnimations`):** Preserve layout and state transitions, collapse motion durations (`<= 80ms`), disable parallax zoom, blur halos, and velocity hanger sways.

---

## 5. Component Inventory & Screen Architecture

### Core Shared Components
1. **SwatchCard (`SwatchFrame`)**: Linen surface with `6px` inset dashed `1px Mist` stitch frame and subtle `isSaved` stitch-draw transition.
2. **RadarChart (8-Axis Quality & 5-Axis Compatibility)**: Pure SVG (Web) / `CustomPainter` (Mobile) chart drawing outward with confidence-aware edge sharpness and accessible axis descriptions.
3. **SegmentationInspector**: Interactive split-wipe / overlay toggle contrasting the original garment photo with the foreground mask.
4. **ClosetAnalyticsStrip**: Client-derived swatch palette, fiber mix bar, seasonal balance, and capsule gap callout.
5. **MotionPrimitives**: Staggered reveal wrappers, expandable `Why this works` accordion chips, and stitched save confirmation.

### Implementation Status & Phasing
- **Web Studio (`web/src/`):** Implemented with live Vitest + Vite verification using [index.css](file:///E:/drapeai/web/src/index.css), [RadarChart.tsx](file:///E:/drapeai/web/src/components/RadarChart.tsx), [ScanResultsView.tsx](file:///E:/drapeai/web/src/components/ScanResultsView.tsx), [OutfitCard.tsx](file:///E:/drapeai/web/src/components/OutfitCard.tsx), and [WardrobePage.tsx](file:///E:/drapeai/web/src/pages/WardrobePage.tsx).
- **Flutter Mobile (`mobile/lib/`):** Pending reference HTML prototypes (`docs/design/drapeai-prototype.html` and `docs/design/drapeai-scroll-prototype.html`) and a local Flutter SDK + Android profile target before implementing `/mobile/lib/core/motion/`, theme extensions, sliver results, spotlight carousel, swipe deck, and golden tests.
