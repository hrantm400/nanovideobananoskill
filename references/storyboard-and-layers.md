# Storyboard, Pacing, Camera & Hybrid Layer Guide

## 1. Dynamic Keyword Shot-Switching & Hybrid Depth Budget
To prevent static boredom, switch to a **genuinely new visual shot every 1.5–2.5 seconds** on key narrative words (`trigger_word`):
- **Pacing presets (`pacing`):**
  - `dynamic` *(default)*: ~2.3s per shot, `0.38s` kinetic transitions, `1.15×` camera energy.
  - `hyper`: ~1.5s per shot, `0.26s` transitions, `1.45×` camera energy (ideal for fast hooks/Shorts).
  - `chill`: ~4.8s per scene, `0.65s` transitions, `0.75×` gentle drift.
- **Narration modes (`narration_mode`):**
  - `continuous` *(default)*: synthesizes the whole `story` in one natural vocal pass (`audio/narration_full.wav`) and snaps shot cuts `0.12s` ahead of each scene's `trigger_word`.
  - `per_scene`: synthesizes each scene's `narration` independently.
- **Hybrid Depth Budget:**
  - **Hero shots** (opening hook, emotional climax, final reveal): 3–4 native RGBA Nano Banana 3 layers (`L1` opaque plate + `L2..L4` RGBA cutouts).
  - **Rapid keyword inserts** (1.5–2.3s): 1–2 layers (`L1.png`, optional `scale_breathe` / `drift_x` / `drift_y`) animated via kinetic camera motion, particles, and whip/zoom transitions.
- **Shot variety rule:** Never reuse the same composition back-to-back. Alternate camera angles: wide establishing → close-up eyes/face → low-angle sky/branches → silhouette/backlit prop → horizon reveal.

## 2. 10 Kinetic Camera Presets (`camera_preset`)
- `punch_dolly_in` / `punch_dolly_out` — ease-out cubic push-in or pull-back reveal
- `whip_pan_left` / `whip_pan_right` — smooth lateral pan sweep with yaw rotation
- `crane_up` / `crane_down` — vertical crane rise or drop with pitch tilt
- `orbit_left` / `orbit_right` — orbital arc around the subject
- `cinematic_sweep` — classic figure-8 parallax sweep
- `handheld_alive` — organic multi-harmonic breathing camera drift

## 3. 9 Smooth Transitions (`transition`)
- `zoom_punch` — fast outgoing zoom-in dissolving into ease-out incoming landing
- `whip_left` / `whip_right` / `whip_up` — directional motion-blurred whip slide
- `light_leak` — warm golden-coral optical bloom transition
- `zoom_fade`, `crossfade`, `dip_black`, `cut`

## 4. Nano Banana 3 (`image-generator`) Native RGBA Rules
- **Batch cap:** Max **3 concurrent** `image-generator` calls per batch.
- **No green screen:** Never mention `#00FF00` or solid background fallbacks. Request:
  `Output a PNG with a 100% true transparent alpha background (no solid color fill, no white background, no black background, no checkerboard pattern).`
- **Pixel-lock:** Always include:
  `Preserve the exact original framing, perspective, lighting, brushwork, and exact pixel coordinates—do not crop, zoom, pan, add borders, or shift any element.`
