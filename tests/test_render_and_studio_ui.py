"""Offline end-to-end synthetic render test (180x320) + live Studio Web UI HTTP test."""

from __future__ import annotations

import json
import subprocess
import threading
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
from PIL import Image

from common import save_project
from render_video import render_project
from studio_ui import StudioState, make_handler


def _make_mini_project(pdir: Path) -> None:
    for sid, col in (("scene_01", (40, 70, 140)), ("scene_02", (140, 60, 90))):
        ldir = pdir / "scenes" / sid / "layers"
        ldir.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (180, 320), col).save(ldir / "L1.png")
        Image.new("L", (180, 320), 160).save(pdir / "scenes" / sid / "depth_map.png")

    audio_dir = pdir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    with wave.open(str(audio_dir / "narration_full.wav"), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        t = np.arange(int(48000 * 1.6), dtype=np.float32) / 48000.0
        tone = (np.sin(2 * np.pi * 220.0 * t) * 0.2 * 32767.0).astype(np.int16)
        wf.writeframes(np.stack([tone, tone], axis=1).tobytes())

    (audio_dir / "narration_words.json").write_text(
        json.dumps(
            [
                {"word": "Hello", "start": 0.1, "end": 0.6},
                {"word": "wind", "start": 0.7, "end": 1.3},
            ]
        ),
        encoding="utf-8",
    )

    proj = {
        "version": 3,
        "title": "Mini Render Test",
        "language": "en",
        "story": "Hello wind",
        "narration_mode": "continuous",
        "pacing": "dynamic",
        "pad_before": 0.15,
        "pad_after": 0.35,
        "audio_full_file": "audio/narration_full.wav",
        "words_full_file": "audio/narration_words.json",
        "hook": {"enabled": True, "title": "MINI TEST", "subtitle": "2.5D", "duration": 0.9, "style": "cinema_glow"},
        "video": {"width": 180, "height": 320, "fps": 10, "color_grade": "anime_twilight", "grade_strength": 0.6, "film_grain": 0.0, "crf": 22, "preset": "ultrafast", "output_name": "final_video_60fps.mp4"},
        "tts": {"provider": "edge-tts", "voice": "en-US-AndrewNeural"},
        "subtitles": {"enabled": True, "style": "karaoke_pop", "position": "bottom", "font_size": 48, "max_words_per_line": 3, "accent_color": "#FFD54F"},
        "bgm": {"enabled": True, "source": "procedural", "mood": "anime_twilight", "volume": 0.25, "duck_db": -14.0, "fade_in": 0.2, "fade_out": 0.3},
        "sfx": {"enabled": True, "volume": 0.4},
        "scenes": [
            {"id": "scene_01", "trigger_word": "Hello", "start_time": 0.0, "end_time": 1.0, "camera_preset": "punch_dolly_in", "depth_25d": True, "fx": {"type": "fairy_motes", "count": 8, "seed": 1}, "transition": "zoom_punch", "transition_duration": 0.3, "layers": [{"file": "L1.png", "z": 1000}]},
            {"id": "scene_02", "trigger_word": "wind", "start_time": 1.0, "end_time": 2.1, "camera_preset": "whip_pan_right", "depth_25d": True, "fx": {"type": "petals", "count": 8, "seed": 2}, "transition": "crossfade", "transition_duration": 0.3, "layers": [{"file": "L1.png", "z": 1000}]},
        ],
    }
    save_project(pdir, proj)


def test_end_to_end_mini_render_and_studio_ui(tmp_path: Path) -> None:
    _make_mini_project(tmp_path)
    res = render_project(tmp_path, quality="final")
    assert res["ok"] is True
    mp4 = Path(res["output_mp4"])
    assert mp4.is_file() and mp4.stat().st_size > 5000
    assert Path(res["subtitles_srt"]).is_file()
    assert Path(res["qa_keyframes"]).is_file()

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,sample_rate", "-of", "json", str(mp4)],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    types = {s["codec_type"]: s for s in streams}
    assert types["video"]["codec_name"] == "h264"
    assert types["audio"]["codec_name"] == "aac"
    assert types["audio"]["sample_rate"] == "48000"

    # Spin up in-process Studio server on ephemeral port 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(StudioState(tmp_path)))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        html = opener.open(f"http://127.0.0.1:{port}/", timeout=5).read()
        assert b"NanoVideoBanano Studio" in html

        qa = json.loads(opener.open(f"http://127.0.0.1:{port}/api/preflight", timeout=5).read().decode())
        assert qa["ok"] is True

        prov = json.loads(opener.open(f"http://127.0.0.1:{port}/api/providers", timeout=5).read().decode())
        assert "anime_twilight" in prov["color_grades"]

        req_sub = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/preview-subtitle",
            data=json.dumps({"subtitles": {"style": "minimal_glass"}, "sample_text": "Test", "width": 180, "height": 320}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        assert opener.open(req_sub, timeout=5).read()[:8] == b"\x89PNG\r\n\x1a\n"

        req_range = urllib.request.Request(f"http://127.0.0.1:{port}/files/output/final_video_60fps.mp4", headers={"Range": "bytes=0-255"})
        resp_range = opener.open(req_range, timeout=5)
        assert resp_range.status == 206 and len(resp_range.read()) == 256
    finally:
        server.shutdown()
        server.server_close()
