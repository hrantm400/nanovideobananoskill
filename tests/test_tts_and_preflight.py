"""Offline tests for multi-speaker dialogue parsing, keyword alignment, and Smart Preflight QA."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from common import save_project
from preflight import run_preflight
from tts_engine import align_scenes_to_keywords, estimate_word_timings, parse_dialogue_segments


def test_parse_dialogue_segments_single_and_multi() -> None:
    single = parse_dialogue_segments("Just one plain story line.")
    assert len(single) == 1 and single[0]["speaker"] == ""

    multi = parse_dialogue_segments("Рассказчик: Тихий ветер.\nГероиня: Время замерло.")
    assert len(multi) == 2
    assert multi[0] == {"speaker": "Рассказчик", "text": "Тихий ветер."}
    assert multi[1] == {"speaker": "Героиня", "text": "Время замерло."}


def test_align_scenes_to_keywords() -> None:
    words = estimate_word_timings("На вершине холма ветер шептал имена звёзд", 4.0)
    proj = {
        "pacing": "dynamic",
        "scenes": [
            {"id": "s1", "trigger_word": "вершине"},
            {"id": "s2", "trigger_word": "ветер"},
            {"id": "s3", "trigger_word": "звёзд"},
        ],
    }
    aligned = align_scenes_to_keywords(proj, words, audio_dur=4.0, pad_before=0.25, pad_after=0.65)
    assert len(aligned) == 3
    assert aligned[0]["start"] == 0.0
    assert aligned[0]["end"] == aligned[1]["start"]
    assert aligned[1]["end"] == aligned[2]["start"]
    assert aligned[2]["end"] > 4.5


def _write_dummy_wav(path: Path, dur: float = 2.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        wf.writeframes(np.zeros((int(48000 * dur), 2), dtype=np.int16).tobytes())


def test_preflight_detects_clean_and_broken_projects(tmp_path: Path) -> None:
    # Build clean 2-scene project
    for sid, is_rgba in (("scene_01", True), ("scene_02", False)):
        ldir = tmp_path / "scenes" / sid / "layers"
        ldir.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (180, 320), (30, 40, 80)).save(ldir / "L1.png")
        if is_rgba:
            fg = Image.new("RGBA", (180, 320), (0, 0, 0, 0))
            fg.paste((255, 100, 120, 255), (40, 80, 120, 200))
            fg.save(ldir / "L2.png")
        else:
            Image.new("L", (180, 320), 128).save(tmp_path / "scenes" / sid / "depth_map.png")

    _write_dummy_wav(tmp_path / "audio" / "narration_full.wav", 4.0)
    _write_dummy_wav(tmp_path / "audio" / "bgm.wav", 4.0)
    _write_dummy_wav(tmp_path / "audio" / "sfx_track.wav", 4.0)
    (tmp_path / "audio" / "narration_words.json").write_text(
        json.dumps(
            [
                {"word": "На", "start": 0.1, "end": 0.3},
                {"word": "вершине", "start": 0.35, "end": 0.9},
                {"word": "ветер", "start": 1.6, "end": 2.2},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    proj = {
        "narration_mode": "continuous",
        "pacing": "dynamic",
        "hook": {"enabled": True, "title": "TITLE", "duration": 1.5},
        "video": {"width": 1080, "height": 1920, "crf": 16, "film_grain": 0.0},
        "tts": {"provider": "edge-tts"},
        "subtitles": {"enabled": True, "style": "karaoke_pop", "position": "bottom", "font_size": 56, "max_words_per_line": 4},
        "bgm": {"enabled": True},
        "sfx": {"enabled": True},
        "scenes": [
            {"id": "scene_01", "trigger_word": "вершине", "start_time": 0.0, "end_time": 1.8, "camera_preset": "punch_dolly_in", "layers": [{"file": "L1.png", "z": 2000}, {"file": "L2.png", "z": 900}]},
            {"id": "scene_02", "trigger_word": "ветер", "start_time": 1.8, "end_time": 4.2, "camera_preset": "whip_pan_right", "depth_25d": True, "layers": [{"file": "L1.png", "z": 1000}]},
        ],
    }
    save_project(tmp_path, proj)
    clean_qa = run_preflight(tmp_path)
    assert clean_qa["ok"] is True
    assert clean_qa["score"] == 100

    # Inject multiple issues and ensure preflight catches them
    proj["video"]["width"] = 1081  # odd resolution error
    proj["video"]["film_grain"] = 0.02  # bitrate warning
    proj["subtitles"]["position"] = "top"  # hook collision warning
    proj["scenes"][1]["trigger_word"] = "несуществующее"  # unmatched keyword warning
    (tmp_path / "scenes" / "scene_02" / "depth_map.png").unlink()  # missing depth warning
    save_project(tmp_path, proj)
    bad_qa = run_preflight(tmp_path)
    assert bad_qa["ready"] is False
    codes = {i["code"] for i in bad_qa["errors"] + bad_qa["warnings"]}
    assert {"ODD_RESOLUTION", "HIGH_GRAIN_BITRATE", "HOOK_SUBTITLE_COLLISION", "UNMATCHED_TRIGGER_WORD", "MISSING_DEPTH_MAP"} <= codes
