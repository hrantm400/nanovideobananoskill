# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Turn any story or multi-speaker script into a **dynamic 60fps keyword-synced 2.5D parallax animated video** inside Google Antigravity — powered by **Nano Banana 3**, **local `Depth-Anything-V2-Small` ONNX 2.5D depth maps**, **cinema CC0 transition SFX**, **continuous single/multi-speaker TTS**, **6 animated subtitle styles + Hook Title Card**, **unified Color Grading**, **fast 540p Draft & multi-core 60fps MP4 rendering**, and a built-in **Studio Web UI**.

## Features

- **Keyword-Synced Dynamic Shot Switching:** Synthesizes your story in one continuous vocal pass (`continuous` mode) and snaps fresh Nano Banana 3 shots right onto spoken trigger keywords every 1.5–2.5s (`dynamic` / `hyper` / `chill` pacing).
- **Local 2.5D Depth Maps (`Depth-Anything-V2-Small` ONNX):** Hero shots use 3–4 native RGBA Nano Banana 3 layers, while rapid 1-layer keyword shots get automatic local CPU depth estimation (`scripts/depth_engine.py`) for real 2.5D foreground-vs-background parallax — cutting Nano Banana 3 quota usage by 3–4×.
- **Cinema CC0 Transition SFX + BGM Auto-Ducking:** Procedural 48 kHz Foley (`scripts/sfx_engine.py`) places stereo whooshes on `whip_*`, airy risers + sub-bass hits on `zoom_punch`, and crystalline shimmers on `light_leak`, mixed cleanly with 6 CC0 BGM moods (`sidechaincompress` + `loudnorm`).
- **Unified Color Grading & Film Grain:** `anime_twilight`, `teal_orange`, `warm_cinema`, `cyber_neon`, `vintage_film`, and `bw_noir` keep every cut visually cohesive.
- **Multi-Speaker Dialogue + Opening Hook Title Card:** Write `Speaker: line` scripts with per-role voices & subtitle colors, plus an animated opening Hook Title Card (`cinema_glow`, `glass_badge`, `bold_reel`).
- **Fast 540p Draft Preview & Multi-Core 60fps Final:** Preview edits rapidly at `540p / 30fps` (`--quality draft`), then export full `1080p / 60fps` (`--quality final`) across CPU cores.
- **Multi-Provider TTS & 6 Subtitle Presets:** Free `edge-tts` (default), offline `kittentts` / `kokoro` / `qwen3-tts`, or `gemini-tts` (`GEMINI_API_KEY`) / `elevenlabs` (`ELEVENLABS_API_KEY`); `karaoke_pop`, `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, `typewriter_box` + `.srt`/`.ass`.
- **Interactive Studio Web UI:** Zero-dependency local studio (`scripts/studio_ui.py`) with 2.5D mouse-parallax canvas, keyword cut sync, live subtitle previewer, voice/BGM/SFX auditioning, safe `.env.local` key storage, and Draft/Final render buttons.

## Requirements

- [Google Antigravity](https://antigravity.google/) (with built-in Nano Banana 3 `image-generator`)
- Python 3.10+ & `pip install -r requirements.txt` (`pillow`, `numpy`, `opencv-python`, `edge-tts`, `onnxruntime`)
- `ffmpeg` & `ffprobe` on system `PATH`

## Installation

```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git ~/.gemini/config/skills/nanovideobananoskill
pip install -r ~/.gemini/config/skills/nanovideobananoskill/requirements.txt
```

## Quick Usage

1. In Antigravity, send any story or dialogue:
   > Use `nanovideobananoskill` to turn this story into a dynamic animated 2.5D video with voiceover, subtitles, SFX, and background music: ...
2. Launch the **Studio Web UI** anytime:
   ```bash
   python3 ~/.gemini/config/skills/nanovideobananoskill/scripts/studio_ui.py --project ./nvb-projects/<YYYYMMDD_HHMMSS> --port 8765
   ```
   Open `http://127.0.0.1:8765`.
