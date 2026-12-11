"""Offline tests for CC0 BGM synthesis and transitional SFX generation."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from bgm_engine import MOOD_SPECS, synthesize_cc0_bgm
from common import save_project
from sfx_engine import build_sfx_track


def test_synthesize_cc0_bgm_outputs_valid_48k_stereo_wav(tmp_path: Path) -> None:
    out_wav = tmp_path / "bgm.wav"
    synthesize_cc0_bgm("anime_twilight", duration=2.5, out_wav=out_wav, seed=7)
    assert out_wav.is_file()
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 48000
        assert wf.getsampwidth() == 2
        frames = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    assert len(frames) > 48000 * 2
    assert float(np.max(np.abs(frames))) > 500.0


def test_all_bgm_moods_exist() -> None:
    assert len(MOOD_SPECS) >= 6


def test_build_sfx_track_places_transition_events(tmp_path: Path) -> None:
    proj = {
        "narration_mode": "continuous",
        "pacing": "dynamic",
        "hook": {"enabled": True, "title": "HOOK"},
        "sfx": {"enabled": True, "volume": 0.45},
        "scenes": [
            {"id": "scene_01", "start_time": 0.0, "end_time": 1.5, "transition": "zoom_punch"},
            {"id": "scene_02", "start_time": 1.5, "end_time": 3.0, "transition": "whip_right"},
            {"id": "scene_03", "start_time": 3.0, "end_time": 4.5, "transition": "light_leak"},
        ],
    }
    save_project(tmp_path, proj)
    res = build_sfx_track(tmp_path, proj)
    assert res["ok"] is True
    assert res["enabled"] is True
    assert len(res["events"]) == 3  # hook_intro_chime + 2 transitions
    sfx_wav = Path(res["sfx_wav"])
    assert sfx_wav.is_file()
    with wave.open(str(sfx_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 48000
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    assert float(np.max(np.abs(pcm))) > 500.0
