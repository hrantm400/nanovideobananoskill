# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Turn any story or idea into a **dynamic 60fps keyword-synced 2.5D parallax animated video** inside Google Antigravity — switching to a brand-new **Nano Banana 3** shot on every key phrase, powered by **continuous multi-provider TTS**, **10 kinetic camera presets**, **9 whip/zoom/light-leak transitions**, **6 animated subtitle styles**, **CC0 royalty-free BGM with auto-ducking**, and a built-in **Studio Web UI**.

## Features

- **Keyword-Synced Dynamic Shot Switching:** Synthesizes your story in one continuous vocal pass (`continuous` mode) and snaps fresh Nano Banana 3 shots right onto spoken trigger keywords every 1.5–2.5s (`dynamic` / `hyper` / `chill` pacing).
- **Kinetic 60fps 2.5D Engine:** 10 kinetic camera presets (`punch_dolly_in`, `punch_dolly_out`, `whip_pan_left`, `whip_pan_right`, `crane_up`, `crane_down`, `orbit_left`, `orbit_right`, `cinematic_sweep`, `handheld_alive`), 9 smooth transitions (`zoom_punch`, `whip_left`, `whip_right`, `whip_up`, `light_leak`, `zoom_fade`, `crossfade`, `dip_black`, `cut`), hybrid 1–4 layer depth budget, and 5 particle FX (`fairy_motes`, `petals`, `embers`, `stars`, `rain`).
- **Multi-Provider TTS (Free & API-Key):**
  - Free out of the box: **`edge-tts`** (default, zero API keys, `WordBoundary` timestamps)
  - Offline local: **`kittentts`**, **`kokoro`**, **`qwen3-tts`**
  - API key (optional): **`gemini-tts`** (`GEMINI_API_KEY`) & **`elevenlabs`** (`ELEVENLABS_API_KEY`)
- **6 Animated Subtitle Styles + `.srt`/`.ass` Export:** `karaoke_pop`, `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, and `typewriter_box` (full Cyrillic, Latin & Japanese support).
- **Built-in Royalty-Free CC0 Music + Auto-Ducking:** 6 procedural tracks (`anime_twilight`, `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`), plus custom MP3/WAV/URL or `gemini-lyria`, automatically ducked under speech via FFmpeg `sidechaincompress`.
- **Interactive Studio Web UI:** Zero-dependency local studio (`scripts/studio_ui.py`) with live mouse-parallax canvas, keyword-cut syncing, real-time subtitle previewer, voice/BGM auditioning, safe `.env.local` API key storage, and one-click 60fps re-render.

## Requirements

- [Google Antigravity](https://antigravity.google/) (with built-in Nano Banana 3 `image-generator`)
- Python 3.10+ & `pip install -r requirements.txt` (`pillow`, `numpy`, `opencv-python`, `edge-tts`)
- `ffmpeg` & `ffprobe` on system `PATH`

## Installation

### Global Install in Antigravity
```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git ~/.gemini/config/skills/nanovideobananoskill
pip install -r ~/.gemini/config/skills/nanovideobananoskill/requirements.txt
```

### Workspace-Local Install
```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git .agents/skills/nanovideobananoskill
pip install -r .agents/skills/nanovideobananoskill/requirements.txt
```

## Quick Usage

1. In Antigravity, send any story or prompt:
   > Use `nanovideobananoskill` to turn this story into a dynamic animated 2.5D video with voiceover, subtitles, and background music: ...
2. Launch the **Studio Web UI** anytime on a project folder:
   ```bash
   python3 ~/.gemini/config/skills/nanovideobananoskill/scripts/studio_ui.py --project ./nvb-projects/<YYYYMMDD_HHMMSS> --port 8765
   ```
   Open `http://127.0.0.1:8765`.
