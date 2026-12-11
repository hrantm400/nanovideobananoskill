# NanoVideoBanano Skill (`nanovideobananoskill`)

[![CI](https://github.com/hrantm400/nanovideobananoskill/actions/workflows/ci.yml/badge.svg)](https://github.com/hrantm400/nanovideobananoskill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-ffd54f.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-38bdf8.svg)](pyproject.toml)

[English](README.md) | [Русский](README_ru.md)

Turn any story, dialogue, or idea into a **dynamic 60fps keyword-synced 2.5D parallax animated video** inside **Google Antigravity** — powered by **Nano Banana 3**, **local `Depth-Anything-V2-Small` ONNX 2.5D depth maps**, **cinema CC0 transition SFX**, **continuous single/multi-speaker TTS**, **6 animated subtitle styles + Hook Title Card**, **unified Color Grading**, **Smart Preflight QA**, **fast 540p Draft & multi-core 60fps rendering**, and a built-in **Studio Web UI**.

![NanoVideoBanano Studio Web UI](assets/studio_ui.png)

---

## Showcase

### Dynamic Multi-Shot 2.5D Reel + Hook Title + Multi-Speaker Subtitles
![Dynamic 4-Shot Keyframes](assets/showcase_keyframes.jpg)

### Local `Depth-Anything-V2-Small` ONNX 2.5D Depth Maps (Zero Extra API Quota)
![Local ONNX Depth Maps](assets/showcase_depth_maps.jpg)

### 6 Animated Subtitle Presets + `.srt` / `.ass` Export
![6 Animated Subtitle Styles](assets/showcase_subtitles.png)

---

## Key Features

- **Keyword-Synced Dynamic Shot Switching:** Synthesizes your story in one continuous vocal pass (`continuous` mode) and snaps fresh Nano Banana 3 shots `0.12s` ahead of spoken `trigger_word`s (`dynamic` ~2.3s / `hyper` ~1.5s / `chill` ~4.8s).
- **Hybrid 2.5D Depth Budget (3–4× Quota Savings):** Hero shots use 3–4 native RGBA Nano Banana 3 layers, while rapid 1-layer keyword shots get local CPU `Depth-Anything-V2-Small` ONNX depth estimation (`scripts/depth_engine.py`) for real foreground-vs-background `cv2.remap` parallax.
- **10 Kinetic Cameras & 9 Smooth Transitions:** `punch_dolly_in`, `punch_dolly_out`, `whip_pan_left/right`, `crane_up/down`, `orbit_left/right`, `cinematic_sweep`, `handheld_alive`; `zoom_punch`, `whip_left/right/up` (directional motion blur), `light_leak`, `zoom_fade`, `crossfade`, `dip_black`, `cut`.
- **Cinema CC0 Transition SFX + BGM Auto-Ducking:** Procedural 48 kHz Foley (`scripts/sfx_engine.py`) places stereo whooshes, airy risers + sub-bass hits, and bell shimmers directly on cut timestamps, mixed with 6 CC0 BGM moods (`sidechaincompress` + `loudnorm`).
- **Multi-Provider TTS (Free & API-Key) + Multi-Speaker:** Free `edge-tts` (default), offline `kittentts` / `kokoro` / `qwen3-tts`, or optional `gemini-tts` (`GEMINI_API_KEY`) & `elevenlabs` (`ELEVENLABS_API_KEY`). Supports `Speaker: line` scripts with per-role voices and subtitle highlight colors.
- **Smart Preflight QA (`scripts/preflight.py`):** Validates FFmpeg, even H.264 dimensions, RGBA transparency, missing depth maps, unmatched `trigger_word`s, camera repetition, and Hook/Subtitle Safe-Zone collisions before rendering.
- **Fast 540p Draft & Multi-Core 60fps Final:** Preview edits in ~11 seconds at `540p / 30fps` (`--quality draft`), then export full `1080p / 60fps` (`--quality final`).

---

## Pipeline Architecture

```text
Story / Dialogue ──► init_project.py ──► tts_engine.py (Audio-First + Word Timestamps)
                                               │
Nano Banana 3 (max 3 batch) ───────────────────┼──► depth_engine.py (ONNX Depth-Anything-V2)
                                               │
bgm_engine.py (CC0) + sfx_engine.py (Foley) ───┼──► preflight.py (Score 0-100 + Safe-Zone QA)
                                               │
                                               ▼
                         render_video.py (--quality draft | final)
                        ┌──────────────────────┴──────────────────────┐
                        ▼                                             ▼
            output/final_video_60fps.mp4              studio_ui.py (http://127.0.0.1:8765)
```

---

## Installation

### One-Line Install (Linux / macOS)
```bash
curl -fsSL https://raw.githubusercontent.com/hrantm400/nanovideobananoskill/main/install.sh | bash
```

### Manual Global Install in Antigravity
```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git ~/.gemini/config/skills/nanovideobananoskill
pip install -r ~/.gemini/config/skills/nanovideobananoskill/requirements.txt
```

### Editable CLI Install (Optional `nvb-*` Commands)
```bash
pip install -e ~/.gemini/config/skills/nanovideobananoskill
```

---

## CLI Tools

| Script | CLI Entrypoint | Purpose |
| :--- | :--- | :--- |
| `scripts/init_project.py` | `nvb-init` | Create timestamped project & storyboard |
| `scripts/tts_engine.py` | `nvb-tts` | Synthesize single/multi-speaker TTS & align keywords |
| `scripts/depth_engine.py` | `nvb-depth` | Generate local `Depth-Anything-V2-Small` ONNX depth maps |
| `scripts/bgm_engine.py` | `nvb-bgm` | Synthesize CC0 BGM or load custom track / Lyria |
| `scripts/sfx_engine.py` | `nvb-sfx` | Generate cut-synced CC0 transition SFX |
| `scripts/preflight.py` | `nvb-preflight` | Run Smart Preflight QA checks (`--strict` optional) |
| `scripts/verify_project.py` | `nvb-verify` | Verify RGBA alpha channels & build QA sheets |
| `scripts/render_video.py` | `nvb-render` | Render `--quality draft` (540p) or `final` (60fps MP4) |
| `scripts/studio_ui.py` | `nvb-studio` | Launch local Studio Web UI (`127.0.0.1:8765`) |

## Running Tests
```bash
pip install -e ".[dev]"
pytest -v
```
