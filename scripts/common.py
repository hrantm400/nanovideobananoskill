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
    "low": {"amp_x": 24.0, "amp_y": 8.0, "dolly_z": 36.0, "yaw_deg": -0.9, "pitch_deg": 0.35, "base_zoom": 1.10, "l1_blur": 0.6},
    "medium": {"amp_x": 44.0, "amp_y": 14.0, "dolly_z": 68.0, "yaw_deg": -1.55, "pitch_deg": 0.55, "base_zoom": 1.15, "l1_blur": 1.0},
    "high": {"amp_x": 68.0, "amp_y": 22.0, "dolly_z": 105.0, "yaw_deg": -2.2, "pitch_deg": 0.85, "base_zoom": 1.22, "l1_blur": 1.5},
}

CAMERA_PRESETS = [
    "cinematic_sweep",
    "dolly_in",
    "dolly_out",
    "orbit_left",
    "orbit_right",
    "gentle_float",
]

FX_PRESETS = ["fairy_motes", "petals", "embers", "stars", "rain", "none"]
TRANSITION_PRESETS = ["crossfade", "dip_black", "zoom_fade", "cut"]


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
    """Compute exact start/end times and overlap durations for all scenes."""
    scenes = project.get("scenes", [])
    timeline: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, sc in enumerate(scenes):
        dur = max(1.0, float(sc.get("duration", 5.0)))
        trans_type = sc.get("transition", "crossfade")
        trans_dur = float(sc.get("transition_duration", 0.6))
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
                "duration": round(dur, 4),
                "transition": trans_type,
                "overlap_out": round(overlap, 4),
            }
        )
        cursor = end - overlap
    total_duration = timeline[-1]["end"] if timeline else 0.0
    return timeline, round(total_duration, 4)
