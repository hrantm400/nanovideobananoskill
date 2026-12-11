# Storyboard, Camera & Nano Banana 3 Layer Guide

## 1. Multi-Scene Storyboard Structure (`project.json`)
Keep stories punchy: **2–6 scenes** (typically 4–10 seconds each). Every scene needs:
- `narration`: natural spoken sentence(s) sized to ~8–20 words per scene.
- `image_prompt`: clear visual brief specifying full-bleed framing (`NO borders, NO watermarks, NO text`) and 3–4 separated depth planes.
- `camera_preset`: one of:
  - `cinematic_sweep` — graceful lateral + slight forward parallax arc (default)
  - `dolly_in` — steady dramatic push-in toward the hero
  - `dolly_out` — slow pull-back reveal
  - `orbit_left` / `orbit_right` — smooth lateral orbital parallax
  - `gentle_float` — subtle ambient breathing drift
- `depth_intensity`: `low` (`base_zoom: 1.10`), `medium` (`1.15`, default), or `high` (`1.22`).
- `fx`: `{"type": "fairy_motes" | "petals" | "embers" | "stars" | "rain" | "none", "count": 32, "seed": 42}`.
- `transition`: `"crossfade"` (0.6s default), `"dip_black"`, `"zoom_fade"`, or `"cut"`.

## 2. Nano Banana 3 (`image-generator`) Native RGBA Rules
- **Batch cap:** Never launch more than **3 concurrent** `image-generator` subagents. Wait for all 3 to complete before starting the next batch.
- **Layer count per scene:** Usually **3–4 layers**:
  - `L1` (`z: 2400`, `blur_sigma: 1.0`, opaque): Far sky/horizon/city/room with all mid/foreground objects removed and seamlessly inpainted.
  - `L2` (`z: 1450`, native RGBA): Midground architecture, landscape ridge, or secondary props.
  - `L3` (`z: 920`, native RGBA): Hero character / focal object with subtle `bob_y` / `rot_deg` micro-motion.
  - `L4` (`z: 620`, native RGBA): Extreme foreground framing (branches, grass, sparks, railings) naturally occluding lower edges so feet never slide.
- **No green screen:** Never mention `#00FF00` or solid background fallbacks. Use:
  `Output a PNG with a 100% true transparent alpha background (no solid color fill, no white background, no black background, no checkerboard pattern).`
- **Pixel-lock:** Every layer prompt must include:
  `Preserve the exact original framing, perspective, lighting, brushwork, and exact pixel coordinates—do not crop, zoom, pan, add borders, or shift any element.`
