#!/usr/bin/env python3
"""Animated Pillow subtitle renderer (6 presets) + SRT/ASS exporter."""

from __future__ import annotations

import json
import platform
import re
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import compute_scene_timeline

SUBTITLE_STYLES: dict[str, str] = {
    "karaoke_pop": "Karaoke Pop (Active Word Pill + Scale)",
    "anime_cinema": "Anime Cinema (Twilight Strip + Crisp Stroke)",
    "minimal_glass": "Minimal Glass (Frosted Pill + Word Highlight)",
    "neon_glow": "Neon Glow (Glowing Active Word Halo)",
    "bold_impact": "Bold Impact (High-Contrast Reels/Shorts)",
    "typewriter_box": "Typewriter Box (Accent Bar + Reveal)",
    "none": "No Burned-In Subtitles",
}


def find_unicode_font(bold: bool = True) -> str | None:
    """Cross-platform Unicode font discovery supporting Cyrillic, Latin, and Japanese."""
    sys_name = platform.system().lower()
    if sys_name == "linux":
        candidates = (
            [
                "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
                "/usr/share/fonts/truetype/lato/Lato-Heavy.ttf",
                "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/ubuntu/Ubuntu-M.ttf",
                "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            ]
        )
    elif sys_name == "darwin":
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        ]
    for p in candidates:
        if Path(p).is_file():
            return p
    return None


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = find_unicode_font(bold=bold)
    if path:
        try:
            return ImageFont.truetype(path, size=max(12, size))
        except OSError:
            pass
    return ImageFont.load_default()


def hex_to_rgb(color: str, fallback: tuple[int, int, int] = (255, 213, 79)) -> tuple[int, int, int]:
    c = (color or "").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) == 6:
        try:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
        except ValueError:
            pass
    return fallback


def build_global_cues(project_dir: Path, project: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect continuous or per-scene word timestamps into global timeline cues."""
    sub_cfg = project.get("subtitles", {})
    max_words = max(1, int(sub_cfg.get("max_words_per_line", 4)))
    timeline, total_dur = compute_scene_timeline(project)
    scenes = project.get("scenes", [])

    all_words: list[dict[str, Any]] = []
    full_words_rel = project.get("words_full_file")
    if project.get("narration_mode") == "continuous" and full_words_rel and (project_dir / full_words_rel).is_file():
        raw_words = json.loads((project_dir / full_words_rel).read_text(encoding="utf-8"))
        offset = float(project.get("pad_before", 0.25))
        max_end = max(0.5, total_dur - 0.08)
        for item in raw_words:
            st = min(max_end - 0.05, offset + float(item["start"]))
            en = min(max_end, offset + float(item["end"]))
            if en > st and str(item.get("word", "")).strip():
                all_words.append(
                    {
                        "word": str(item["word"]).strip(),
                        "start": round(st, 4),
                        "end": round(en, 4),
                        "speaker": item.get("speaker", ""),
                        "accent_color": item.get("accent_color", ""),
                    }
                )
    else:
        for tinfo, sc in zip(timeline, scenes):
            words_rel = sc.get("words_file")
            if not words_rel:
                continue
            wpath = project_dir / words_rel
            if not wpath.is_file():
                continue
            raw_words = json.loads(wpath.read_text(encoding="utf-8"))
            offset = float(tinfo["start"]) + (float(sc.get("pad_before", 0.35)) if sc.get("audio_file") else 0.25)
            max_end = float(tinfo["end"]) - 0.08
            for item in raw_words:
                st = min(max_end - 0.05, offset + float(item["start"]))
                en = min(max_end, offset + float(item["end"]))
                if en > st and str(item.get("word", "")).strip():
                    all_words.append({"word": str(item["word"]).strip(), "start": round(st, 4), "end": round(en, 4)})

    cues: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []
    for w in all_words:
        if buf and (len(buf) >= max_words or (w["start"] - buf[-1]["end"] > 0.65)):
            cues.append({"start": buf[0]["start"], "end": buf[-1]["end"] + 0.14, "words": buf})
            buf = []
        buf.append(w)
        if w["word"].endswith((".", "!", "?", "—")) and len(buf) >= 2:
            cues.append({"start": buf[0]["start"], "end": buf[-1]["end"] + 0.16, "words": buf})
            buf = []
    if buf:
        cues.append({"start": buf[0]["start"], "end": buf[-1]["end"] + 0.18, "words": buf})

    for i in range(len(cues) - 1):
        if cues[i]["end"] > cues[i + 1]["start"] - 0.02:
            cues[i]["end"] = max(cues[i]["words"][-1]["end"], cues[i + 1]["start"] - 0.02)
    return cues


def _fmt_srt_time(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def export_srt(cues: list[dict[str, Any]], out_path: Path) -> Path:
    lines: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        txt = " ".join(w["word"] for w in cue["words"])
        lines.append(f"{idx}\n{_fmt_srt_time(cue['start'])} --> {_fmt_srt_time(cue['end'])}\n{txt}\n")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def export_ass(cues: list[dict[str, Any]], width: int, height: int, sub_cfg: dict[str, Any], out_path: Path) -> Path:
    font_size = int(sub_cfg.get("font_size", 56) * (width / 1080.0))
    pos = sub_cfg.get("position", "bottom")
    align = 2 if pos == "bottom" else (5 if pos == "center" else 8)
    margin_v = int(height * 0.11) if pos != "center" else 20
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H004FD5FF,&H00101218,&H90000000,"
        f"-1,0,0,0,100,100,0,0,1,3,1,{align},48,48,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    for cue in cues:
        k_parts = []
        for w in cue["words"]:
            dur_cs = max(8, int(round((w["end"] - w["start"]) * 100)))
            k_parts.append(f"{{\\k{dur_cs}}}{w['word']}")
        events.append(f"Dialogue: 0,{_fmt_ass_time(cue['start'])},{_fmt_ass_time(cue['end'])},Default,,0,0,0,,{' '.join(k_parts)}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def _wrap_words_to_lines(
    draw: ImageDraw.ImageDraw,
    words: list[dict[str, Any]],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    transform_upper: bool = False,
) -> list[list[tuple[int, str, float]]]:
    """Return lines of (word_index, display_text, text_width)."""
    lines: list[list[tuple[int, str, float]]] = []
    cur: list[tuple[int, str, float]] = []
    cur_w = 0.0
    space_w = draw.textlength(" ", font=font)
    for idx, w in enumerate(words):
        txt = w["word"].upper() if transform_upper else w["word"]
        tw = draw.textlength(txt, font=font)
        add_w = tw + (space_w if cur else 0.0)
        if cur and cur_w + add_w > max_width:
            lines.append(cur)
            cur = [(idx, txt, tw)]
            cur_w = tw
        else:
            cur.append((idx, txt, tw))
            cur_w += add_w
    if cur:
        lines.append(cur)
    return lines


def render_cue_rgba(
    cue: dict[str, Any],
    active_word_idx: int,
    width: int,
    height: int,
    sub_cfg: dict[str, Any],
    alpha_mul: float = 1.0,
) -> np.ndarray:
    """Render a full-frame float32 RGBA subtitle overlay for one cue state."""
    style = sub_cfg.get("style", "karaoke_pop")
    if style == "none" or not cue.get("words"):
        return np.zeros((height, width, 4), dtype=np.float32)

    scale = width / 1080.0
    base_size = max(22, int(round(float(sub_cfg.get("font_size", 56)) * scale)))
    is_upper = style == "bold_impact"
    font = _load_font(base_size, bold=(style != "anime_cinema"))

    words = cue["words"]
    active_word = words[active_word_idx] if 0 <= active_word_idx < len(words) else words[0]
    word_accent = active_word.get("accent_color") or words[0].get("accent_color") or ""
    accent_rgb = hex_to_rgb(word_accent or sub_cfg.get("accent_color", "#FFD54F"))
    text_rgb = hex_to_rgb(sub_cfg.get("text_color", "#FFFFFF"), (255, 255, 255))
    bg_opacity = float(sub_cfg.get("bg_opacity", 0.72))
    pos = sub_cfg.get("position", "bottom")

    if style == "typewriter_box" and active_word_idx >= 0:
        visible_words = words[: active_word_idx + 1]
    else:
        visible_words = words

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    max_text_w = int(width * 0.84)
    lines = _wrap_words_to_lines(draw, visible_words, font, max_text_w, transform_upper=is_upper)
    if not lines:
        return np.zeros((height, width, 4), dtype=np.float32)

    space_w = draw.textlength(" ", font=font)
    line_h = int(round(base_size * 1.28))
    total_h = line_h * len(lines)
    max_line_w = max(sum(tw for _, _, tw in ln) + space_w * max(0, len(ln) - 1) for ln in lines)

    if pos == "top":
        start_y = int(height * 0.11)
    elif pos == "center":
        start_y = int((height - total_h) * 0.5)
    else:
        start_y = int(height * 0.83 - total_h)

    pad_x = int(28 * scale)
    pad_y = int(16 * scale)
    box_x0 = int((width - max_line_w) * 0.5 - pad_x)
    box_y0 = int(start_y - pad_y)
    box_x1 = int((width + max_line_w) * 0.5 + pad_x)
    box_y1 = int(start_y + total_h + pad_y * 0.65)

    # Backdrop layers per style
    if style == "anime_cinema":
        strip = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sd = ImageDraw.Draw(strip)
        sd.rectangle([0, box_y0 - int(10 * scale), width, box_y1 + int(10 * scale)], fill=(10, 12, 22, int(145 * bg_opacity)))
        img = Image.alpha_composite(img, strip)
        draw = ImageDraw.Draw(img)
    elif style == "minimal_glass":
        pill = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pill)
        r = int(20 * scale)
        pd.rounded_rectangle([box_x0, box_y0, box_x1, box_y1], radius=r, fill=(18, 22, 34, int(200 * bg_opacity)), outline=(255, 255, 255, 64), width=max(1, int(2 * scale)))
        img = Image.alpha_composite(img, pill)
        draw = ImageDraw.Draw(img)
    elif style == "typewriter_box":
        card = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        r = int(14 * scale)
        cd.rounded_rectangle([box_x0 - int(8 * scale), box_y0, box_x1, box_y1], radius=r, fill=(12, 14, 22, int(225 * bg_opacity)))
        cd.rounded_rectangle([box_x0 - int(8 * scale), box_y0 + int(6 * scale), box_x0 + int(2 * scale), box_y1 - int(6 * scale)], radius=4, fill=(*accent_rgb, 245))
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)

    glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if style in ("neon_glow", "karaoke_pop") else None
    glow_draw = ImageDraw.Draw(glow_layer) if glow_layer else None

    for li, ln in enumerate(lines):
        line_w = sum(tw for _, _, tw in ln) + space_w * max(0, len(ln) - 1)
        cx = (width - line_w) * 0.5
        cy = start_y + li * line_h
        for w_idx, txt, tw in ln:
            is_active = w_idx == active_word_idx
            if style == "karaoke_pop":
                if is_active:
                    px0, py0 = int(cx - 10 * scale), int(cy - 4 * scale)
                    px1, py1 = int(cx + tw + 10 * scale), int(cy + base_size + 8 * scale)
                    draw.rounded_rectangle([px0, py0, px1, py1], radius=int(12 * scale), fill=(*accent_rgb, 240))
                    if glow_draw:
                        glow_draw.rounded_rectangle([px0, py0, px1, py1], radius=int(12 * scale), fill=(*accent_rgb, 150))
                    fill = (16, 18, 28, 255)
                    stroke_fill = (255, 255, 255, 0)
                    stroke_w = 0
                else:
                    fill = (*text_rgb, 255)
                    stroke_fill = (10, 12, 20, 250)
                    stroke_w = max(3, int(4.5 * scale))
            elif style == "neon_glow":
                fill = (*accent_rgb, 255) if is_active else (*text_rgb, 245)
                stroke_fill = (10, 12, 22, 230)
                stroke_w = max(2, int(3 * scale))
                if glow_draw and is_active:
                    glow_draw.text((cx, cy), txt, font=font, fill=(*accent_rgb, 235))
            elif style == "bold_impact":
                fill = (*accent_rgb, 255) if is_active else (*text_rgb, 255)
                stroke_fill = (8, 8, 12, 255)
                stroke_w = max(3, int(5 * scale))
            elif style == "minimal_glass":
                fill = (*accent_rgb, 255) if is_active else (*text_rgb, 235)
                stroke_fill = (0, 0, 0, 120)
                stroke_w = max(1, int(1.5 * scale))
            elif style == "anime_cinema":
                fill = (*accent_rgb, 255) if is_active else (*text_rgb, 255)
                stroke_fill = (12, 14, 24, 245)
                stroke_w = max(2, int(3.5 * scale))
            else:  # typewriter_box
                fill = (*accent_rgb, 255) if is_active else (*text_rgb, 245)
                stroke_fill = (0, 0, 0, 140)
                stroke_w = max(1, int(2 * scale))

            draw.text((cx, cy), txt, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=stroke_fill)
            cx += tw + space_w

    if glow_layer is not None:
        glow_blur = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(4.0, 9.0 * scale)))
        img = Image.alpha_composite(glow_blur, img)

    arr = np.asarray(img, dtype=np.float32) / 255.0
    if alpha_mul < 1.0:
        arr[..., 3] *= max(0.0, alpha_mul)
    return arr


def render_hook_rgba(
    hook_cfg: dict[str, Any],
    width: int,
    height: int,
    alpha_mul: float = 1.0,
    y_shift_px: float = 0.0,
) -> np.ndarray:
    """Render animated opening Hook Title Card in the upper-middle safe zone."""
    title = (hook_cfg.get("title") or "").strip()
    subtitle = (hook_cfg.get("subtitle") or "").strip()
    if not title or not hook_cfg.get("enabled", False):
        return np.zeros((height, width, 4), dtype=np.float32)

    scale = width / 1080.0
    style = hook_cfg.get("style", "cinema_glow")
    accent_rgb = hex_to_rgb(hook_cfg.get("accent_color", "#FFD54F"))
    f_title = _load_font(max(24, int(round(64 * scale))), bold=True)
    f_sub = _load_font(max(16, int(round(30 * scale))), bold=False)

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    tw = draw.textlength(title, font=f_title)
    sw = draw.textlength(subtitle, font=f_sub) if subtitle else 0.0

    # Wrap title cleanly if wider than 82% frame width
    max_w = width * 0.82
    title_lines: list[str] = []
    if tw <= max_w:
        title_lines = [title]
    else:
        cur: list[str] = []
        for tok in title.split():
            cand = " ".join(cur + [tok])
            if cur and draw.textlength(cand, font=f_title) > max_w:
                title_lines.append(" ".join(cur))
                cur = [tok]
            else:
                cur.append(tok)
        if cur:
            title_lines.append(" ".join(cur))

    line_h = int(round(74 * scale))
    block_w = min(int(max_w), int(max([draw.textlength(ln, font=f_title) for ln in title_lines] + [sw])))
    total_h = line_h * len(title_lines) + (int(44 * scale) if subtitle else 0)
    top_y = int(height * 0.16 + y_shift_px * scale)
    pad_x = int(34 * scale)
    pad_y = int(20 * scale)

    if style in ("glass_badge", "bold_reel"):
        bg_col = (14, 18, 30, 210) if style == "glass_badge" else (12, 12, 18, 232)
        border_col = (*accent_rgb, 185) if style == "bold_reel" else (255, 255, 255, 78)
        draw.rounded_rectangle(
            [int((width - block_w) * 0.5 - pad_x), top_y - pad_y, int((width + block_w) * 0.5 + pad_x), top_y + total_h + pad_y],
            radius=int(20 * scale),
            fill=bg_col,
            outline=border_col,
            width=max(2, int(3 * scale)),
        )

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0)) if style == "cinema_glow" else None
    g_draw = ImageDraw.Draw(glow) if glow else None

    cy = top_y
    for ln in title_lines:
        lw = draw.textlength(ln, font=f_title)
        cx = (width - lw) * 0.5
        if g_draw:
            g_draw.text((cx, cy), ln, font=f_title, fill=(*accent_rgb, 210))
        draw.text(
            (cx, cy),
            ln,
            font=f_title,
            fill=(255, 255, 255, 255),
            stroke_width=max(2, int(4.5 * scale)),
            stroke_fill=(10, 12, 22, 245),
        )
        cy += line_h

    if subtitle:
        cx_s = (width - sw) * 0.5
        draw.text(
            (cx_s, cy + int(4 * scale)),
            subtitle,
            font=f_sub,
            fill=(*accent_rgb, 255),
            stroke_width=max(1, int(2.5 * scale)),
            stroke_fill=(10, 12, 22, 235),
        )

    if glow is not None:
        img = Image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=max(5.0, 11.0 * scale))), img)

    arr = np.asarray(img, dtype=np.float32) / 255.0
    if alpha_mul < 1.0:
        arr[..., 3] *= max(0.0, alpha_mul)
    return arr


class HookTitleCompositor:
    """Animated opening Hook Title Card compositor with quantized frame caching."""

    def __init__(self, hook_cfg: dict[str, Any], width: int, height: int) -> None:
        self.cfg = hook_cfg or {}
        self.width = width
        self.height = height
        self.enabled = bool(self.cfg.get("enabled", False)) and bool((self.cfg.get("title") or "").strip())
        self.duration = max(0.6, float(self.cfg.get("duration", 1.9)))
        self._cache: dict[tuple[int, int], np.ndarray] = {}

    def overlay_at(self, frame_rgb: np.ndarray, t_sec: float) -> np.ndarray:
        if not self.enabled or t_sec > self.duration:
            return frame_rgb
        fade_in = min(1.0, t_sec / 0.35)
        fade_out = min(1.0, (self.duration - t_sec) / 0.35)
        alpha = max(0.0, min(fade_in, fade_out))
        slide = (1.0 - (1.0 - (1.0 - fade_in) ** 3)) * 24.0
        key = (int(round(alpha * 12)), int(round(slide / 3.0)))
        if key not in self._cache:
            if len(self._cache) > 24:
                self._cache.clear()
            self._cache[key] = render_hook_rgba(self.cfg, self.width, self.height, alpha_mul=key[0] / 12.0, y_shift_px=key[1] * 3.0)
        ov = self._cache[key]
        a = ov[..., 3:4]
        return ov[..., :3] * a + frame_rgb * (1.0 - a)


class SubtitleCompositor:
    """Fast frame-cached RGBA subtitle compositor for 60fps video rendering."""

    def __init__(self, cues: list[dict[str, Any]], width: int, height: int, sub_cfg: dict[str, Any]) -> None:
        self.cues = cues
        self.width = width
        self.height = height
        self.sub_cfg = sub_cfg
        self.enabled = bool(sub_cfg.get("enabled", True)) and sub_cfg.get("style", "karaoke_pop") != "none"
        self._cache: dict[tuple[int, int, int], np.ndarray] = {}

    def overlay_at(self, frame_rgb: np.ndarray, t_sec: float) -> np.ndarray:
        if not self.enabled or not self.cues:
            return frame_rgb

        cue_idx = -1
        for idx, c in enumerate(self.cues):
            if c["start"] <= t_sec <= c["end"]:
                cue_idx = idx
                break
        if cue_idx < 0:
            return frame_rgb

        cue = self.cues[cue_idx]
        active_idx = -1
        for wi, w in enumerate(cue["words"]):
            if w["start"] <= t_sec <= w["end"]:
                active_idx = wi
                break
            if t_sec > w["end"]:
                active_idx = wi

        fade_in = min(1.0, (t_sec - cue["start"]) / 0.12)
        fade_out = min(1.0, (cue["end"] - t_sec) / 0.12)
        fade = max(0.0, min(fade_in, fade_out))
        fade_bucket = int(round(fade * 8.0))
        key = (cue_idx, active_idx, fade_bucket)

        if key not in self._cache:
            if len(self._cache) > 24:
                self._cache.clear()
            self._cache[key] = render_cue_rgba(cue, active_idx, self.width, self.height, self.sub_cfg, alpha_mul=fade_bucket / 8.0)

        ov = self._cache[key]
        a = ov[..., 3:4]
        return ov[..., :3] * a + frame_rgb * (1.0 - a)


def render_preview_png(
    sub_cfg: dict[str, Any],
    sample_text: str = "Тёплый закат над старым храмом...",
    width: int = 1080,
    height: int = 1920,
) -> bytes:
    """Render a transparent or studio-backdrop PNG preview of a subtitle style for Studio UI."""
    words_list = [tok for tok in re.split(r"\s+", sample_text.strip()) if tok][:6]
    if not words_list:
        words_list = ["Nano", "Video", "Banano"]
    cue = {
        "start": 0.0,
        "end": 3.0,
        "words": [{"word": w, "start": i * 0.4, "end": (i + 1) * 0.4} for i, w in enumerate(words_list)],
    }
    active = min(1, len(words_list) - 1)
    rgba = render_cue_rgba(cue, active, width, height, sub_cfg, alpha_mul=1.0)
    u8 = (np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)
    buf = BytesIO()
    Image.fromarray(u8, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()
