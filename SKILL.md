---
name: nanovideobananoskill
description: >-
  End-to-end story-to-video skill for Google Antigravity powered by Nano Banana 3
  (`image-generator`) with keyword-synced rapid shot switching, hybrid 2.5D RGBA
  parallax animation, continuous multi-provider TTS voiceover (free `edge-tts`,
  local `kittentts`/`kokoro`/`qwen3-tts`, or API-key `gemini-tts`/`elevenlabs`),
  6 animated subtitle styles with `.srt`/`.ass` export, royalty-free CC0 BGM with
  auto-ducking, and an interactive local Studio Web UI. Use whenever the user shares
  a story, script, or concept and asks to create a dynamic multi-shot animated
  video, reel, or story with Nano Banana 3, voiceover, subtitles, music, or UI.
---

# NanoVideoBanano Skill

Turn a short story, prompt, or concept into a **dynamic 60fps keyword-synced 2.5D parallax animated video** — changing to a fresh Nano Banana 3 visual on every key phrase (every 1.5–2.5s in `dynamic`/`hyper` mode) with seamless continuous voiceover, 10 kinetic cameras, 9 whip/zoom/light-leak transitions, animated subtitles, royalty-free BGM with auto-ducking, and a built-in **Studio Web UI**.

## Workflow

*(Below, `<SKILL_DIR>` is the directory containing this `SKILL.md`.)*

### Step 1 — Quick Interactive Interview (2–4 Questions)
Before generating assets, quickly clarify any options the user did not specify:
1. **Visual style & format:** e.g. Anime twilight / Cyberpunk / Dark fantasy; `9:16` (Shorts/Reels, default), `16:9`, or `1:1`.
2. **Pacing:** `dynamic` *(default — new shot every ~2.3s synced to keywords)*, `hyper` *(~1.5s rapid cuts)*, or `chill` *(~4.8s cinematic scenes)*.
3. **Voiceover (`tts`):** `edge-tts` (default free, zero keys, `WordBoundary` timestamps), `kittentts` / `kokoro` / `qwen3-tts` (offline), `gemini-tts` (`GEMINI_API_KEY`), `elevenlabs` (`ELEVENLABS_API_KEY`), or `none`.
4. **Subtitle style (`subtitles.style`) & BGM (`bgm.mood`):** `karaoke_pop` (default), `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, `typewriter_box`; CC0 BGM (`anime_twilight`, `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`, custom file/URL, `gemini-lyria`, or off).

### Step 2 — Initialize Project & Keyword-Beat Storyboard
Run [init_project.py](./scripts/init_project.py):

```bash
python3 "<SKILL_DIR>/scripts/init_project.py" \
  --title "<Title>" \
  --story "<Full continuous story text>" \
  --language "ru" \
  --aspect-ratio "9:16" \
  --pacing "dynamic" \
  --narration-mode "continuous" \
  --tts-provider "edge-tts" \
  --subtitle-style "karaoke_pop" \
  --bgm-mood "anime_twilight" \
  --base-dir "./nvb-projects"
```

Author **3 to 8 distinct shots** in `<project_dir>/project.json`, each with a `trigger_word` (the spoken keyword where that shot lands), distinct `image_prompt` framing (wide → close-up → low-angle → detail → silhouette → horizon), varied `camera_preset`, `fx`, and `transition`. Consult [storyboard-and-layers.md](./references/storyboard-and-layers.md) for the Hybrid Depth Budget, 10 kinetic cameras, and 9 transitions. Save human-readable prompts in `<project_dir>/prompts.md`.

### Step 3 — Audio-First Continuous Voiceover & Keyword Alignment
Synthesize the full story in one seamless natural vocal pass BEFORE rendering video so every visual cut snaps `0.12s` ahead of its `trigger_word`:

```bash
python3 "<SKILL_DIR>/scripts/tts_engine.py" --project "<project_dir>"
```

See [tts-providers.md](./references/tts-providers.md) for voice IDs, `.env.local` key loading, and `--align-only` / `--check` commands.

### Step 4 — Rate-Limited Nano Banana 3 Generation & Hybrid Depth Splitting (Max 3 Concurrent)
1. Generate each shot's unique full-bleed base artwork via `invoke_subagent` (`TypeName: "image-generator"`) in batches of **at most 3 concurrent calls** (waiting for each batch to finish before starting the next). Save into `scenes/scene_XX/layers/L1.png` (or `original_clean.png`).
2. **Hybrid Depth Budget:**
   - **Hero shots** (opening hook, climax, finale): decompose into **3–4 pixel-locked layers** (`L1` opaque inpainted plate + `L2..LN` true 4-channel RGBA PNGs) in batches of max 3 concurrent calls.
   - **Rapid 1.5–2.3s keyword insert shots**: keep 1–2 layers (`L1.png` or `L1 + L2`) driven by kinetic cameras (`punch_dolly_in`, `whip_pan_right`, `crane_up`), 3D particle FX, and whip/zoom/light-leak transitions — maximizing shot variety without stalling on quota.
3. **CRITICAL:** NEVER request green screen (`#00FF00`) or solid fallback colors; request `100% true transparent alpha background` and pixel-lock framing. Fail-fast on `HTTP 429` / `HTTP 503`.

### Step 5 — Layer Verification & Royalty-Free BGM
1. Verify all scenes and inspect `<project_dir>/qa/qa_layers_overview.png`:
   ```bash
   python3 "<SKILL_DIR>/scripts/verify_project.py" --project "<project_dir>"
   ```
2. Generate or prepare `<project_dir>/audio/bgm.wav` ([subtitles-and-bgm.md](./references/subtitles-and-bgm.md)):
   ```bash
   python3 "<SKILL_DIR>/scripts/bgm_engine.py" --project "<project_dir>"
   ```

### Step 6 — Render 60fps Video + Subtitles + Mixed Audio
Run [render_video.py](./scripts/render_video.py):

```bash
python3 "<SKILL_DIR>/scripts/render_video.py" --project "<project_dir>"
```

Visually inspect `<project_dir>/qa/qa_video_keyframes.png` (shows 1 frame per distinct shot) and deliver links to `output/final_video_60fps.mp4`, `output/subtitles.srt`, `output/subtitles.ass`, `qa/qa_layers_overview.png`, `qa/qa_video_keyframes.png`, and `prompts.md`.

### Step 7 — Interactive Studio Web UI
Launch the zero-dependency Studio Web UI (`http://127.0.0.1:8765`) to preview 2.5D parallax, switch pacing/subtitle presets live, sync cuts to keywords, tweak voices/API keys/BGM ducking, and re-render with one click:

```bash
python3 "<SKILL_DIR>/scripts/studio_ui.py" --project "<project_dir>" --port 8765
```
