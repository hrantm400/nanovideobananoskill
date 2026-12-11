#!/usr/bin/env python3
"""Initialize a timestamped NanoVideoBanano multi-scene project directory."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from common import ASPECT_RESOLUTIONS, PACING_PRESETS, save_project

DEFAULT_VOICES = {
    "ru": "ru-RU-SvetlanaNeural",
    "en": "en-US-AndrewNeural",
    "ja": "ja-JP-NanamiNeural",
    "es": "es-ES-AlvaroNeural",
    "de": "de-DE-ConradNeural",
    "fr": "fr-FR-HenriNeural",
    "tr": "tr-TR-EmelNeural",
}

DYNAMIC_CAMERAS = ["punch_dolly_in", "whip_pan_right", "crane_up", "punch_dolly_out", "orbit_left", "handheld_alive"]
DYNAMIC_TRANSITIONS = ["zoom_punch", "light_leak", "whip_right", "whip_up", "zoom_fade", "crossfade"]
DYNAMIC_FX = ["fairy_motes", "petals", "embers", "stars"]


def _split_story_beats(story: str, pacing: str) -> list[tuple[str, str]]:
    """Split a story into crisp visual beats with (beat_text, trigger_word)."""
    words = [w for w in re.split(r"\s+", story.strip()) if w]
    if not words:
        return [("", "")]
    if pacing == "chill":
        raw_chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+", story.strip()) if c.strip()]
        beats = []
        for ch in raw_chunks[:6]:
            first = re.sub(r"[^\wа-яА-ЯёЁ]", "", ch.split()[0].lower())
            beats.append((ch, first))
        return beats or [(story, "")]

    words_per_beat = 3 if pacing == "hyper" else 4
    beats = []
    i = 0
    while i < len(words) and len(beats) < 8:
        chunk = words[i : i + words_per_beat]
        # Prefer ending beat on punctuation if next word has it
        if len(chunk) >= 2 and i + len(chunk) < len(words) and words[i + len(chunk) - 1][-1] not in ".!?,;:" and words[i + len(chunk)][-1] in ".!?,;:":
            chunk.append(words[i + len(chunk)])
        clean_words = [re.sub(r"[^\wа-яА-ЯёЁ]", "", w.lower()) for w in chunk]
        trigger = next((cw for cw in clean_words if len(cw) >= 4), clean_words[0] if clean_words else "")
        beats.append((" ".join(chunk), trigger))
        i += len(chunk)
    return beats


def make_default_project(args: argparse.Namespace) -> dict[str, Any]:
    width, height = ASPECT_RESOLUTIONS[args.aspect_ratio]
    voice = args.tts_voice or DEFAULT_VOICES.get(args.language, "en-US-AndrewNeural")
    story_text = (args.story or "").strip()
    pacing_cfg = PACING_PRESETS.get(args.pacing, PACING_PRESETS["dynamic"])

    scenes: list[dict[str, Any]] = []
    if story_text:
        beats = _split_story_beats(story_text, args.pacing)
        for idx, (beat_text, trigger_word) in enumerate(beats, start=1):
            is_hero = idx == 1 or idx == len(beats)
            layers = (
                [
                    {"file": "L1.png", "z": 2400, "blur_sigma": 1.0},
                    {"file": "L2.png", "z": 1450},
                    {"file": "L3.png", "z": 920, "motion": {"bob_y": 4.0, "bob_y_freq": 2.0, "rot_deg": 0.45, "rot_pivot": [0.5, 0.85]}},
                    {"file": "L4.png", "z": 620, "motion": {"bob_x": 6.0, "bob_y": 3.5, "rot_deg": 0.6, "rot_pivot": [0.15, 0.1]}},
                ]
                if is_hero
                else [{"file": "L1.png", "z": 1000, "motion": {"scale_breathe": 0.025}}]
            )
            scenes.append(
                {
                    "id": f"scene_{idx:02d}",
                    "title": f"Shot {idx}",
                    "trigger_word": trigger_word,
                    "narration": beat_text,
                    "image_prompt": "",
                    "camera_preset": DYNAMIC_CAMERAS[(idx - 1) % len(DYNAMIC_CAMERAS)],
                    "depth_intensity": args.depth_intensity,
                    "depth_25d": not is_hero,
                    "depth_strength": 0.45,
                    "fx": {"type": DYNAMIC_FX[(idx - 1) % len(DYNAMIC_FX)], "count": 32, "seed": 40 + idx},
                    "transition": DYNAMIC_TRANSITIONS[(idx - 1) % len(DYNAMIC_TRANSITIONS)] if idx < len(beats) else "crossfade",
                    "transition_duration": pacing_cfg["transition_sec"],
                    "pad_before": 0.25,
                    "pad_after": 0.45,
                    "min_duration": pacing_cfg["target_beat_sec"],
                    "duration": pacing_cfg["target_beat_sec"],
                    "audio_file": "",
                    "audio_duration": 0.0,
                    "words_file": "",
                    "layers": layers,
                }
            )
    else:
        scenes.append(
            {
                "id": "scene_01",
                "title": "Shot 1",
                "trigger_word": "",
                "narration": "",
                "image_prompt": "",
                "camera_preset": "punch_dolly_in",
                "depth_intensity": args.depth_intensity,
                "fx": {"type": "fairy_motes", "count": 32, "seed": 42},
                "transition": "zoom_punch",
                "transition_duration": pacing_cfg["transition_sec"],
                "pad_before": 0.25,
                "pad_after": 0.45,
                "min_duration": 3.0,
                "duration": 3.0,
                "audio_file": "",
                "audio_duration": 0.0,
                "words_file": "",
                "layers": [
                    {"file": "L1.png", "z": 2400, "blur_sigma": 1.0},
                    {"file": "L2.png", "z": 1450},
                    {"file": "L3.png", "z": 920, "motion": {"bob_y": 4.0, "bob_y_freq": 2.0, "rot_deg": 0.45, "rot_pivot": [0.5, 0.85]}},
                    {"file": "L4.png", "z": 620, "motion": {"bob_x": 6.0, "bob_y": 3.5, "rot_deg": 0.6, "rot_pivot": [0.15, 0.1]}},
                ],
            }
        )

    return {
        "version": 3,
        "title": args.title,
        "language": args.language,
        "story": story_text,
        "narration_mode": args.narration_mode,
        "pacing": args.pacing,
        "pad_before": 0.25,
        "pad_after": 0.65,
        "audio_full_file": "",
        "audio_full_duration": 0.0,
        "words_full_file": "",
        "hook": {
            "enabled": False,
            "title": args.title,
            "subtitle": "",
            "duration": 1.9,
            "style": "cinema_glow",
            "accent_color": "#FFD54F",
        },
        "speakers": {},
        "video": {
            "aspect_ratio": args.aspect_ratio,
            "width": width,
            "height": height,
            "fps": args.fps,
            "focal_length": 1400.0,
            "vignette": 0.15,
            "color_grade": "anime_twilight",
            "grade_strength": 0.6,
            "film_grain": 0.0,
            "crf": 16,
            "preset": "medium",
            "output_name": "final_video_60fps.mp4",
        },
        "tts": {
            "provider": args.tts_provider,
            "voice": voice,
            "language": args.language,
            "rate": "+0%",
            "pitch": "+0Hz",
            "model": "",
            "instruct": "",
            "endpoint": "",
        },
        "subtitles": {
            "enabled": args.subtitle_style != "none",
            "style": args.subtitle_style,
            "position": "bottom",
            "font_size": 56,
            "max_words_per_line": 4,
            "accent_color": "#FFD54F",
            "text_color": "#FFFFFF",
            "bg_opacity": 0.72,
            "export_srt": True,
            "export_ass": True,
        },
        "bgm": {
            "enabled": not args.no_bgm,
            "source": "procedural",
            "mood": args.bgm_mood,
            "file": "",
            "url": "",
            "volume": 0.28,
            "duck_db": -14.0,
            "fade_in": 1.0,
            "fade_out": 1.6,
            "seed": 42,
        },
        "sfx": {
            "enabled": True,
            "volume": 0.42,
        },
        "scenes": scenes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a timestamped NanoVideoBanano project.")
    parser.add_argument("--title", default="Untitled NanoVideoBanano Story", help="Project title")
    parser.add_argument("--story", default="", help="Optional initial story text to pre-split into keyword beats")
    parser.add_argument("--language", default="ru", help="Language code (ru, en, ja, es, de, fr)")
    parser.add_argument("--aspect-ratio", default="9:16", choices=list(ASPECT_RESOLUTIONS), help="Output aspect ratio")
    parser.add_argument("--fps", type=int, default=60, help="Frame rate (default: 60)")
    parser.add_argument("--depth-intensity", default="medium", choices=["low", "medium", "high"], help="Default 3D depth tier")
    parser.add_argument("--pacing", default="dynamic", choices=["chill", "dynamic", "hyper"], help="Shot-switching cadence preset")
    parser.add_argument("--narration-mode", default="continuous", choices=["continuous", "per_scene"], help="Voiceover timeline mode")
    parser.add_argument("--tts-provider", default="edge-tts", choices=["edge-tts", "kittentts", "kokoro", "qwen3-tts", "gemini-tts", "elevenlabs", "none"])
    parser.add_argument("--tts-voice", default="", help="Override default voice ID")
    parser.add_argument(
        "--subtitle-style",
        default="karaoke_pop",
        choices=["karaoke_pop", "anime_cinema", "minimal_glass", "neon_glow", "bold_impact", "typewriter_box", "none"],
    )
    parser.add_argument(
        "--bgm-mood",
        default="anime_twilight",
        choices=["anime_twilight", "lofi_chill", "cinematic_epic", "cyber_synth", "dark_mystery", "upbeat_bright"],
    )
    parser.add_argument("--no-bgm", action="store_true", help="Disable background music by default")
    parser.add_argument("--base-dir", default="./nvb-projects", help="Parent directory for YYYYMMDD_HHMMSS folder")
    parser.add_argument("--timestamp", default=None, help="Optional explicit folder name")
    args = parser.parse_args()

    stamp = args.timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    project_dir = (Path(args.base_dir).expanduser() / stamp).resolve()
    for sub in ("scenes", "audio", "qa", "output"):
        (project_dir / sub).mkdir(parents=True, exist_ok=True)

    project = make_default_project(args)
    for sc in project["scenes"]:
        (project_dir / "scenes" / sc["id"] / "layers").mkdir(parents=True, exist_ok=True)

    cfg_path = save_project(project_dir, project)
    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "project_json": str(cfg_path),
                "width": project["video"]["width"],
                "height": project["video"]["height"],
                "aspect_ratio": args.aspect_ratio,
                "pacing": args.pacing,
                "narration_mode": args.narration_mode,
                "scene_count": len(project["scenes"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
