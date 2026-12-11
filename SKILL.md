---
name: nanovideobananoskill
description: >-
  End-to-end story-to-video skill for Google Antigravity powered by Nano Banana 3
  (`image-generator`) native RGBA 2.5D parallax animation, multi-provider TTS
  voiceover (free `edge-tts`, local `kittentts`/`kokoro`/`qwen3-tts`, or API-key
  `gemini-tts`/`elevenlabs`), 6 animated subtitle styles with `.srt`/`.ass` export,
  royalty-free CC0 procedural or custom BGM with auto-ducking, and an interactive
  local Studio Web UI. Use whenever the user shares a story, script, or concept and
  asks to create a multi-scene animated video, reel, or story with Nano Banana 3,
  voiceover, subtitles, music, or an interactive editor UI.
---

# NanoVideoBanano Skill

Turn a short story, prompt, or concept into a **60fps multi-scene 2.5D parallax animated video** with synchronized voiceover, animated subtitles, royalty-free background music (with automatic voice ducking), and a built-in **Studio Web UI** for live tweaking and one-click re-rendering.

## Directory Layout

Default project root (override with `--base-dir`): `./nvb-projects/<YYYYMMDD_HHMMSS>/`

```text
<project_dir>/
├── project.json                  # Master storyboard, TTS, subtitle, BGM & camera manifest
├── prompts.md                    # Saved scene & layer prompts for manual reuse
├── scenes/
│   └── scene_01/
│       ├── original_raw.<ext>
│       ├── original_clean.png
│       └── layers/               # L1.png (opaque plate), L2..LN.png (native RGBA)
├── audio/
│   ├── scene_01.wav              # 48kHz stereo scene narration
│   ├── scene_01_words.json       # Word-level timestamps
│   ├── bgm.wav                   # Royalty-free CC0 or custom background music
│   └── narration_track.wav       # Global synced voice track
├── qa/
│   ├── qa_layers_overview.png
│   └── qa_video_keyframes.png
└── output/
    ├── final_video_60fps.mp4
    ├── subtitles.srt
    └── subtitles.ass
```

---

## Workflow

*(Below, `<SKILL_DIR>` is the directory containing this `SKILL.md`.)*

### Step 1 — Quick Interactive Interview (2–4 Questions)
Before generating assets, quickly clarify any options the user did not specify (using `ask_question` when helpful, or 1 concise grouped message):
1. **Visual style & format:** e.g. Anime twilight / Cyberpunk / Watercolor / Cinematic dark fantasy; aspect ratio `9:16` (Shorts/Reels, default), `16:9` (YouTube), or `1:1`.
2. **Voiceover (`tts`):**
   - `edge-tts` (default — free, zero API keys, natural RU/EN/JP/etc. neural voices + word timestamps)
   - `kittentts` / `kokoro` / `qwen3-tts` (100% offline local TTS)
   - `gemini-tts` (`GEMINI_API_KEY`) or `elevenlabs` (`ELEVENLABS_API_KEY`)
   - `none` (silent / music-only with timed captions)
3. **Subtitle style (`subtitles.style`):** `karaoke_pop` (default), `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, `typewriter_box`, or `none`.
4. **Background music (`bgm`):** CC0 procedural mood (`anime_twilight` [default], `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`), custom local file/URL, `gemini-lyria`, or `off`.

### Step 2 — Initialize Project & Storyboard
Run [init_project.py](./scripts/init_project.py):

```bash
python3 "<SKILL_DIR>/scripts/init_project.py" \
  --title "<Title>" \
  --language "ru" \
  --aspect-ratio "9:16" \
  --tts-provider "edge-tts" \
  --subtitle-style "karaoke_pop" \
  --bgm-mood "anime_twilight" \
  --base-dir "./nvb-projects"
```

Author **2 to 6 scenes** in `<project_dir>/project.json` and save human-readable prompts in `<project_dir>/prompts.md`. Consult [storyboard-and-layers.md](./references/storyboard-and-layers.md) for camera presets (`cinematic_sweep`, `dolly_in`, `dolly_out`, `orbit_left`, `orbit_right`, `gentle_float`), FX (`fairy_motes`, `petals`, `embers`, `stars`, `rain`, `none`), and transitions (`crossfade`, `dip_black`, `zoom_fade`, `cut`).

### Step 3 — Audio-First Voiceover Synthesis
Always synthesize narration **before** rendering video so every scene's duration matches its exact spoken cadence:

```bash
python3 "<SKILL_DIR>/scripts/tts_engine.py" --project "<project_dir>"
```

See [tts-providers.md](./references/tts-providers.md) for voice IDs, `.env.local` key loading (`ELEVENLABS_API_KEY`, `GEMINI_API_KEY`, `QWEN_TTS_URL`), and `--check` diagnostics.

### Step 4 — Rate-Limited Nano Banana 3 Generation & Native RGBA Splitting (Max 3 Concurrent)
For each scene:
1. Generate the full-bleed scene key visual via `invoke_subagent` (`TypeName: "image-generator"`) in batches of **at most 3 concurrent calls** (wait for each batch to finish before starting the next). Save as `scenes/scene_XX/original_clean.png`.
2. Decompose each scene into **3–4 pixel-locked layers** (`L1` opaque inpainted background plate; `L2..LN` true 4-channel RGBA PNGs) in sequential batches of **max 3 concurrent calls**:
   - **CRITICAL:** NEVER request a green screen (`#00FF00`) or solid fallback color. Request strictly:
     `Output a PNG with a 100% true transparent alpha background (no solid color fill, no white background, no black background, no checkerboard pattern).`
   - Enforce pixel-lock alignment:
     `Preserve exact original framing, perspective, lighting, brushwork, and exact pixel coordinates—do not crop, zoom, pan, add borders, or shift any element.`
   - **Fail-fast:** If any `image-generator` call returns `HTTP 429` or `HTTP 503`, stop launching remaining batches immediately, save completed layers, and report `<project_dir>/prompts.md` so the user can resume seamlessly.

### Step 5 — Layer Verification & Royalty-Free BGM
1. Verify every scene's layers and inspect `<project_dir>/qa/qa_layers_overview.png`:
   ```bash
   python3 "<SKILL_DIR>/scripts/verify_project.py" --project "<project_dir>"
   ```
2. Generate or prepare `<project_dir>/audio/bgm.wav` (see [subtitles-and-bgm.md](./references/subtitles-and-bgm.md)):
   ```bash
   python3 "<SKILL_DIR>/scripts/bgm_engine.py" --project "<project_dir>"
   ```

### Step 6 — Render 60fps Video + Subtitles + Mixed Audio
Run [render_video.py](./scripts/render_video.py):

```bash
python3 "<SKILL_DIR>/scripts/render_video.py" --project "<project_dir>"
```

Visually inspect `<project_dir>/qa/qa_video_keyframes.png` and deliver links to:
- `output/final_video_60fps.mp4`
- `output/subtitles.srt` and `output/subtitles.ass`
- `qa/qa_layers_overview.png` and `qa/qa_video_keyframes.png`
- `prompts.md` and `project.json`

### Step 7 — Interactive Studio Web UI
Offer or launch the built-in zero-dependency Studio Web UI so the user can interactively preview 2.5D parallax, switch subtitle presets live, edit narration/voices/API keys, tune BGM ducking, and re-render with one click:

```bash
python3 "<SKILL_DIR>/scripts/studio_ui.py" --project "<project_dir>" --port 8765
```
Open `http://127.0.0.1:8765` in the browser.
