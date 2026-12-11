#!/usr/bin/env python3
"""Shared configuration, timeline math, env loading, and FFmpeg helpers for NanoVideoBanano."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent

ASPECT_RESOLUTIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "2:3": (1080, 1620),
    "3:4": (1080, 1440),
}

DEPTH_TIERS: dict[str, dict[str, float]] = {
    "low": {"amp_x": 28.0, "amp_y": 10.0, "dolly_z": 42.0, "yaw_deg": -1.1, "pitch_deg": 0.4, "base_zoom": 1.12, "l1_blur": 0.6},
    "medium": {"amp_x": 52.0, "amp_y": 18.0, "dolly_z": 86.0, "yaw_deg": -1.85, "pitch_deg": 0.7, "base_zoom": 1.16, "l1_blur": 1.0},
    "high": {"amp_x": 78.0, "amp_y": 28.0, "dolly_z": 125.0, "yaw_deg": -2.5, "pitch_deg": 1.0, "base_zoom": 1.24, "l1_blur": 1.5},
}

PACING_PRESETS: dict[str, dict[str, float]] = {
    "chill": {"target_beat_sec": 4.8, "transition_sec": 0.65, "motion_mult": 0.75},
    "dynamic": {"target_beat_sec": 2.3, "transition_sec": 0.38, "motion_mult": 1.15},
    "hyper": {"target_beat_sec": 1.5, "transition_sec": 0.26, "motion_mult": 1.45},
}

CAMERA_PRESETS = [
    "punch_dolly_in",
    "punch_dolly_out",
    "whip_pan_left",
    "whip_pan_right",
    "crane_up",
    "crane_down",
    "orbit_left",
    "orbit_right",
    "cinematic_sweep",
    "handheld_alive",
]

FX_PRESETS = ["fairy_motes", "petals", "snow", "embers", "stars", "rain", "none"]

TRANSITION_PRESETS = [
    "zoom_punch",
    "whip_left",
    "whip_right",
    "whip_up",
    "light_leak",
    "zoom_fade",
    "crossfade",
    "dip_black",
    "cut",
]

COLOR_GRADES: dict[str, str] = {
    "none": "None (Original Colors)",
    "anime_twilight": "Anime Twilight (Coral Highlights & Indigo Shadows)",
    "teal_orange": "Teal & Orange (Cinema Blockbuster)",
    "warm_cinema": "Warm Cinema (Golden Film Emulsion)",
    "cyber_neon": "Cyber Neon (Magenta Shadows & Electric Cyan)",
    "vintage_film": "Vintage Film (Lifted Blacks & Nostalgic Fade)",
    "bw_noir": "B&W Noir (High-Contrast Monochrome)",
}

HOOK_STYLES: dict[str, str] = {
    "cinema_glow": "Cinema Glow (Gradient Banner + Glowing Title)",
    "glass_badge": "Glass Badge (Frosted Pill Header)",
    "bold_reel": "Bold Reel (High-Contrast Accent Hook)",
}


def load_env_files(project_dir: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from untracked .env.local files without mutating real env unless absent."""
    merged: dict[str, str] = {}
    candidates = [SKILL_DIR / ".env.local"]
    if project_dir is not None:
        candidates.append(Path(project_dir) / ".env.local")
    for path in candidates:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            key = k.strip()
            val = v.strip().strip('"').strip("'")
            if key:
                merged[key] = val
    for k, v in os.environ.items():
        if v:
            merged[k] = v
    return merged


def get_secret(name: str, project_dir: Path | None = None) -> str:
    """Return an API key or secret from environment or .env.local."""
    return load_env_files(project_dir).get(name, "").strip()


def save_secrets(updates: dict[str, str], target_dir: Path | None = None) -> Path:
    """Persist API keys cleanly into .env.local with 0600 permissions."""
    env_path = (Path(target_dir) if target_dir else SKILL_DIR) / ".env.local"
    existing: dict[str, str] = {}
    if env_path.is_file():
        for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in updates.items():
        val = v.strip()
        if val:
            existing[k] = val
        elif k in existing and v == "":
            del existing[k]
    lines = [f"{k}={json.dumps(v)}" for k, v in sorted(existing.items())]
    env_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass
    return env_path


def load_project(project_dir: Path) -> tuple[Path, dict[str, Any]]:
    pdir = Path(project_dir).expanduser().resolve()
    cfg_path = pdir / "project.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"project.json not found in {pdir}")
    return pdir, json.loads(cfg_path.read_text(encoding="utf-8"))


def save_project(project_dir: Path, data: dict[str, Any]) -> Path:
    pdir = Path(project_dir).expanduser().resolve()
    cfg_path = pdir / "project.json"
    cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg_path


def probe_media_duration(path: Path) -> float:
    """Return exact duration in seconds using ffprobe, or 0.0 on failure."""
    if not path.is_file():
        return 0.0
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return 0.0
    try:
        return max(0.0, float(res.stdout.strip()))
    except ValueError:
        return 0.0


def convert_to_wav_48k(src: Path, dst: Path) -> Path:
    """Convert any audio file to 48kHz stereo 16-bit PCM WAV."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg WAV conversion failed: {res.stderr[-500:]}")
    return dst


def compute_scene_timeline(project: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
    """Compute exact start/end times and transition overlap durations for all scenes."""
    scenes = project.get("scenes", [])
    if not scenes:
        return [], 0.0

    pacing_name = project.get("pacing", "dynamic")
    pacing_cfg = PACING_PRESETS.get(pacing_name, PACING_PRESETS["dynamic"])
    default_trans_dur = float(pacing_cfg["transition_sec"])
    narration_mode = project.get("narration_mode", "per_scene")

    has_explicit_beats = narration_mode == "continuous" and all(
        "start_time" in sc and "end_time" in sc and float(sc["end_time"]) > float(sc["start_time"])
        for sc in scenes
    )

    timeline: list[dict[str, Any]] = []
    if has_explicit_beats:
        for idx, sc in enumerate(scenes):
            cut_start = float(sc["start_time"])
            cut_end = float(sc["end_time"])
            trans_type = sc.get("transition", "zoom_punch")
            raw_td = float(sc.get("transition_duration", default_trans_dur))
            if idx == len(scenes) - 1 or trans_type == "cut":
                overlap = 0.0
            else:
                next_span = float(scenes[idx + 1]["end_time"]) - float(scenes[idx + 1]["start_time"])
                cur_span = cut_end - cut_start
                overlap = max(0.0, min(raw_td, cur_span * 0.45, next_span * 0.45))

            half_in = 0.0 if idx == 0 else timeline[idx - 1]["overlap_out"] * 0.5
            half_out = overlap * 0.5
            eff_start = max(0.0, cut_start - half_in)
            eff_end = cut_end + half_out
            timeline.append(
                {
                    "index": idx,
                    "id": sc.get("id", f"scene_{idx + 1:02d}"),
                    "start": round(eff_start, 4),
                    "end": round(eff_end, 4),
                    "cut_start": round(cut_start, 4),
                    "cut_end": round(cut_end, 4),
                    "duration": round(eff_end - eff_start, 4),
                    "transition": trans_type,
                    "overlap_out": round(overlap, 4),
                }
            )
        total_duration = float(scenes[-1]["end_time"])
        return timeline, round(total_duration, 4)

    cursor = 0.0
    for idx, sc in enumerate(scenes):
        dur = max(1.0, float(sc.get("duration", 5.0)))
        trans_type = sc.get("transition", "crossfade")
        trans_dur = float(sc.get("transition_duration", default_trans_dur))
        if idx == len(scenes) - 1 or trans_type == "cut":
            overlap = 0.0
        else:
            overlap = max(0.0, min(trans_dur, dur * 0.4, float(scenes[idx + 1].get("duration", 5.0)) * 0.4))
        start = cursor
        end = start + dur
        timeline.append(
            {
                "index": idx,
                "id": sc.get("id", f"scene_{idx + 1:02d}"),
                "start": round(start, 4),
                "end": round(end, 4),
                "cut_start": round(start, 4),
                "cut_end": round(end - overlap * 0.5, 4),
                "duration": round(dur, 4),
                "transition": trans_type,
                "overlap_out": round(overlap, 4),
            }
        )
        cursor = end - overlap
    total_duration = timeline[-1]["end"] if timeline else 0.0
    return timeline, round(total_duration, 4)
