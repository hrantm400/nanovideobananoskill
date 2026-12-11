#!/usr/bin/env python3
"""Initialize a timestamped NanoVideoBanano multi-scene project directory."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from common import ASPECT_RESOLUTIONS, save_project


DEFAULT_VOICES = {
    "ru": "ru-RU-SvetlanaNeural",
    "en": "en-US-AndrewNeural",
    "ja": "ja-JP-NanamiNeural",
    "es": "es-ES-AlvaroNeural",
    "de": "de-DE-ConradNeural",
    "fr": "fr-FR-HenriNeural",
}


def make_default_project(args: argparse.Namespace) -> dict[str, Any]:
    width, height = ASPECT_RESOLUTIONS[args.aspect_ratio]
    voice = args.tts_voice or DEFAULT_VOICES.get(args.language, "en-US-AndrewNeural")
    story_text = (args.story or "").strip()

    scenes: list[dict[str, Any]] = []
    if story_text:
        chunks = [c.strip() for c in story_text.replace("\n", " ").split(".") if c.strip()]
        if not chunks:
            chunks = [story_text]
        for idx, chunk in enumerate(chunks[:6], start=1):
            scenes.append(
                {
                    "id": f"scene_{idx:02d}",
                    "title": f"Scene {idx}",
                    "narration": chunk + ("." if not chunk.endswith(("!", "?", ".")) else ""),
                    "image_prompt": "",
                    "camera_preset": "dolly_in" if idx % 2 == 1 else "cinematic_sweep",
                    "depth_intensity": args.depth_intensity,
                    "fx": {"type": "fairy_motes" if idx % 2 == 1 else "petals", "count": 32, "seed": 40 + idx},
                    "transition": "crossfade",
                    "transition_duration": 0.6,
                    "pad_before": 0.35,
                    "pad_after": 0.55,
                    "min_duration": 4.0,
                    "duration": 5.0,
                    "audio_file": "",
                    "audio_duration": 0.0,
                    "words_file": "",
                    "layers": [
                        {"file": "L1.png", "z": 2400, "blur_sigma": 1.0},
                        {"file": "L2.png", "z": 1450},
                        {"file": "L3.png", "z": 920, "motion": {"bob_y": 4.0, "bob_y_freq": 2.0, "rot_deg": 0.4, "rot_pivot": [0.5, 0.85]}},
                        {"file": "L4.png", "z": 620, "motion": {"bob_x": 5.5, "bob_y": 3.0, "rot_deg": 0.5, "rot_pivot": [0.15, 0.1]}},
                    ],
                }
            )
    else:
        scenes.append(
            {
                "id": "scene_01",
                "title": "Scene 1",
                "narration": "",
                "image_prompt": "",
                "camera_preset": "cinematic_sweep",
                "depth_intensity": args.depth_intensity,
                "fx": {"type": "fairy_motes", "count": 32, "seed": 42},
                "transition": "crossfade",
                "transition_duration": 0.6,
                "pad_before": 0.35,
                "pad_after": 0.55,
                "min_duration": 5.0,
                "duration": 5.0,
                "audio_file": "",
                "audio_duration": 0.0,
                "words_file": "",
                "layers": [
                    {"file": "L1.png", "z": 2400, "blur_sigma": 1.0},
                    {"file": "L2.png", "z": 1450},
                    {"file": "L3.png", "z": 920, "motion": {"bob_y": 4.0, "bob_y_freq": 2.0, "rot_deg": 0.4, "rot_pivot": [0.5, 0.85]}},
                    {"file": "L4.png", "z": 620, "motion": {"bob_x": 5.5, "bob_y": 3.0, "rot_deg": 0.5, "rot_pivot": [0.15, 0.1]}},
                ],
            }
        )

    return {
        "version": 1,
        "title": args.title,
        "language": args.language,
        "story": story_text,
        "video": {
            "aspect_ratio": args.aspect_ratio,
            "width": width,
            "height": height,
            "fps": args.fps,
            "focal_length": 1400.0,
            "vignette": 0.15,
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
            "fade_in": 1.2,
            "fade_out": 1.8,
            "seed": 42,
        },
        "scenes": scenes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a timestamped NanoVideoBanano project.")
    parser.add_argument("--title", default="Untitled NanoVideoBanano Story", help="Project title")
    parser.add_argument("--story", default="", help="Optional initial story text to pre-split into scenes")
    parser.add_argument("--language", default="ru", help="Language code (ru, en, ja, es, de, fr)")
    parser.add_argument("--aspect-ratio", default="9:16", choices=list(ASPECT_RESOLUTIONS), help="Output aspect ratio")
    parser.add_argument("--fps", type=int, default=60, help="Frame rate (default: 60)")
    parser.add_argument("--depth-intensity", default="medium", choices=["low", "medium", "high"], help="Default 3D depth tier")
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
                "scene_count": len(project["scenes"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
