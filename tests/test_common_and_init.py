"""Offline tests for common helpers, timeline math, secrets, and init_project."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from common import compute_scene_timeline, get_secret, load_project, save_secrets


def test_init_project_creates_v3_structure(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    res = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "init_project.py"),
            "--title",
            "Test Story",
            "--story",
            "First beat happens here. Second beat ends cleanly.",
            "--language",
            "en",
            "--aspect-ratio",
            "9:16",
            "--pacing",
            "dynamic",
            "--narration-mode",
            "continuous",
            "--base-dir",
            str(tmp_path),
            "--timestamp",
            "proj_01",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(res.stdout)
    assert payload["ok"] is True
    assert payload["width"] == 1080
    assert payload["height"] == 1920
    assert payload["scene_count"] >= 2

    pdir, proj = load_project(tmp_path / "proj_01")
    assert proj["version"] == 3
    assert proj["sfx"]["enabled"] is True
    assert proj["video"]["film_grain"] == 0.0
    assert (pdir / "audio").is_dir()
    assert (pdir / "qa").is_dir()
    assert (pdir / "output").is_dir()


def test_compute_scene_timeline_continuous_and_per_scene() -> None:
    continuous_proj = {
        "narration_mode": "continuous",
        "pacing": "dynamic",
        "scenes": [
            {"id": "s1", "start_time": 0.0, "end_time": 2.0, "transition": "zoom_punch"},
            {"id": "s2", "start_time": 2.0, "end_time": 4.5, "transition": "crossfade"},
        ],
    }
    tl, total = compute_scene_timeline(continuous_proj)
    assert len(tl) == 2
    assert total == 4.5
    assert tl[0]["overlap_out"] > 0.0
    assert tl[0]["end"] > tl[1]["start"]

    per_scene_proj = {
        "narration_mode": "per_scene",
        "pacing": "chill",
        "scenes": [
            {"id": "s1", "duration": 4.0, "transition": "crossfade", "transition_duration": 0.5},
            {"id": "s2", "duration": 4.0, "transition": "crossfade", "transition_duration": 0.5},
        ],
    }
    tl2, total2 = compute_scene_timeline(per_scene_proj)
    assert len(tl2) == 2
    assert abs(total2 - 7.5) < 1e-3


def test_save_and_read_secrets(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    env_file = save_secrets({"ELEVENLABS_API_KEY": "sk_test_123"}, tmp_path)
    assert env_file.name == ".env.local"
    assert get_secret("ELEVENLABS_API_KEY", tmp_path) == "sk_test_123"
