# Subtitles & Background Music Reference

## 1. Subtitle Presets (`subtitles.style`)

All presets support Cyrillic, Latin, and Japanese Unicode fonts, export both `output/subtitles.srt` and `output/subtitles.ass`, and render smooth frame-cached RGBA overlays:

1. `karaoke_pop` — Bold white outline with bright active-word highlight color, soft glowing pill behind the active word, and subtle pop scale.
2. `anime_cinema` — Clean white theatrical subtitles with charcoal stroke and twilight lower gradient bar.
3. `minimal_glass` — Translucent frosted dark pill with subtle border and highlighted active word.
4. `neon_glow` — Multi-pass blurred neon accent glow behind the active word with sharp white lettering.
5. `bold_impact` — High-contrast uppercase Reels/Shorts captions with yellow/white emphasis and thick outline.
6. `typewriter_box` — Dark storytelling card with vertical accent bar and progressive word-by-word reveal.
7. `none` — Disables burned-in captions (`.srt` / `.ass` can still be exported if words exist).

Key `subtitles` fields in `project.json`:
- `position`: `"bottom"` (default), `"center"`, or `"top"`
- `font_size`: integer (default `56` at 1080px width, auto-scaled by resolution)
- `accent_color`: hex (e.g. `"#FFD54F"`, `"#FF4D8D"`, `"#38BDF8"`)
- `max_words_per_line`: `4` (default)

## 2. Royalty-Free CC0 Background Music (`bgm`)

`scripts/bgm_engine.py` synthesizes **100% royalty-free CC0 ambient/melodic tracks** locally in pure NumPy (zero network or license issues), or loads custom tracks:

- `anime_twilight` — 76 BPM warm emotional pads, electric piano arpeggios, crystalline bells & stereo reverb
- `lofi_chill` — 72 BPM warm lo-fi Rhodes jazz chords & subtle analog warmth
- `cinematic_epic` — 68 BPM deep orchestral fifths, warm sub pulse & shimmering upper harmonics
- `cyber_synth` — 96 BPM synthwave arpeggio & lush minor analog pad
- `dark_mystery` — 64 BPM atmospheric drone & sparse minor droplets
- `upbeat_bright` — 104 BPM uplifting major plucks & bright chord bed

### Custom Audio & Gemini Lyria
- **Local file:** set `bgm.source = "file"` and `bgm.file = "/path/to/track.mp3"` (automatically looped/trimmed with smooth fade-in/fade-out).
- **Direct URL:** set `bgm.source = "url"` and `bgm.url = "https://..."`.
- **Gemini Lyria:** set `bgm.source = "gemini-lyria"` with `GEMINI_API_KEY` and `gemini-api` CLI installed.

### Auto-Ducking
When voiceover is active, `render_video.py` lowers BGM to `bgm.duck_db` (default `-14 dB`) around speech using FFmpeg `sidechaincompress` + `loudnorm`, keeping narration crystal clear.
