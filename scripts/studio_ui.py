#!/usr/bin/env python3
"""Zero-dependency local Studio Web UI for NanoVideoBanano."""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from bgm_engine import MOOD_SPECS, prepare_bgm
from common import (
    CAMERA_PRESETS,
    COLOR_GRADES,
    FX_PRESETS,
    HOOK_STYLES,
    PACING_PRESETS,
    TRANSITION_PRESETS,
    load_project,
    probe_media_duration,
    save_project,
    save_secrets,
)
from depth_engine import generate_project_depth_maps
from preflight import run_preflight
from render_video import render_project
from sfx_engine import build_sfx_track
from subtitle_engine import SUBTITLE_STYLES, render_preview_png
from tts_engine import align_scenes_to_keywords, check_providers, synthesize_continuous_story, synthesize_scene

HTML_PATH = Path(__file__).resolve().parent / "studio_ui.html"


class StudioState:
    def __init__(self, project_dir: Path) -> None:
        self.project_dir = project_dir.resolve()
        self.render_lock = threading.Lock()
        self.render_thread: threading.Thread | None = None


def resolve_latest_project(base_dir: Path) -> Path:
    if (base_dir / "project.json").is_file():
        return base_dir.resolve()
    candidates = sorted([p for p in base_dir.iterdir() if p.is_dir() and (p / "project.json").is_file()])
    if not candidates:
        raise FileNotFoundError(f"No project.json found in or under {base_dir}")
    return candidates[-1].resolve()


def make_handler(state: StudioState) -> type[BaseHTTPRequestHandler]:
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: Any, code: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _serve_file(self, rel_path: str) -> None:
            clean = unquote(rel_path).lstrip("/")
            target = (state.project_dir / clean).resolve()
            if not str(target).startswith(str(state.project_dir)) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            size = target.stat().st_size
            ctype, _ = mimetypes.guess_type(str(target))
            ctype = ctype or "application/octet-stream"
            range_hdr = self.headers.get("Range")
            if range_hdr and range_hdr.startswith("bytes="):
                m = re.match(r"bytes=(\d+)-(\d*)", range_hdr)
                if m:
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                    end = min(end, size - 1)
                    if start <= end < size:
                        chunk_len = end - start + 1
                        self.send_response(HTTPStatus.PARTIAL_CONTENT)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                        self.send_header("Content-Length", str(chunk_len))
                        self.end_headers()
                        with target.open("rb") as f:
                            f.seek(start)
                            self.wfile.write(f.read(chunk_len))
                        return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with target.open("rb") as f:
                while chunk := f.read(65536):
                    self.wfile.write(chunk)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path == "/":
                    html = HTML_PATH.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                elif path == "/api/project":
                    _, proj = load_project(state.project_dir)
                    self._send_json(proj)
                elif path == "/api/preflight":
                    self._send_json(run_preflight(state.project_dir))
                elif path == "/api/providers":
                    self._send_json(
                        {
                            "tts": check_providers(state.project_dir),
                            "subtitle_styles": SUBTITLE_STYLES,
                            "bgm_moods": {k: v["label"] for k, v in MOOD_SPECS.items()},
                            "camera_presets": CAMERA_PRESETS,
                            "fx_presets": FX_PRESETS,
                            "transition_presets": TRANSITION_PRESETS,
                            "pacing_presets": list(PACING_PRESETS.keys()),
                            "narration_modes": ["continuous", "per_scene"],
                            "color_grades": COLOR_GRADES,
                            "hook_styles": HOOK_STYLES,
                        }
                    )
                elif path == "/api/render/status":
                    st_file = state.project_dir / "output" / "render_status.json"
                    if st_file.is_file():
                        self._send_json(json.loads(st_file.read_text(encoding="utf-8")))
                    else:
                        self._send_json({"state": "idle", "progress": 0.0, "message": "Idle"})
                elif path.startswith("/files/"):
                    self._serve_file(path[len("/files/") :])
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, code=500)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
                if path == "/api/project":
                    save_project(state.project_dir, body)
                    self._send_json({"ok": True})
                elif path == "/api/keys":
                    allowed = {k: str(v) for k, v in body.items() if k in ("ELEVENLABS_API_KEY", "GEMINI_API_KEY", "QWEN_TTS_URL")}
                    env_path = save_secrets(allowed, state.project_dir)
                    self._send_json({"ok": True, "env_file": env_path.name})
                elif path == "/api/preview-subtitle":
                    png = render_preview_png(
                        body.get("subtitles", {}),
                        sample_text=body.get("sample_text", "Пример субтитров"),
                        width=int(body.get("width", 1080)),
                        height=int(body.get("height", 1920)),
                    )
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(png)))
                    self.end_headers()
                    self.wfile.write(png)
                elif path == "/api/tts/generate":
                    pdir, proj = load_project(state.project_dir)
                    target_scene = body.get("scene")
                    if proj.get("narration_mode") == "continuous" and not target_scene:
                        res = synthesize_continuous_story(pdir, proj)
                        save_project(pdir, proj)
                        self._send_json({"ok": True, **res, "project": proj})
                    else:
                        results = []
                        for sc in proj.get("scenes", []):
                            if target_scene and sc.get("id") != target_scene:
                                continue
                            results.append(synthesize_scene(pdir, proj, sc))
                        save_project(pdir, proj)
                        self._send_json({"ok": True, "results": results, "project": proj})
                elif path == "/api/tts/align":
                    pdir, proj = load_project(state.project_dir)
                    wfile = pdir / (proj.get("words_full_file") or "audio/narration_words.json")
                    if not wfile.is_file():
                        raise FileNotFoundError("Generate full narration voice first before syncing keywords.")
                    words = json.loads(wfile.read_text(encoding="utf-8"))
                    dur = float(proj.get("audio_full_duration") or probe_media_duration(pdir / "audio" / "narration_full.wav") or 8.0)
                    aligned = align_scenes_to_keywords(proj, words, dur, float(proj.get("pad_before", 0.25)), float(proj.get("pad_after", 0.65)))
                    save_project(pdir, proj)
                    self._send_json({"ok": True, "aligned": aligned, "project": proj})
                elif path == "/api/bgm/generate":
                    pdir, proj = load_project(state.project_dir)
                    res = prepare_bgm(pdir, proj)
                    self._send_json(res)
                elif path == "/api/sfx/generate":
                    pdir, proj = load_project(state.project_dir)
                    res = build_sfx_track(pdir, proj)
                    self._send_json(res)
                elif path == "/api/depth/generate":
                    pdir, proj = load_project(state.project_dir)
                    res = generate_project_depth_maps(pdir, proj, scene_id=body.get("scene"), force=bool(body.get("force", False)))
                    self._send_json(res)
                elif path == "/api/render/start":
                    quality = "draft" if body.get("quality") == "draft" else "final"
                    with state.render_lock:
                        if state.render_thread and state.render_thread.is_alive():
                            self._send_json({"ok": True, "already_running": True})
                            return

                        def _worker() -> None:
                            try:
                                render_project(state.project_dir, quality=quality)
                            except Exception as exc:
                                st_path = state.project_dir / "output" / "render_status.json"
                                st_path.parent.mkdir(parents=True, exist_ok=True)
                                st_path.write_text(json.dumps({"state": "failed", "progress": 0.0, "message": str(exc)}), encoding="utf-8")

                        state.render_thread = threading.Thread(target=_worker, daemon=True)
                        state.render_thread.start()
                    self._send_json({"ok": True, "quality": quality})
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, code=500)

    return StudioHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch NanoVideoBanano Studio Web UI.")
    parser.add_argument("--project", default=None, help="Path to project directory (with project.json)")
    parser.add_argument("--base-dir", default="./nvb-projects", help="Fallback directory to pick latest project")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    parser.add_argument("--open-browser", action="store_true", help="Attempt to open browser automatically")
    args = parser.parse_args()

    target = Path(args.project).expanduser() if args.project else resolve_latest_project(Path(args.base_dir).expanduser())
    state = StudioState(target)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    url = f"http://127.0.0.1:{args.port}"
    print(json.dumps({"ok": True, "url": url, "project_dir": str(state.project_dir)}, indent=2), flush=True)
    if args.open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
