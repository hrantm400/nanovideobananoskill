---
name: nanovideobananoskill
description: >-
  End-to-end story-to-video skill for Google Antigravity powered by Nano Banana 3
  (`image-generator`) with keyword-synced rapid shot switching, hybrid RGBA +
  local Depth-Anything-V2 ONNX 2.5D parallax, continuous single/multi-speaker TTS
  voiceover (free `edge-tts`, local `kittentts`/`kokoro`/`qwen3-tts`, or API-key
  `gemini-tts`/`elevenlabs`), 6 animated subtitle styles + Hook Title Card,
  cinema CC0 BGM + transition SFX with auto-ducking, unified Color Grading,
  fast 540p Draft & multi-core 60fps MP4 rendering, and an interactive Studio Web UI.
  Use whenever the user shares a story, dialogue, or concept and asks to create a
  dynamic multi-shot animated video, reel, or story with Nano Banana 3.
---

# NanoVideoBanano Skill

Turn a short story, dialogue, or concept into a **dynamic 60fps keyword-synced 2.5D parallax animated video** — switching to a fresh Nano Banana 3 visual on every key phrase (every 1.5–2.5s), giving **every single shot** real 3D parallax (4 RGBA layers on Hero shots + local `Depth-Anything-V2-Small` ONNX depth maps on rapid shots), cinema transition SFX, unified Color Grading, multi-speaker voices, animated subtitles, opening Hook Title Card, and a built-in **Studio Web UI**.

## Workflow

*(Below, `<SKILL_DIR>` is the directory containing this `SKILL.md`.)*

### Step 1 — Quick Interactive Interview (2–4 Questions)
Clarify any options the user did not specify:
1. **Visual style & format:** e.g. Anime twilight / Cyberpunk / Dark fantasy; `9:16` (Shorts/Reels, default), `16:9`, or `1:1`; optional **Hook Title Card** (`hook.title`).
2. **Pacing:** `dynamic` *(default — ~2.3s/shot)*, `hyper` *(~1.5s/shot)*, or `chill` *(~4.8s/scene)*.
3. **Voiceover (`tts`):** `edge-tts` (default free, supports `Role: text` multi-speaker lines), `kittentts` / `kokoro` / `qwen3-tts` (offline), `gemini-tts` (`GEMINI_API_KEY`), `elevenlabs` (`ELEVENLABS_API_KEY`), or `none`.
4. **Subtitles, Color Grade & Audio:** `karaoke_pop` / `anime_cinema` / `minimal_glass` / `neon_glow` / `bold_impact` / `typewriter_box`; `color_grade` (`anime_twilight`, `teal_orange`, `warm_cinema`, `cyber_neon`, `vintage_film`, `bw_noir`); CC0 `bgm.mood` + transition `sfx.enabled`.

### Step 2 — Initialize Project & Keyword-Beat Storyboard
Run [init_project.py](./scripts/init_project.py):

```bash
python3 "<SKILL_DIR>/scripts/init_project.py" \
  --title "<Title>" \
  --story "<Full continuous story or Role: line dialogue>" \
  --language "ru" \
  --aspect-ratio "9:16" \
  --pacing "dynamic" \
  --narration-mode "continuous" \
  --tts-provider "edge-tts" \
  --subtitle-style "karaoke_pop" \
  --bgm-mood "anime_twilight" \
  --base-dir "./nvb-projects"
```

Author **3 to 8 distinct shots** in `<project_dir>/project.json`, each with `trigger_word`, distinct `image_prompt` framing, `camera_preset`, `fx`, and `transition`. Configure `speakers` and `hook` when using multi-speaker dialogue or an opening title card. Save prompts in `<project_dir>/prompts.md`.

### Step 3 — Audio-First Continuous / Multi-Speaker Voiceover & Keyword Sync
Synthesize voiceover BEFORE rendering video so cuts snap `0.12s` ahead of each shot's `trigger_word`:

```bash
python3 "<SKILL_DIR>/scripts/tts_engine.py" --project "<project_dir>"
```

### Step 4 — Rate-Limited Nano Banana 3 Generation & Character Style Lock (Max 3 Concurrent)
1. **Character & Style Lock:** Generate the hero/opening visual first and save a clean reference copy to `assets/character_ref.png` (and style anchor prompt). Pass `assets/character_ref.png` as reference to **every** subsequent shot featuring the character so hair, outfit, and art style remain locked across angles.
2. Generate each shot's unique full-bleed base artwork via `invoke_subagent` (`TypeName: "image-generator"`) in batches of **max 3 concurrent calls**. Save into `scenes/scene_XX/layers/L1.png`.
3. **Hybrid Depth Budget:**
   - **Hero shots** (opening hook / climax): decompose into **3–4 native RGBA layers** (`L1` opaque plate + `L2..L4` true RGBA PNGs; NEVER mention green screen or solid-color fallback; enforce pixel-lock coordinates).
   - **Rapid keyword inserts**: keep as 1-layer `L1.png` and generate local 2.5D depth maps in Step 5 — zero extra Nano Banana 3 quota spent!
   - **Fail-fast:** On `HTTP 429` or `HTTP 503`, stop remaining batches immediately and report `<project_dir>/prompts.md`.

### Step 5 — Local 2.5D Depth Maps, Layer QA, CC0 BGM & Transition SFX
1. Compute local CPU `Depth-Anything-V2-Small` ONNX depth maps for 1-layer shots and inspect `<project_dir>/qa/qa_depth_maps.png`:
   ```bash
   python3 "<SKILL_DIR>/scripts/depth_engine.py" --project "<project_dir>"
   ```
2. Verify all scene layers and inspect `<project_dir>/qa/qa_layers_overview.png`:
   ```bash
   python3 "<SKILL_DIR>/scripts/verify_project.py" --project "<project_dir>"
   ```
3. Generate CC0 BGM and transition-aligned CC0 SFX (`whoosh`, `zoom_punch_hit`, `light_leak_shimmer`, `hook_intro_chime`):
   ```bash
   python3 "<SKILL_DIR>/scripts/bgm_engine.py" --project "<project_dir>"
   python3 "<SKILL_DIR>/scripts/sfx_engine.py" --project "<project_dir>"
   ```

### Step 6 — Preflight QA, Fast Draft Check & Multi-Core 60fps Render
1. Run Smart Preflight QA to catch missing depth maps, unmatched `trigger_word`s, opaque layers, or safe-zone collisions before rendering:
   ```bash
   python3 "<SKILL_DIR>/scripts/preflight.py" --project "<project_dir>"
   ```
2. Optional fast preview (`540p`, `30 fps`, seconds) to verify pacing, cuts, hook title, and audio mix:
   ```bash
   python3 "<SKILL_DIR>/scripts/render_video.py" --project "<project_dir>" --quality draft
   ```
3. Final multi-core `60fps` MP4 with Color Grading, Film Grain, Hook Title, Subtitles (`.srt`/`.ass`), and 3-bus audio mix:
   ```bash
   python3 "<SKILL_DIR>/scripts/render_video.py" --project "<project_dir>" --quality final
   ```

Visually inspect `<project_dir>/qa/qa_video_keyframes.png` and deliver links to `output/final_video_60fps.mp4`, `output/subtitles.srt`, `output/subtitles.ass`, `qa/qa_depth_maps.png`, `qa/qa_video_keyframes.png`, and `prompts.md`.

### Step 7 — Interactive Studio Web UI
Launch the zero-dependency Studio Web UI (`http://127.0.0.1:8765`):

```bash
python3 "<SKILL_DIR>/scripts/studio_ui.py" --project "<project_dir>" --port 8765
```
