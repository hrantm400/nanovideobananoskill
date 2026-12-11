# Storyboard, Pacing, Depth-Map, Color & Layer Guide

## 1. Dynamic Keyword Shot-Switching & Hybrid Depth Budget
- **Pacing presets (`pacing`):** `dynamic` *(~2.3s/shot, default)*, `hyper` *(~1.5s/shot)*, `chill` *(~4.8s/scene)*.
- **Narration modes (`narration_mode`):**
  - `continuous` *(default)*: synthesizes the whole story (or `Speaker: line` dialogue) into `audio/narration_full.wav` and snaps shot cuts `0.12s` ahead of each shot's `trigger_word`.
  - `per_scene`: synthesizes each scene independently.
- **Hybrid 2.5D Depth Budget (3–4× Quota Savings):**
  - **Hero shots:** 3–4 native RGBA Nano Banana 3 layers (`L1` opaque plate + `L2..L4` RGBA cutouts).
  - **Rapid keyword shots:** 1-layer `L1.png` + `scripts/depth_engine.py` (`Depth-Anything-V2-Small` ONNX on CPU) producing `depth_map.png` for real foreground-vs-background `cv2.remap` 2.5D parallax without spending extra Nano Banana 3 calls!

## 2. Character & Style Lock
Save your first character key visual to `<project_dir>/assets/character_ref.png` and pass it as a reference image to every subsequent character shot, keeping a consistent lighting/art-style anchor across all prompts. Add a matching `video.color_grade` (`anime_twilight`, `teal_orange`, `warm_cinema`, `cyber_neon`, `vintage_film`, `bw_noir`) + `film_grain` (`0.012`) to unify tone across every cut.

## 3. 10 Kinetic Cameras & 9 Smooth Transitions
- **Cameras:** `punch_dolly_in`, `punch_dolly_out`, `whip_pan_left`, `whip_pan_right`, `crane_up`, `crane_down`, `orbit_left`, `orbit_right`, `cinematic_sweep`, `handheld_alive`.
- **Transitions:** `zoom_punch`, `whip_left`, `whip_right`, `whip_up`, `light_leak`, `zoom_fade`, `crossfade`, `dip_black`, `cut`.

## 4. Nano Banana 3 (`image-generator`) Native RGBA Rules
- **Batch cap:** Max **3 concurrent** calls per batch.
- **No green screen:** Never mention `#00FF00` or solid background fallbacks. Request `100% true transparent alpha background (no solid color fill, no white background, no black background, no checkerboard pattern)` and `Preserve exact original framing, perspective, lighting, brushwork, and exact pixel coordinates—do not crop, zoom, pan, add borders, or shift any element.`
