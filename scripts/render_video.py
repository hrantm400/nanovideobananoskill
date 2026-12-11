#!/usr/bin/env python3
"""Multi-scene 60fps 2.5D parallax MP4 renderer with subtitles and BGM ducking."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from bgm_engine import SAMPLE_RATE, prepare_bgm
from common import DEPTH_TIERS, compute_scene_timeline, load_project
from subtitle_engine import SubtitleCompositor, build_global_cues, export_ass, export_srt


def rotation_matrix_xy(yaw_rad: float, pitch_rad: float) -> np.ndarray:
    cy, sy = math.cos(yaw_rad), math.sin(yaw_rad)
    cp, sp = math.cos(pitch_rad), math.sin(pitch_rad)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], dtype=np.float64)
    return Rx @ Ry


def compute_plane_homography(
    w: int,
    h: int,
    f: float,
    z_plane: float,
    cam_pos: tuple[float, float, float],
    yaw_rad: float,
    pitch_rad: float,
    base_zoom: float,
    extra_offset: tuple[float, float] = (0.0, 0.0),
    extra_rot_deg: float = 0.0,
    rot_pivot: tuple[float, float] | None = None,
) -> np.ndarray:
    cx, cy = w * 0.5, h * 0.5
    px, py = rot_pivot if rot_pivot is not None else (cx, cy)
    src_pts = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)

    ox, oy = extra_offset
    ang = math.radians(extra_rot_deg)
    ca, sa = math.cos(ang), math.sin(ang)

    s = z_plane / f
    world_pts = []
    for u, v in src_pts:
        du, dv = u - px, v - py
        ru = px + (du * ca - dv * sa) + ox
        rv = py + (du * sa + dv * ca) + oy
        world_pts.append([(ru - cx) * s, (rv - cy) * s, z_plane])
    world_pts = np.array(world_pts, dtype=np.float64)

    R = rotation_matrix_xy(yaw_rad, pitch_rad)
    p_cam = (world_pts - np.array(cam_pos, dtype=np.float64)) @ R

    f_eff = f * base_zoom
    dst_pts = [[cx + f_eff * (Xc / max(Zc, 10.0)), cy + f_eff * (Yc / max(Zc, 10.0))] for Xc, Yc, Zc in p_cam]
    return cv2.getPerspectiveTransform(src_pts, np.array(dst_pts, dtype=np.float32))


def camera_at_preset(preset: str, tier: dict[str, float], t_norm: float) -> tuple[tuple[float, float, float], float, float]:
    theta = 2.0 * math.pi * t_norm
    ax, ay, dz = tier["amp_x"], tier["amp_y"], tier["dolly_z"]
    yaw_d, pitch_d = tier["yaw_deg"], tier["pitch_deg"]

    if preset == "dolly_in":
        ease = 0.5 - 0.5 * math.cos(math.pi * t_norm)
        cx = ax * 0.45 * math.sin(math.pi * t_norm)
        cy = ay * 0.4 * math.sin(theta)
        cz = dz * 1.45 * ease
        yaw = yaw_d * 0.5 * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.4 * math.sin(theta)
    elif preset == "dolly_out":
        ease = 0.5 + 0.5 * math.cos(math.pi * t_norm)
        cx = ax * 0.4 * math.sin(math.pi * t_norm)
        cy = ay * 0.4 * math.sin(theta)
        cz = dz * 1.4 * ease
        yaw = -yaw_d * 0.45 * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.4 * math.sin(theta)
    elif preset == "orbit_left":
        cx = -ax * math.sin(math.pi * t_norm)
        cy = ay * 0.5 * math.sin(theta)
        cz = dz * 0.4 * (1.0 - math.cos(theta))
        yaw = abs(yaw_d) * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "orbit_right":
        cx = ax * math.sin(math.pi * t_norm)
        cy = ay * 0.5 * math.sin(theta)
        cz = dz * 0.4 * (1.0 - math.cos(theta))
        yaw = -abs(yaw_d) * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "gentle_float":
        cx = ax * 0.5 * math.sin(theta)
        cy = ay * 0.65 * math.sin(2.0 * theta)
        cz = dz * 0.35 * (1.0 - math.cos(theta))
        yaw = yaw_d * 0.45 * math.sin(theta)
        pitch = pitch_d * 0.5 * math.sin(2.0 * theta)
    else:  # cinematic_sweep
        cx = ax * math.sin(theta)
        cy = ay * math.sin(2.0 * theta)
        cz = dz * (1.0 - math.cos(theta))
        yaw = yaw_d * math.sin(theta)
        pitch = pitch_d * math.sin(2.0 * theta)

    return (cx, cy, cz), math.radians(yaw), math.radians(pitch)


def create_vignette(w: int, h: int, strength: float) -> np.ndarray:
    if strength <= 0:
        return np.ones((h, w, 1), dtype=np.float32)
    y = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    r2 = x * x * 0.85 + y * y
    return (1.0 - strength * np.clip((r2 - 0.38) / 1.12, 0.0, 1.0) ** 1.5)[..., None]


def init_particles(fx_type: str, w: int, h: int, count: int, seed: int) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    items: list[dict[str, Any]] = []
    if fx_type == "rain":
        for _ in range(count):
            depth = float(rng.uniform(0.45, 1.6))
            items.append(
                {
                    "x0": float(rng.uniform(0.0, 1.0) * w),
                    "y0": float(rng.uniform(0.0, 1.0) * h),
                    "depth": depth,
                    "speed_y": float(rng.choice([3, 4, 5, 6]) * h * 0.45),
                    "len": float(rng.uniform(22.0, 56.0) * depth),
                    "slant": -0.14,
                    "bright": float(rng.uniform(0.22, 0.55) * min(depth, 1.15)),
                    "thick": 1 if depth < 1.15 else 2,
                }
            )
    elif fx_type == "petals":
        for _ in range(count):
            depth = float(rng.uniform(0.55, 1.5))
            items.append(
                {
                    "x0": float(rng.uniform(0.0, 1.0) * w),
                    "y0": float(rng.uniform(0.0, 1.0) * h),
                    "depth": depth,
                    "speed_x": float(rng.uniform(0.05, 0.14) * w),
                    "speed_y": float(rng.uniform(0.08, 0.22) * h),
                    "sway_amp": float(rng.uniform(14.0, 42.0)),
                    "phase": float(rng.uniform(0.0, 2.0 * math.pi)),
                    "rx": int(rng.integers(4, 9)),
                    "ry": int(rng.integers(2, 5)),
                    "rot": float(rng.uniform(0.0, 180.0)),
                    "bright": float(rng.uniform(0.55, 0.92)),
                }
            )
    elif fx_type in ("embers", "fairy_motes", "stars"):
        for _ in range(count):
            items.append(
                {
                    "x0": float(rng.uniform(0.05, 0.95) * w),
                    "y0": float(rng.uniform(0.04, 0.94) * h),
                    "depth": float(rng.uniform(0.45, 1.55)),
                    "speed_y": 0.0 if fx_type == "stars" else float(rng.choice([1, 2]) * h * 0.11),
                    "sway_amp": float(rng.uniform(12.0, 32.0)),
                    "sway_phase": float(rng.uniform(0.0, 2.0 * math.pi)),
                    "radius": float(rng.uniform(1.8, 4.8)),
                    "bright": float(rng.uniform(0.42, 0.95)),
                    "tw_phase": float(rng.uniform(0.0, 2.0 * math.pi)),
                    "tw_freq": int(rng.choice([1, 2, 3])),
                    "alt": bool(rng.random() > 0.5),
                }
            )
    return items


def apply_fx(frame: np.ndarray, fx_type: str, particles: list[dict[str, Any]], t_norm: float, cam_x: float, cam_y: float) -> np.ndarray:
    if fx_type == "none" or not particles:
        return frame
    h, w, _ = frame.shape
    theta = 2.0 * math.pi * t_norm
    layer = np.zeros((h, w, 3), dtype=np.float32)

    if fx_type == "rain":
        for p in particles:
            sy = (p["y0"] + p["speed_y"] * t_norm - cam_y * p["depth"]) % h
            sx = (p["x0"] + sy * p["slant"] - cam_x * p["depth"]) % w
            ex = sx + p["len"] * p["slant"]
            ey = sy + p["len"]
            v = p["bright"]
            cv2.line(layer, (int(sx), int(sy)), (int(ex), int(ey)), (0.72 * v, 0.84 * v, 0.96 * v), p["thick"], cv2.LINE_AA)
        return np.clip(frame + layer, 0.0, 1.0)

    if fx_type == "petals":
        mask = np.zeros((h, w), dtype=np.float32)
        for p in particles:
            sx = (p["x0"] + p["speed_x"] * t_norm + p["sway_amp"] * math.sin(theta + p["phase"]) - cam_x * p["depth"]) % w
            sy = (p["y0"] + p["speed_y"] * t_norm - cam_y * p["depth"]) % h
            ang = p["rot"] + 35.0 * math.sin(theta + p["phase"])
            cv2.ellipse(layer, (int(sx), int(sy)), (p["rx"], p["ry"]), ang, 0, 360, (1.0 * p["bright"], 0.72 * p["bright"], 0.84 * p["bright"]), -1, cv2.LINE_AA)
            cv2.ellipse(mask, (int(sx), int(sy)), (p["rx"], p["ry"]), ang, 0, 360, 0.85, -1, cv2.LINE_AA)
        m3 = mask[..., None]
        return np.clip(frame * (1.0 - m3) + layer, 0.0, 1.0)

    for p in particles:
        sx = (p["x0"] + p["sway_amp"] * math.sin(theta + p["sway_phase"]) - cam_x * p["depth"]) % w
        sy = (p["y0"] - p["speed_y"] * t_norm - cam_y * p["depth"]) % h
        tw = 0.4 + 0.6 * math.sin(p["tw_freq"] * theta + p["tw_phase"])
        ef = 1.0 if p["speed_y"] == 0 else min(sy / 110.0, (h - sy) / 110.0, 1.0)
        v = p["bright"] * tw * max(ef, 0.0) * 0.72
        if fx_type == "embers":
            col = (1.0 * v, 0.74 * v, 0.34 * v)
        elif fx_type == "fairy_motes":
            col = (0.45 * v, 0.85 * v, 1.0 * v) if p["alt"] else (1.0 * v, 0.92 * v, 0.52 * v)
        else:
            col = (1.0 * v, 0.90 * v, 0.48 * v) if p["alt"] else (0.78 * v, 0.94 * v, 1.0 * v)
        cv2.circle(layer, (int(sx), int(sy)), max(2, int(p["radius"])), col, -1, cv2.LINE_AA)

    glow = cv2.GaussianBlur(layer, (0, 0), sigmaX=4.2)
    return np.clip(frame + layer * 0.42 + glow * 0.82, 0.0, 1.0)


class LoadedScene:
    def __init__(self, project_dir: Path, scene: dict[str, Any], tinfo: dict[str, Any], width: int, height: int, focal: float) -> None:
        self.id = scene["id"]
        self.start = float(tinfo["start"])
        self.end = float(tinfo["end"])
        self.duration = float(tinfo["duration"])
        self.transition = tinfo["transition"]
        self.overlap_out = float(tinfo["overlap_out"])
        self.width = width
        self.height = height
        self.focal = focal
        self.camera_preset = scene.get("camera_preset", "cinematic_sweep")
        self.tier = DEPTH_TIERS.get(scene.get("depth_intensity", "medium"), DEPTH_TIERS["medium"])
        self.base_zoom = max(float(scene.get("base_zoom", self.tier["base_zoom"])), self.tier["base_zoom"])

        fx_cfg = scene.get("fx", {})
        self.fx_type = fx_cfg.get("type", "none")
        self.particles = init_particles(self.fx_type, width, height, int(fx_cfg.get("count", 32)), int(fx_cfg.get("seed", 42)))

        layers_dir = project_dir / "scenes" / self.id / "layers"
        self.layers: list[tuple[dict[str, Any], np.ndarray]] = []
        for item in scene.get("layers", []):
            p = Path(item["file"])
            if not p.is_absolute():
                p = layers_dir / p
            im = Image.open(p).convert("RGBA").resize((width, height), Image.LANCZOS)
            arr = np.asarray(im, dtype=np.float32) / 255.0
            blur = float(item.get("blur_sigma", 0.0))
            if blur > 0:
                arr[..., :3] = cv2.GaussianBlur(arr[..., :3], (0, 0), sigmaX=blur)
            self.layers.append((item, arr))
        if not self.layers:
            raise RuntimeError(f"Scene {self.id} has no layers in {layers_dir}")

    def render_at(self, local_t: float, zoom_boost: float = 1.0) -> np.ndarray:
        t_norm = max(0.0, min(1.0, local_t / max(0.01, self.duration)))
        theta = 2.0 * math.pi * t_norm
        cam_pos, yaw, pitch = camera_at_preset(self.camera_preset, self.tier, t_norm)
        frame: np.ndarray | None = None

        for li, (meta, arr) in enumerate(self.layers):
            z = float(meta["z"])
            m = meta.get("motion", {})
            bx = float(m.get("bob_x", 0.0)) * math.cos(float(m.get("bob_x_freq", 1.0)) * theta + float(m.get("phase", 0.0)))
            by = float(m.get("bob_y", 0.0)) * math.sin(float(m.get("bob_y_freq", 2.0)) * theta + float(m.get("phase", 0.0)))
            rdeg = float(m.get("rot_deg", 0.0)) * math.sin(float(m.get("rot_freq", 1.0)) * theta + float(m.get("phase", 0.0)))
            rp = m.get("rot_pivot", None)
            pivot = (self.width * float(rp[0]), self.height * float(rp[1])) if rp else None
            a_pulse = float(m.get("alpha_pulse", 0.0))
            a_mul = (1.0 - a_pulse) + a_pulse * (0.5 + 0.5 * math.sin(float(m.get("pulse_freq", 3.0)) * theta))

            Hmat = compute_plane_homography(
                self.width,
                self.height,
                self.focal,
                z,
                cam_pos,
                yaw,
                pitch,
                self.base_zoom * zoom_boost,
                extra_offset=(bx, by),
                extra_rot_deg=rdeg,
                rot_pivot=pivot,
            )
            if li == 0:
                frame = cv2.warpPerspective(arr[..., :3], Hmat, (self.width, self.height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            else:
                warped = cv2.warpPerspective(arr, Hmat, (self.width, self.height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
                a = np.clip(warped[..., 3:4] * a_mul, 0.0, 1.0)
                frame = warped[..., :3] * a + frame * (1.0 - a)

        assert frame is not None
        return apply_fx(frame, self.fx_type, self.particles, t_norm, cam_pos[0], cam_pos[1])


def build_narration_track(project_dir: Path, project: dict[str, Any], timeline: list[dict[str, Any]], total_dur: float) -> tuple[Path | None, bool]:
    """Assemble all scene WAVs into one time-aligned 48kHz stereo track."""
    total_samples = max(SAMPLE_RATE, int(round(total_dur * SAMPLE_RATE)))
    mix = np.zeros((total_samples, 2), dtype=np.float32)
    has_speech = False
    scenes = project.get("scenes", [])

    for tinfo, sc in zip(timeline, scenes):
        rel = sc.get("audio_file")
        if not rel:
            continue
        wav_path = project_dir / rel
        if not wav_path.is_file():
            continue
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            ch = wf.getnchannels()
            pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32767.0
            if ch == 1:
                stereo = np.stack([pcm, pcm], axis=1)
            else:
                stereo = pcm.reshape(-1, ch)[:, :2]
        start_s = float(tinfo["start"]) + float(sc.get("pad_before", 0.35))
        i0 = max(0, int(round(start_s * SAMPLE_RATE)))
        avail = total_samples - i0
        if avail <= 0:
            continue
        take = min(avail, stereo.shape[0])
        mix[i0 : i0 + take] += stereo[:take]
        has_speech = True

    if not has_speech:
        return None, False

    out_wav = project_dir / "audio" / "narration_track.wav"
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm_out = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_out.tobytes())
    return out_wav, True


def mux_audio_and_video(
    video_only_mp4: Path,
    narration_wav: Path | None,
    bgm_wav: Path | None,
    bgm_cfg: dict[str, Any],
    total_dur: float,
    final_mp4: Path,
) -> None:
    if narration_wav is None and bgm_wav is None:
        video_only_mp4.replace(final_mp4)
        return

    bgm_vol = float(bgm_cfg.get("volume", 0.28))
    duck_db = float(bgm_cfg.get("duck_db", -14.0))
    fade_in = float(bgm_cfg.get("fade_in", 1.2))
    fade_out = float(bgm_cfg.get("fade_out", 1.8))
    fade_out_start = max(0.0, total_dur - fade_out)

    if narration_wav is not None and bgm_wav is not None:
        ratio = max(2.0, min(12.0, abs(duck_db) * 0.5))
        filter_complex = (
            f"[1:a]aresample=48000,asplit=2[vo_main][vo_sc];"
            f"[2:a]aresample=48000,volume={bgm_vol:.3f},"
            f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out:.2f}[bgm_pre];"
            f"[bgm_pre][vo_sc]sidechaincompress=threshold=0.02:ratio={ratio:.1f}:attack=35:release=320[bgm_ducked];"
            f"[vo_main][bgm_ducked]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_only_mp4),
            "-i", str(narration_wav),
            "-i", str(bgm_wav),
            "-filter_complex", filter_complex,
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(final_mp4),
        ]
    elif narration_wav is not None:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_only_mp4),
            "-i", str(narration_wav),
            "-filter_complex", "[1:a]aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(final_mp4),
        ]
    else:
        assert bgm_wav is not None
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_only_mp4),
            "-i", str(bgm_wav),
            "-filter_complex",
            f"[1:a]aresample=48000,volume={bgm_vol:.3f},afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out:.2f},loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(final_mp4),
        ]

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Audio/video muxing failed: {res.stderr[-600:]}")
    video_only_mp4.unlink(missing_ok=True)


def write_status(status_path: Path, state: str, progress: float, message: str, extra: dict[str, Any] | None = None) -> None:
    payload = {"state": state, "progress": round(progress, 3), "message": message}
    if extra:
        payload.update(extra)
    status_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def render_project(project_dir: Path) -> dict[str, Any]:
    pdir, project = load_project(project_dir)
    vid_cfg = project.get("video", {})
    W = int(vid_cfg.get("width", 1080))
    H = int(vid_cfg.get("height", 1920))
    FPS = int(vid_cfg.get("fps", 60))
    FOCAL = float(vid_cfg.get("focal_length", 1400.0))
    VIGNETTE = create_vignette(W, H, float(vid_cfg.get("vignette", 0.15)))
    crf = str(vid_cfg.get("crf", 16))
    preset = str(vid_cfg.get("preset", "medium"))
    out_name = vid_cfg.get("output_name", "final_video_60fps.mp4")

    qa_dir = pdir / "qa"
    out_dir = pdir / "output"
    qa_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    status_path = out_dir / "render_status.json"

    write_status(status_path, "running", 0.02, "Loading scenes and building timeline...")
    timeline, total_dur = compute_scene_timeline(project)
    if total_dur <= 0:
        raise RuntimeError("Project contains no scenes.")

    loaded = [LoadedScene(pdir, sc, ti, W, H, FOCAL) for sc, ti in zip(project["scenes"], timeline)]

    # Export subtitles & build compositor
    sub_cfg = project.get("subtitles", {})
    cues = build_global_cues(pdir, project)
    if sub_cfg.get("export_srt", True):
        export_srt(cues, out_dir / "subtitles.srt")
    if sub_cfg.get("export_ass", True):
        export_ass(cues, W, H, sub_cfg, out_dir / "subtitles.ass")
    sub_comp = SubtitleCompositor(cues, W, H, sub_cfg)

    # Prepare BGM if enabled and missing
    bgm_cfg = project.get("bgm", {})
    bgm_wav: Path | None = None
    if bgm_cfg.get("enabled", True):
        bgm_candidate = pdir / "audio" / "bgm.wav"
        if not bgm_candidate.is_file():
            prepare_bgm(pdir, project, duration_override=total_dur)
        if bgm_candidate.is_file():
            bgm_wav = bgm_candidate

    video_tmp = out_dir / "_video_only.mp4"
    final_mp4 = out_dir / out_name
    n_frames = max(1, int(round(total_dur * FPS)))

    cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", preset, "-crf", crf,
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video_tmp),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    # Sample up to 4 keyframes evenly across total duration
    qa_indices = {int(n_frames * f): f"{total_dur * f:.1f}s" for f in (0.05, 0.35, 0.65, 0.90)}
    qa_frames: dict[str, np.ndarray] = {}

    for idx in range(n_frames):
        t_sec = idx / FPS
        active = [(i, sc) for i, sc in enumerate(loaded) if sc.start <= t_sec <= sc.end + 1e-6]
        if not active:
            active = [(len(loaded) - 1, loaded[-1])]

        if len(active) == 1:
            _, sc = active[0]
            frame = sc.render_at(t_sec - sc.start)
        else:
            _, sc_a = active[0]
            _, sc_b = active[1]
            alpha = max(0.0, min(1.0, (t_sec - sc_b.start) / max(0.05, sc_a.overlap_out)))
            trans = sc_a.transition
            if trans == "dip_black":
                if alpha < 0.5:
                    frame = sc_a.render_at(t_sec - sc_a.start) * (1.0 - alpha * 2.0)
                else:
                    frame = sc_b.render_at(t_sec - sc_b.start) * ((alpha - 0.5) * 2.0)
            elif trans == "zoom_fade":
                fa = sc_a.render_at(t_sec - sc_a.start, zoom_boost=1.0 + 0.08 * alpha)
                fb = sc_b.render_at(t_sec - sc_b.start, zoom_boost=1.06 - 0.06 * alpha)
                frame = fa * (1.0 - alpha) + fb * alpha
            else:  # crossfade
                fa = sc_a.render_at(t_sec - sc_a.start)
                fb = sc_b.render_at(t_sec - sc_b.start)
                frame = fa * (1.0 - alpha) + fb * alpha

        frame = np.clip(frame * VIGNETTE, 0.0, 1.0)
        frame = sub_comp.overlay_at(frame, t_sec)
        u8 = (np.clip(frame, 0.0, 1.0) * 255.0).astype(np.uint8)
        proc.stdin.write(u8.tobytes())

        if idx in qa_indices:
            qa_frames[qa_indices[idx]] = u8.copy()
        if idx % max(1, FPS) == 0:
            write_status(status_path, "running", 0.05 + 0.80 * (idx / n_frames), f"Rendering frame {idx}/{n_frames} ({t_sec:.1f}s / {total_dur:.1f}s)")

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    if proc.wait() != 0:
        write_status(status_path, "failed", 0.0, f"ffmpeg failed: {err[-400:]}")
        raise RuntimeError(f"ffmpeg failed: {err[-600:]}")

    write_status(status_path, "running", 0.88, "Mixing narration & BGM with sidechain ducking...")
    narration_wav, _ = build_narration_track(pdir, project, timeline, total_dur)
    mux_audio_and_video(video_tmp, narration_wav, bgm_wav, bgm_cfg, total_dur, final_mp4)

    # Save 4-frame QA keyframe contact sheet
    aspect = W / H
    ch = 640
    cw = max(240, int(round(ch * aspect)))
    pad, hdr = 18, 44
    sheet = Image.new("RGB", (pad + max(1, len(qa_frames)) * (cw + pad), pad + hdr + ch + pad), (12, 15, 24))
    draw = ImageDraw.Draw(sheet)
    for i, (lbl, arr_u8) in enumerate(qa_frames.items()):
        im = Image.fromarray(arr_u8, "RGB").resize((cw, ch), Image.LANCZOS)
        x, y = pad + i * (cw + pad), pad + hdr
        sheet.paste(im, (x, y))
        draw.rectangle([x - 2, y - 2, x + cw + 1, y + ch + 1], outline=(76, 94, 130), width=2)
        draw.text((x + 4, pad + 14), f"Frame @ {lbl}", fill=(235, 242, 255))
    qa_sheet = qa_dir / "qa_video_keyframes.png"
    sheet.save(qa_sheet)

    result = {
        "ok": True,
        "output_mp4": str(final_mp4),
        "duration": total_dur,
        "fps": FPS,
        "size_mb": round(final_mp4.stat().st_size / 1024 / 1024, 2),
        "subtitles_srt": str(out_dir / "subtitles.srt"),
        "subtitles_ass": str(out_dir / "subtitles.ass"),
        "qa_keyframes": str(qa_sheet),
    }
    write_status(status_path, "done", 1.0, "Render complete.", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Render multi-scene 60fps 2.5D parallax video.")
    parser.add_argument("--project", required=True, help="Path to NanoVideoBanano project directory")
    args = parser.parse_args()
    res = render_project(Path(args.project))
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
