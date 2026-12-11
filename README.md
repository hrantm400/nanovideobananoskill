# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Turn any story or idea into a **multi-scene 60fps 2.5D parallax animated video** inside Google Antigravity — powered by **Nano Banana 3** native RGBA layers, **multi-provider TTS voiceover**, **6 animated subtitle presets**, **CC0 royalty-free background music** with auto-ducking, and a built-in **Studio Web UI**.

## Features

- **Story-to-Storyboard Interview:** Give a rough idea or story; the agent asks 2–4 quick questions (style, voice, subtitles, music) and plans a 2–6 scene storyboard.
- **Audio-First 60fps 2.5D Parallax:** Voiceovers are synthesized first so each scene's duration locks seamlessly to spoken lines, then rendered with true 3D plane homographies, camera presets (`cinematic_sweep`, `dolly_in`, `dolly_out`, `orbit_left`, `orbit_right`, `gentle_float`), micro-motion, and atmospheric FX (`petals`, `fairy_motes`, `embers`, `stars`, `rain`).
- **Multi-Provider TTS (Free & API-Key):**
  - Free out of the box: **`edge-tts`** (default, zero API keys, natural RU/EN/JP voices + word timestamps)
  - Offline local: **`kittentts`**, **`kokoro`**, **`qwen3-tts`**
  - API key (optional): **`gemini-tts`** (`GEMINI_API_KEY`) & **`elevenlabs`** (`ELEVENLABS_API_KEY`)
- **6 Animated Subtitle Styles + `.srt`/`.ass` Export:** `karaoke_pop`, `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, and `typewriter_box` (full Cyrillic, Latin & Japanese support).
- **Built-in Royalty-Free CC0 Music + Auto-Ducking:** 6 procedural ambient/melodic tracks (`anime_twilight`, `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`), plus custom MP3/WAV/URL or `gemini-lyria`, automatically ducked under speech via FFmpeg `sidechaincompress`.
- **Interactive Studio Web UI:** Zero-dependency local studio (`scripts/studio_ui.py`) with live mouse-parallax canvas, real-time subtitle previewer, voice/BGM auditioning, safe `.env.local` API key storage, and one-click 60fps re-render.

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
   > Use `nanovideobananoskill` to turn this story into an animated 2.5D video with voiceover, subtitles, and background music: ...
2. Launch the **Studio Web UI** anytime on a project folder:
   ```bash
   python3 ~/.gemini/config/skills/nanovideobananoskill/scripts/studio_ui.py --project ./nvb-projects/<YYYYMMDD_HHMMSS> --port 8765
   ```
   Open `http://127.0.0.1:8765`.
