# Multi-Provider TTS Guide

`scripts/tts_engine.py` reads API keys from environment variables or an untracked `.env.local` file placed in either `<project_dir>/.env.local` or `<SKILL_DIR>/.env.local`. Never commit `.env.local`.

## Supported Providers

| Provider | Key / Setup | Offline | Word Timestamps | Best For |
| :--- | :--- | :--- | :--- | :--- |
| `edge-tts` *(default)* | `pip install edge-tts` (no API key) | No | Native `WordBoundary` + fallback | Fast, crisp RU/EN/JP/ES narration out of the box |
| `kittentts` | `pip install kittentts` | Yes (CPU) | Proportional + silence-aware fallback | Lightweight 100% offline CPU voiceover |
| `kokoro` | `pip install kokoro` (or `kokoro-onnx`) | Yes (CPU) | Proportional fallback | Ultra-natural offline EN / JP narration |
| `qwen3-tts` | `QWEN_TTS_URL` (OpenAI-compatible server) or `qwen-tts` | Yes (GPU) | Proportional fallback | Expressive acting & emotion control (`instruct`) |
| `gemini-tts` | `GEMINI_API_KEY` (Google AI Studio) or `gemini-api` CLI | No | Proportional fallback | Expressive studio voices (`Kore`, `Puck`, `Charon`, `Fenrir`, `Aoede`, `Zephyr`) |
| `elevenlabs` | `ELEVENLABS_API_KEY` | No | Native `/with-timestamps` char alignment | Top-tier cinematic dubbing & voice cloning |
| `none` | Built-in | Yes | Evenly spaced across `scene.duration` | Silent / music-only videos that still show timed subtitles |

## Popular Default Voices
- **`edge-tts`**:
  - Russian: `ru-RU-DmitryNeural`, `ru-RU-SvetlanaNeural`
  - English: `en-US-AndrewNeural`, `en-US-AriaNeural`, `en-US-ChristopherNeural`, `en-GB-RyanNeural`
  - Japanese: `ja-JP-NanamiNeural`, `ja-JP-KeitaNeural`
- **`gemini-tts`**: `Kore`, `Puck`, `Charon`, `Fenrir`, `Aoede`, `Zephyr` (default model `gemini-2.5-flash-preview-tts`, override via `tts.model` e.g. `gemini-3.8-flash-tts`).
- **`elevenlabs`**: Built-in aliases (`rachel`, `adam`, `bella`, `antoni`, `josh`, `charlotte`) or any raw ElevenLabs `voice_id` with `eleven_multilingual_v2`.

## Multi-Speaker Dialogue (`Role: text`)
Write multi-character scripts in `project.story` using `SpeakerName: line` syntax:
```text
Рассказчик: На вершине холма ветер шептал имена ушедших звёзд.
Героиня: В сумерках сакуры время замерло в одном шаге от чуда.
```
Map each role in `project.json` under `speakers` (`provider`, `voice`, `rate`, `pitch`, `accent_color`). `tts_engine.py` stitches each turn seamlessly into `audio/narration_full.wav`, tracks per-word speaker accent colors for animated subtitles, and snaps shot cuts cleanly across the combined dialogue.

## Quick Diagnostics
```bash
python3 scripts/tts_engine.py --check
```
