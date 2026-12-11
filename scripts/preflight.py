#!/usr/bin/env python3
"""Smart Preflight QA checker for NanoVideoBanano projects before rendering."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from common import PACING_PRESETS, compute_scene_timeline, load_project


def _norm_tok(tok: str) -> str:
    return re.sub(r"[^\wа-яА-ЯёЁ]", "", tok.lower()).replace("ё", "е")


def run_preflight(project_dir: Path) -> dict[str, Any]:
    """Run non-destructive validation across system tools, assets, sync, pacing, and safe zones."""
    pdir, project = load_project(project_dir)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    info: list[dict[str, str]] = []

    def add(bucket: list[dict[str, str]], code: str, message: str, scene_id: str = "") -> None:
        item = {"code": code, "message": message}
        if scene_id:
            item["scene_id"] = scene_id
        bucket.append(item)

    # 1. System tools
    if shutil.which("ffmpeg") is None:
        add(errors, "MISSING_FFMPEG", "ffmpeg is not installed or missing from PATH.")
    if shutil.which("ffprobe") is None:
        add(errors, "MISSING_FFPROBE", "ffprobe is not installed or missing from PATH.")

    # 2. Video & encoding sanity
    vid = project.get("video", {})
    w = int(vid.get("width", 1080))
    h = int(vid.get("height", 1920))
    if w <= 0 or h <= 0 or (w % 2 != 0) or (h % 2 != 0):
        add(errors, "ODD_RESOLUTION", f"Video dimensions ({w}x{h}) must be positive even integers for yuv420p H.264.")

    grain = float(vid.get("film_grain", 0.0))
    crf = int(vid.get("crf", 16))
    if grain > 0.01 and crf <= 17:
        add(warnings, "HIGH_GRAIN_BITRATE", f"film_grain={grain:.3f} with CRF {crf} will inflate MP4 file size (~4-5x). Consider 0.000-0.004.")

    scenes = project.get("scenes", [])
    if not scenes:
        add(errors, "NO_SCENES", "Project has no scenes defined in project.json.")
        return {
            "ok": False,
            "ready": False,
            "score": 0,
            "summary": {"errors": len(errors), "warnings": len(warnings), "info": len(info), "scenes": 0, "duration": 0.0},
            "errors": errors,
            "warnings": warnings,
            "info": info,
        }

    # 3. Timeline & pacing checks
    timeline, total_dur = compute_scene_timeline(project)
    pacing_name = project.get("pacing", "dynamic")
    pacing_cfg = PACING_PRESETS.get(pacing_name, PACING_PRESETS["dynamic"])

    prev_cam = None
    for idx, (sc, ti) in enumerate(zip(scenes, timeline)):
        sid = sc.get("id", f"scene_{idx + 1:02d}")
        dur = float(ti["duration"])
        cut_span = float(ti["cut_end"]) - float(ti["cut_start"])
        if cut_span < 0.85:
            add(warnings, "SHORT_SHOT", f"Shot duration is very short ({cut_span:.2f}s < 0.85s); transitions may feel rushed.", sid)
        if pacing_name in ("dynamic", "hyper") and cut_span > 4.6:
            add(warnings, "STATIC_HOLD", f"Shot lasts {cut_span:.2f}s in '{pacing_name}' pacing (target ~{pacing_cfg['target_beat_sec']}s). Consider splitting on another keyword.", sid)

        cam = sc.get("camera_preset", "punch_dolly_in")
        if prev_cam is not None and cam == prev_cam:
            add(warnings, "REPEATED_CAMERA", f"Uses the same camera preset '{cam}' as the previous shot.", sid)
        prev_cam = cam

        # 4. Scene layers & RGBA alpha check
        layers_dir = pdir / "scenes" / sid / "layers"
        layers = sc.get("layers", [])
        if not layers:
            add(errors, "NO_LAYERS", f"Scene {sid} has no layers configured.", sid)
            continue

        base_size = None
        existing_layers = 0
        for li, item in enumerate(layers):
            fpath = Path(item["file"])
            if not fpath.is_absolute():
                fpath = layers_dir / fpath
            if not fpath.is_file():
                add(errors, "MISSING_LAYER_FILE", f"Missing layer file: {fpath.name}", sid)
                continue
            existing_layers += 1
            try:
                with Image.open(fpath) as im:
                    if base_size is None:
                        base_size = im.size
                    elif im.size != base_size:
                        add(warnings, "LAYER_SIZE_MISMATCH", f"Layer {fpath.name} size {im.size} differs from L1 {base_size}.", sid)
                    if li > 0:
                        if im.mode not in ("RGBA", "LA"):
                            add(errors, "OPAQUE_FOREGROUND_LAYER", f"Layer {fpath.name} mode is {im.mode}; foreground layers must be RGBA.", sid)
                        else:
                            alpha0 = float((np.asarray(im)[..., -1] == 0).mean() * 100.0)
                            if alpha0 < 1.0:
                                add(errors, "NO_TRANSPARENCY", f"Layer {fpath.name} has only {alpha0:.2f}% transparent pixels.", sid)
            except Exception as exc:
                add(errors, "CORRUPT_IMAGE", f"Failed opening {fpath.name}: {exc}", sid)

        # 5. Local 2.5D depth-map check for 1-layer rapid shots
        if existing_layers == 1 and sc.get("depth_25d", True):
            dm_path = pdir / "scenes" / sid / "depth_map.png"
            if not dm_path.is_file():
                add(warnings, "MISSING_DEPTH_MAP", "1-layer shot has depth_25d=true but no depth_map.png. Run depth_engine.py for real 3D parallax.", sid)

    # 6. Narration & keyword trigger alignment checks
    tts_prov = project.get("tts", {}).get("provider", "edge-tts")
    narration_mode = project.get("narration_mode", "per_scene")
    if tts_prov != "none":
        if narration_mode == "continuous":
            full_audio = pdir / (project.get("audio_full_file") or "audio/narration_full.wav")
            full_words = pdir / (project.get("words_full_file") or "audio/narration_words.json")
            if not full_audio.is_file() or not full_words.is_file():
                add(warnings, "MISSING_NARRATION_AUDIO", "Continuous narration WAV/words missing. Run tts_engine.py before rendering.")
            else:
                words_data = json.loads(full_words.read_text(encoding="utf-8"))
                norm_words = [_norm_tok(item.get("word", "")) for item in words_data]
                cursor = 0
                for idx in range(1, len(scenes)):
                    sc = scenes[idx]
                    sid = sc.get("id", f"scene_{idx + 1:02d}")
                    trig = _norm_tok(sc.get("trigger_word", ""))
                    if not trig:
                        add(warnings, "MISSING_TRIGGER_WORD", "No trigger_word set; cut uses even time fallback.", sid)
                        continue
                    prefix = trig[: max(3, len(trig) - 1)]
                    found = None
                    for wi in range(cursor, len(norm_words)):
                        wt = norm_words[wi]
                        if wt == trig or (len(prefix) >= 3 and wt.startswith(prefix)):
                            found = wi
                            break
                    if found is None:
                        add(warnings, "UNMATCHED_TRIGGER_WORD", f"Trigger keyword '{sc.get('trigger_word')}' was not found sequentially in narration_words.json.", sid)
                    else:
                        cursor = found + 1
        else:
            for sc in scenes:
                sid = sc.get("id", "")
                if (sc.get("narration") or "").strip():
                    af = sc.get("audio_file")
                    if not af or not (pdir / af).is_file():
                        add(warnings, "MISSING_SCENE_AUDIO", "Scene narration text has no synthesized WAV yet.", sid)

    # 7. Subtitles, Hook & Safe-Zone collision checks
    sub_cfg = project.get("subtitles", {})
    hook_cfg = project.get("hook", {})
    if sub_cfg.get("enabled", True) and sub_cfg.get("style", "karaoke_pop") != "none":
        if hook_cfg.get("enabled", False) and sub_cfg.get("position", "bottom") == "top":
            add(warnings, "HOOK_SUBTITLE_COLLISION", "Opening Hook Title Card and top-positioned subtitles overlap in the upper frame.")
        if int(sub_cfg.get("font_size", 56)) > 76:
            add(warnings, "OVERSIZED_SUBTITLES", f"font_size={sub_cfg.get('font_size')} may wrap excessively on {w}x{h}.")
        if h > w and int(sub_cfg.get("max_words_per_line", 4)) > 6:
            add(warnings, "DENSE_VERTICAL_CAPTIONS", "max_words_per_line > 6 on vertical 9:16 video reduces readability.")

    if hook_cfg.get("enabled", False) and len((hook_cfg.get("title") or "").strip()) > 42:
        add(warnings, "LONG_HOOK_TITLE", "Hook title exceeds 42 characters and may wrap into 3+ lines.")

    # 8. Audio track readiness info
    if project.get("bgm", {}).get("enabled", True) and not (pdir / "audio" / "bgm.wav").is_file():
        add(info, "BGM_AUTO_BUILD", "audio/bgm.wav is not pre-generated yet (will auto-generate during render).")
    if project.get("sfx", {}).get("enabled", True) and not (pdir / "audio" / "sfx_track.wav").is_file():
        add(info, "SFX_AUTO_BUILD", "audio/sfx_track.wav is not pre-generated yet (will auto-generate during render).")

    score = max(0, min(100, 100 - 25 * len(errors) - 7 * len(warnings)))
    ready = len(errors) == 0
    return {
        "ok": ready,
        "ready": ready,
        "score": score,
        "summary": {
            "errors": len(errors),
            "warnings": len(warnings),
            "info": len(info),
            "scenes": len(scenes),
            "duration": total_dur,
        },
        "errors": errors,
        "warnings": warnings,
        "info": info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Smart Preflight QA before rendering.")
    parser.add_argument("--project", required=True, help="Path to NanoVideoBanano project directory")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on warnings as well as errors")
    args = parser.parse_args()

    res = run_preflight(Path(args.project))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res["ready"] or (args.strict and res["summary"]["warnings"] > 0):
        sys.exit(1)


if __name__ == "__main__":
    main()
