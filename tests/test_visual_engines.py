"""Offline tests for color grading, 6 subtitle presets, SRT/ASS export, and Hook Title Card."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from color_grade import apply_color_grade
from common import COLOR_GRADES
from subtitle_engine import (
    SUBTITLE_STYLES,
    HookTitleCompositor,
    export_ass,
    export_srt,
    render_preview_png,
)


def test_color_grade_all_presets_and_grain() -> None:
    src = np.full((64, 64, 3), 0.5, dtype=np.float32)
    for preset in COLOR_GRADES:
        out = apply_color_grade(src, preset=preset, strength=0.7, grain_amount=0.01, seed=42)
        assert out.shape == src.shape
        assert out.dtype == np.float32
        assert float(out.min()) >= 0.0 and float(out.max()) <= 1.0


def test_subtitle_presets_cyrillic_and_export(tmp_path: Path) -> None:
    for style in SUBTITLE_STYLES:
        if style == "none":
            continue
        png = render_preview_png(
            {"style": style, "position": "bottom", "font_size": 48, "accent_color": "#FFD54F"},
            sample_text="Ветер шептал имена звёзд",
            width=360,
            height=640,
        )
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png) > 500

    cues = [
        {
            "start": 0.2,
            "end": 1.6,
            "words": [
                {"word": "Привет", "start": 0.2, "end": 0.8},
                {"word": "мир", "start": 0.85, "end": 1.4},
            ],
        }
    ]
    srt_path = export_srt(cues, tmp_path / "subtitles.srt")
    ass_path = export_ass(cues, 1080, 1920, {"font_size": 56}, tmp_path / "subtitles.ass")
    assert "00:00:00,200 --> 00:00:01,600" in srt_path.read_text(encoding="utf-8")
    assert "{\\k" in ass_path.read_text(encoding="utf-8")


def test_hook_title_compositor_renders_within_duration() -> None:
    comp = HookTitleCompositor(
        {"enabled": True, "title": "СУМЕРКИ У ТОРИИ", "subtitle": "2.5D Story", "duration": 1.8, "style": "cinema_glow"},
        width=360,
        height=640,
    )
    frame = np.zeros((640, 360, 3), dtype=np.float32)
    at_mid = comp.overlay_at(frame, 0.8)
    at_after = comp.overlay_at(frame, 2.5)
    assert float(at_mid.max()) > 0.2
    assert float(at_after.max()) == 0.0
