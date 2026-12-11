#!/usr/bin/env python3
"""Multi-scene 60fps kinetic 2.5D parallax renderer (Depth-Map 2.5D, multi-core, Draft 540p, Color Grade, SFX, Hook)."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from bgm_engine import SAMPLE_RATE, prepare_bgm
from color_grade import apply_color_grade
from common import DEPTH_TIERS, PACING_PRESETS, compute_scene_timeline, load_project
from sfx_engine import build_sfx_track
from subtitle_engine import HookTitleCompositor, SubtitleCompositor, build_global_cues, export_ass, export_srt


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
    extra_scale: float = 1.0,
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
        du, dv = (u - px) * extra_scale, (v - py) * extra_scale
        ru = px + (du * ca - dv * sa) + ox
        rv = py + (du * sa + dv * ca) + oy
        world_pts.append([(ru - cx) * s, (rv - cy) * s, z_plane])
    world_pts = np.array(world_pts, dtype=np.float64)

    R = rotation_matrix_xy(yaw_rad, pitch_rad)
    p_cam = (world_pts - np.array(cam_pos, dtype=np.float64)) @ R

    f_eff = f * base_zoom
    dst_pts = [[cx + f_eff * (Xc / max(Zc, 10.0)), cy + f_eff * (Yc / max(Zc, 10.0))] for Xc, Yc, Zc in p_cam]
    return cv2.getPerspectiveTransform(src_pts, np.array(dst_pts, dtype=np.float32))


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _ease_in_out_sine(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 0.5 - 0.5 * math.cos(math.pi * x)


def camera_at_preset(
    preset: str,
    tier: dict[str, float],
    t_norm: float,
    motion_mult: float = 1.0,
) -> tuple[tuple[float, float, float], float, float]:
    theta = 2.0 * math.pi * t_norm
    ax = tier["amp_x"] * motion_mult
    ay = tier["amp_y"] * motion_mult
    dz = tier["dolly_z"] * motion_mult
    yaw_d = tier["yaw_deg"] * motion_mult
    pitch_d = tier["pitch_deg"] * motion_mult

    if preset in ("punch_dolly_in", "dolly_in"):
        ramp = _ease_out_cubic(t_norm)
        cx = ax * 0.45 * math.sin(math.pi * t_norm)
        cy = ay * 0.35 * math.sin(theta)
        cz = dz * 1.65 * ramp
        yaw = yaw_d * 0.55 * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.45 * math.sin(theta)
    elif preset in ("punch_dolly_out", "dolly_out"):
        ramp = 1.0 - _ease_out_cubic(t_norm)
        cx = -ax * 0.4 * math.sin(math.pi * t_norm)
        cy = ay * 0.35 * math.sin(theta)
        cz = dz * 1.60 * ramp
        yaw = -yaw_d * 0.5 * math.sin(math.pi * t_norm)
        pitch = -pitch_d * 0.4 * math.sin(theta)
    elif preset == "whip_pan_left":
        ramp = _ease_in_out_sine(t_norm)
        cx = ax * (0.85 - 1.7 * ramp)
        cy = ay * 0.45 * math.sin(theta)
        cz = dz * 0.65 * math.sin(math.pi * t_norm)
        yaw = abs(yaw_d) * (ramp - 0.5) * 1.8
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "whip_pan_right":
        ramp = _ease_in_out_sine(t_norm)
        cx = ax * (-0.85 + 1.7 * ramp)
        cy = ay * 0.45 * math.sin(theta)
        cz = dz * 0.65 * math.sin(math.pi * t_norm)
        yaw = -abs(yaw_d) * (ramp - 0.5) * 1.8
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "crane_up":
        ramp = _ease_in_out_sine(t_norm)
        cx = ax * 0.35 * math.sin(theta)
        cy = ay * (0.9 - 1.8 * ramp)
        cz = dz * 0.8 * ramp
        yaw = yaw_d * 0.4 * math.sin(theta)
        pitch = abs(pitch_d) * (ramp - 0.3) * 1.6
    elif preset == "crane_down":
        ramp = _ease_in_out_sine(t_norm)
        cx = ax * 0.35 * math.sin(theta)
        cy = ay * (-0.9 + 1.8 * ramp)
        cz = dz * 0.8 * (1.0 - ramp * 0.4)
        yaw = yaw_d * 0.4 * math.sin(theta)
        pitch = -abs(pitch_d) * (ramp - 0.3) * 1.6
    elif preset == "orbit_left":
        cx = -ax * 1.05 * math.sin(math.pi * t_norm)
        cy = ay * 0.5 * math.sin(theta)
        cz = dz * 0.55 * (1.0 - math.cos(theta))
        yaw = abs(yaw_d) * 1.2 * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "orbit_right":
        cx = ax * 1.05 * math.sin(math.pi * t_norm)
        cy = ay * 0.5 * math.sin(theta)
        cz = dz * 0.55 * (1.0 - math.cos(theta))
        yaw = -abs(yaw_d) * 1.2 * math.sin(math.pi * t_norm)
        pitch = pitch_d * 0.5 * math.sin(theta)
    elif preset == "handheld_alive":
        cx = ax * (0.55 * math.sin(theta) + 0.25 * math.sin(3.0 * theta + 0.7))
        cy = ay * (0.65 * math.sin(2.0 * theta + 0.4) + 0.25 * math.cos(3.0 * theta))
        cz = dz * (0.75 * _ease_out_cubic(t_norm) + 0.2 * math.sin(2.0 * theta))
        yaw = yaw_d * (0.6 * math.sin(theta) + 0.25 * math.cos(2.0 * theta))
        pitch = pitch_d * (0.6 * math.cos(theta) + 0.25 * math.sin(3.0 * theta))
    else:
        cx = ax * math.sin(theta)
        cy = ay * math.sin(2.0 * theta)
        cz = dz * (1.0 - math.cos(theta))
        yaw = yaw_d * math.sin(theta)
        pitch = pitch_d * math.sin(2.0 * theta)

    return (cx, cy, cz), math.radians(yaw), math.radians(pitch)


def _directional_blur(frame: np.ndarray, ksize: int, vertical: bool = False) -> np.ndarray:
    k = max(3, int(ksize) | 1)
    kernel = np.zeros((k, k), dtype=np.float32)
    if vertical:
        kernel[:, k // 2] = 1.0 / k
    else:
        kernel[k // 2, :] = 1.0 / k
    return cv2.filter2D(frame, -1, kernel, borderType=cv2.BORDER_REPLICATE)


def _slide_frame(frame: np.ndarray, dx: int, dy: int) -> np.ndarray:
    h, w, _ = frame.shape
    M = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, float(dy)]], dtype=np.float32)
    return cv2.warpAffine(frame, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def blend_transition(
    sc_a: "LoadedScene",
    sc_b: "LoadedScene",
    ta: float,
    tb: float,
    alpha: float,
    trans: str,
) -> np.ndarray:
    w, h = sc_a.width, sc_a.height
    if trans == "dip_black":
        if alpha < 0.5:
            return sc_a.render_at(ta) * (1.0 - alpha * 2.0)
        return sc_b.render_at(tb) * ((alpha - 0.5) * 2.0)

    if trans == "zoom_punch":
        ea = alpha ** 2
        eb = _ease_out_cubic(alpha)
        fa = sc_a.render_at(ta, zoom_boost=1.0 + 0.14 * ea)
        fb = sc_b.render_at(tb, zoom_boost=1.16 - 0.16 * eb)
        return fa * (1.0 - eb) + fb * eb

    if trans in ("whip_left", "whip_right", "whip_up"):
        e = _ease_in_out_sine(alpha)
        blur_k = int(3 + 22 * math.sin(math.pi * alpha))
        fa = sc_a.render_at(ta)
        fb = sc_b.render_at(tb)
        if trans == "whip_left":
            sa = _slide_frame(_directional_blur(fa, blur_k, False), int(-w * e), 0)
            sb = _slide_frame(_directional_blur(fb, blur_k, False), int(w * (1.0 - e)), 0)
        elif trans == "whip_right":
            sa = _slide_frame(_directional_blur(fa, blur_k, False), int(w * e), 0)
            sb = _slide_frame(_directional_blur(fb, blur_k, False), int(-w * (1.0 - e)), 0)
        else:
            sa = _slide_frame(_directional_blur(fa, blur_k, True), 0, int(-h * e))
            sb = _slide_frame(_directional_blur(fb, blur_k, True), 0, int(h * (1.0 - e)))
        return sa * (1.0 - e) + sb * e

    if trans == "light_leak":
        e = _ease_in_out_sine(alpha)
        fa = sc_a.render_at(ta, zoom_boost=1.0 + 0.04 * e)
        fb = sc_b.render_at(tb, zoom_boost=1.05 - 0.05 * e)
        base = fa * (1.0 - e) + fb * e
        flash = (math.sin(math.pi * alpha) ** 1.4) * 0.42
        y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        grad = np.clip(1.0 - ((x - 0.78) ** 2 + (y - 0.25) ** 2) * 1.4, 0.15, 1.0)[..., None]
        leak_col = np.array([1.0, 0.76, 0.44], dtype=np.float32)[None, None, :]
        return np.clip(base + leak_col * grad * flash, 0.0, 1.0)

    if trans == "zoom_fade":
        fa = sc_a.render_at(ta, zoom_boost=1.0 + 0.08 * alpha)
        fb = sc_b.render_at(tb, zoom_boost=1.06 - 0.06 * alpha)
        return fa * (1.0 - alpha) + fb * alpha

    fa = sc_a.render_at(ta)
    fb = sc_b.render_at(tb)
    return fa * (1.0 - alpha) + fb * alpha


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
                    "rx": max(2, int(round(rng.integers(4, 9) * (w / 1080.0)))),
                    "ry": max(1, int(round(rng.integers(2, 5) * (w / 1080.0)))),
                    "rot": float(rng.uniform(0.0, 180.0)),
                    "bright": float(rng.uniform(0.55, 0.92)),
                }
            )
    elif fx_type == "snow":
        for _ in range(count):
            depth = float(rng.uniform(0.45, 1.65))
            items.append(
                {
                    "x0": float(rng.uniform(0.0, 1.0) * w),
                    "y0": float(rng.uniform(0.0, 1.0) * h),
                    "depth": depth,
                    "speed_x": float(rng.uniform(-0.08, -0.02) * w),
                    "speed_y": float(rng.uniform(0.14, 0.34) * h * (0.6 + 0.4 * depth)),
                    "sway_amp": float(rng.uniform(10.0, 28.0)),
                    "phase": float(rng.uniform(0.0, 2.0 * math.pi)),
                    "radius": float(rng.uniform(2.0, 6.0) * (w / 1080.0) * (0.6 + 0.5 * depth)),
                    "bright": float(rng.uniform(0.55, 0.92) * min(1.0, 0.55 + 0.35 * depth)),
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
                    "radius": float(rng.uniform(1.8, 4.8) * (w / 1080.0)),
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

    if fx_type == "snow":
        near_layer = np.zeros((h, w), dtype=np.float32)
        far_layer = np.zeros((h, w), dtype=np.float32)
        for p in particles:
            sx = (p["x0"] + p["speed_x"] * t_norm + p["sway_amp"] * math.sin(theta + p["phase"]) - cam_x * p["depth"]) % w
            sy = (p["y0"] + p["speed_y"] * t_norm - cam_y * p["depth"]) % h
            r = max(1, int(round(p["radius"])))
            target = near_layer if p["depth"] > 1.1 else far_layer
            cv2.circle(target, (int(sx), int(sy)), r, p["bright"], -1, cv2.LINE_AA)
        near_blur = cv2.GaussianBlur(near_layer, (0, 0), sigmaX=max(1.4, 2.6 * (w / 1080.0)))
        far_blur = cv2.GaussianBlur(far_layer, (0, 0), sigmaX=max(0.6, 1.0 * (w / 1080.0)))
        snow_alpha = np.clip(near_blur * 0.72 + far_blur * 0.65, 0.0, 0.92)[..., None]
        snow_col = np.array([0.94, 0.96, 1.0], dtype=np.float32)[None, None, :]
        return np.clip(frame * (1.0 - snow_alpha) + snow_col * snow_alpha, 0.0, 1.0)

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
        cv2.circle(layer, (int(sx), int(sy)), max(2, int(round(p["radius"]))), col, -1, cv2.LINE_AA)

    # Half-resolution glow blur (4x faster, identical soft bokeh)
    half = cv2.resize(layer, (max(2, w // 2), max(2, h // 2)), interpolation=cv2.INTER_AREA)
    glow_half = cv2.GaussianBlur(half, (0, 0), sigmaX=2.2)
    glow = cv2.resize(glow_half, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(frame + layer * 0.42 + glow * 0.82, 0.0, 1.0)


class LoadedScene:
    def __init__(self, project_dir: Path, scene: dict[str, Any], tinfo: dict[str, Any], width: int, height: int, focal: float, motion_mult: float) -> None:
        self.id = scene["id"]
        self.start = float(tinfo["start"])
        self.end = float(tinfo["end"])
        self.duration = float(tinfo["duration"])
        self.transition = tinfo["transition"]
        self.overlap_out = float(tinfo["overlap_out"])
        self.width = width
        self.height = height
        self.focal = focal
        self.motion_mult = motion_mult
        self.camera_preset = scene.get("camera_preset", "punch_dolly_in")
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
            if not p.is_file():
                continue
            im = Image.open(p).convert("RGBA").resize((width, height), Image.LANCZOS)
            arr = np.asarray(im, dtype=np.float32) / 255.0
            blur = float(item.get("blur_sigma", 0.0))
            if blur > 0 and len(scene.get("layers", [])) > 1:
                arr[..., :3] = cv2.GaussianBlur(arr[..., :3], (0, 0), sigmaX=blur)
            self.layers.append((item, arr))
        if not self.layers:
            raise RuntimeError(f"Scene {self.id} has no layers in {layers_dir}")

        # Optional local 2.5D Depth-Map for single-layer shots
        self.depth_map: np.ndarray | None = None
        self.depth_strength = float(scene.get("depth_strength", 0.45))
        depth_path = project_dir / "scenes" / self.id / "depth_map.png"
        if len(self.layers) == 1 and scene.get("depth_25d", True) and depth_path.is_file():
            dm = Image.open(depth_path).convert("L").resize((width, height), Image.Resampling.BILINEAR)
            self.depth_map = (np.asarray(dm, dtype=np.float32) / 255.0) - 0.35
            yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
            self._grid_x = xx
            self._grid_y = yy

    def render_at(self, local_t: float, zoom_boost: float = 1.0) -> np.ndarray:
        t_norm = max(0.0, min(1.0, local_t / max(0.01, self.duration)))
        theta = 2.0 * math.pi * t_norm
        cam_pos, yaw, pitch = camera_at_preset(self.camera_preset, self.tier, t_norm, motion_mult=self.motion_mult)
        frame: np.ndarray | None = None

        if self.depth_map is not None and len(self.layers) == 1:
            meta, arr = self.layers[0]
            m = meta.get("motion", {})
            sc_breathe = 1.0 + float(m.get("scale_breathe", 0.0)) * math.sin(math.pi * t_norm)
            zoom = max(1.08, (self.base_zoom + 0.04) * zoom_boost * sc_breathe)
            cx, cy = self.width * 0.5, self.height * 0.5
            # Depth-coupled perspective displacement: near objects (depth > 0) shift stronger than background
            k_xy = self.depth_strength * (self.width / 1080.0) * 0.72
            k_z = self.depth_strength * 0.0011
            shift_x = cam_pos[0] * k_xy
            shift_y = cam_pos[1] * k_xy
            dolly_scale = 1.0 + cam_pos[2] * k_z * (self.depth_map + 0.4)

            map_x = cx + (self._grid_x - cx) / (zoom * dolly_scale) + shift_x * (self.depth_map + 0.15)
            map_y = cy + (self._grid_y - cy) / (zoom * dolly_scale) + shift_y * (self.depth_map + 0.15)
            frame = cv2.remap(arr[..., :3], map_x.astype(np.float32), map_y.astype(np.float32), interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            return apply_fx(frame, self.fx_type, self.particles, t_norm, cam_pos[0], cam_pos[1])

        for li, (meta, arr) in enumerate(self.layers):
            z = float(meta["z"])
            m = meta.get("motion", {})
            bx = float(m.get("bob_x", 0.0)) * math.cos(float(m.get("bob_x_freq", 1.0)) * theta + float(m.get("phase", 0.0)))
            by = float(m.get("bob_y", 0.0)) * math.sin(float(m.get("bob_y_freq", 2.0)) * theta + float(m.get("phase", 0.0)))
            bx += float(m.get("drift_x", 0.0)) * (t_norm - 0.5)
            by += float(m.get("drift_y", 0.0)) * (t_norm - 0.5)
            rdeg = float(m.get("rot_deg", 0.0)) * math.sin(float(m.get("rot_freq", 1.0)) * theta + float(m.get("phase", 0.0)))
            rp = m.get("rot_pivot", None)
            pivot = (self.width * float(rp[0]), self.height * float(rp[1])) if rp else None
            sc_breathe = 1.0 + float(m.get("scale_breathe", 0.0)) * math.sin(math.pi * t_norm)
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
                extra_scale=sc_breathe,
            )
            if li == 0:
                frame = cv2.warpPerspective(arr[..., :3], Hmat, (self.width, self.height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            else:
                warped = cv2.warpPerspective(arr, Hmat, (self.width, self.height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
                a = np.clip(warped[..., 3:4] * a_mul, 0.0, 1.0)
                frame = warped[..., :3] * a + frame * (1.0 - a)

        assert frame is not None
        return apply_fx(frame, self.fx_type, self.particles, t_norm, cam_pos[0], cam_pos[1])


def build_narration_track(project_dir: Path, project: dict[str, Any], timeline: list[dict[str, Any]], total_dur: float) -> tuple[Path | None, bool]:
    total_samples = max(SAMPLE_RATE, int(round(total_dur * SAMPLE_RATE)))
    mix = np.zeros((total_samples, 2), dtype=np.float32)
    has_speech = False

    def _read_wav_stereo(path: Path) -> np.ndarray:
        with wave.open(str(path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            ch = wf.getnchannels()
            pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32767.0
            return np.stack([pcm, pcm], axis=1) if ch == 1 else pcm.reshape(-1, ch)[:, :2]

    full_rel = project.get("audio_full_file")
    if project.get("narration_mode") == "continuous" and full_rel and (project_dir / full_rel).is_file():
        stereo = _read_wav_stereo(project_dir / full_rel)
        i0 = max(0, int(round(float(project.get("pad_before", 0.25)) * SAMPLE_RATE)))
        take = min(total_samples - i0, stereo.shape[0])
        if take > 0:
            mix[i0 : i0 + take] += stereo[:take]
            has_speech = True
    else:
        for tinfo, sc in zip(timeline, project.get("scenes", [])):
            rel = sc.get("audio_file")
            if not rel:
                continue
            wav_path = project_dir / rel
            if not wav_path.is_file():
                continue
            stereo = _read_wav_stereo(wav_path)
            start_s = float(tinfo["start"]) + float(sc.get("pad_before", 0.25))
            i0 = max(0, int(round(start_s * SAMPLE_RATE)))
            take = min(total_samples - i0, stereo.shape[0])
            if take > 0:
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
    sfx_wav: Path | None,
    bgm_cfg: dict[str, Any],
    sfx_cfg: dict[str, Any],
    total_dur: float,
    final_mp4: Path,
) -> None:
    if narration_wav is None and bgm_wav is None and sfx_wav is None:
        video_only_mp4.replace(final_mp4)
        return

    bgm_vol = float(bgm_cfg.get("volume", 0.28))
    duck_db = float(bgm_cfg.get("duck_db", -14.0))
    fade_in = float(bgm_cfg.get("fade_in", 1.0))
    fade_out = float(bgm_cfg.get("fade_out", 1.6))
    fade_out_start = max(0.0, total_dur - fade_out)
    sfx_vol = float(sfx_cfg.get("volume", 0.42))

    inputs = ["-i", str(video_only_mp4)]
    idx_vo = idx_bgm = idx_sfx = None
    next_i = 1
    if narration_wav is not None:
        inputs.extend(["-i", str(narration_wav)])
        idx_vo = next_i
        next_i += 1
    if bgm_wav is not None:
        inputs.extend(["-i", str(bgm_wav)])
        idx_bgm = next_i
        next_i += 1
    if sfx_wav is not None:
        inputs.extend(["-i", str(sfx_wav)])
        idx_sfx = next_i
        next_i += 1

    fc_parts: list[str] = []
    mix_labels: list[str] = []

    if idx_vo is not None:
        if idx_bgm is not None:
            fc_parts.append(f"[{idx_vo}:a]aresample=48000,asplit=2[vo_main][vo_sc]")
        else:
            fc_parts.append(f"[{idx_vo}:a]aresample=48000[vo_main]")
        mix_labels.append("[vo_main]")

    if idx_bgm is not None:
        fc_parts.append(
            f"[{idx_bgm}:a]aresample=48000,volume={bgm_vol:.3f},"
            f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out:.2f}[bgm_pre]"
        )
        if idx_vo is not None:
            ratio = max(2.0, min(12.0, abs(duck_db) * 0.5))
            fc_parts.append(f"[bgm_pre][vo_sc]sidechaincompress=threshold=0.02:ratio={ratio:.1f}:attack=35:release=320[bgm_ducked]")
            mix_labels.append("[bgm_ducked]")
        else:
            mix_labels.append("[bgm_pre]")

    if idx_sfx is not None:
        fc_parts.append(f"[{idx_sfx}:a]aresample=48000,volume={sfx_vol:.3f}[sfx_pre]")
        mix_labels.append("[sfx_pre]")

    if len(mix_labels) == 1:
        fc_parts.append(f"{mix_labels[0]}loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]")
    else:
        fc_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]")

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(fc_parts),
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


def render_project(project_dir: Path, quality: str = "final") -> dict[str, Any]:
    pdir, project = load_project(project_dir)
    vid_cfg = project.get("video", {})
    base_W = int(vid_cfg.get("width", 1080))
    base_H = int(vid_cfg.get("height", 1920))
    base_FPS = int(vid_cfg.get("fps", 60))

    is_draft = quality == "draft"
    W = max(360, (base_W // 2) & ~1) if is_draft else base_W
    H = max(360, (base_H // 2) & ~1) if is_draft else base_H
    FPS = min(30, base_FPS) if is_draft else base_FPS
    FOCAL = float(vid_cfg.get("focal_length", 1400.0)) * (W / max(1, base_W))
    VIGNETTE = create_vignette(W, H, float(vid_cfg.get("vignette", 0.15)))
    crf = "23" if is_draft else str(vid_cfg.get("crf", 16))
    preset = "ultrafast" if is_draft else str(vid_cfg.get("preset", "medium"))
    out_name = "draft_preview_30fps.mp4" if is_draft else vid_cfg.get("output_name", "final_video_60fps.mp4")

    grade_preset = vid_cfg.get("color_grade", "none")
    grade_strength = float(vid_cfg.get("grade_strength", 0.72))
    film_grain = 0.0 if is_draft else float(vid_cfg.get("film_grain", 0.0))

    pacing_cfg = PACING_PRESETS.get(project.get("pacing", "dynamic"), PACING_PRESETS["dynamic"])
    motion_mult = float(pacing_cfg["motion_mult"])

    qa_dir = pdir / "qa"
    out_dir = pdir / "output"
    qa_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    status_path = out_dir / "render_status.json"

    write_status(status_path, "running", 0.02, f"Loading scenes ({quality}: {W}x{H} @ {FPS}fps)...")
    timeline, total_dur = compute_scene_timeline(project)
    if total_dur <= 0:
        raise RuntimeError("Project contains no scenes.")

    loaded = [LoadedScene(pdir, sc, ti, W, H, FOCAL, motion_mult) for sc, ti in zip(project["scenes"], timeline)]

    sub_cfg = project.get("subtitles", {})
    cues = build_global_cues(pdir, project)
    if sub_cfg.get("export_srt", True):
        export_srt(cues, out_dir / "subtitles.srt")
    if sub_cfg.get("export_ass", True):
        export_ass(cues, W, H, sub_cfg, out_dir / "subtitles.ass")
    sub_comp = SubtitleCompositor(cues, W, H, sub_cfg)
    hook_comp = HookTitleCompositor(project.get("hook", {}), W, H)

    bgm_cfg = project.get("bgm", {})
    bgm_wav: Path | None = None
    if bgm_cfg.get("enabled", True):
        bgm_candidate = pdir / "audio" / "bgm.wav"
        if not bgm_candidate.is_file():
            prepare_bgm(pdir, project, duration_override=total_dur)
        if bgm_candidate.is_file():
            bgm_wav = bgm_candidate

    sfx_cfg = project.get("sfx", {})
    sfx_wav: Path | None = None
    if sfx_cfg.get("enabled", True):
        sfx_candidate = pdir / "audio" / "sfx_track.wav"
        if not sfx_candidate.is_file():
            build_sfx_track(pdir, project)
        if sfx_candidate.is_file():
            sfx_wav = sfx_candidate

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

    qa_indices: dict[int, str] = {}
    for ti in timeline[:6]:
        mid_t = 0.5 * (float(ti["cut_start"]) + float(ti["cut_end"]))
        idx_k = max(0, min(n_frames - 1, int(round(mid_t * FPS))))
        qa_indices[idx_k] = f"{ti['id']} @ {mid_t:.1f}s"
    qa_frames: dict[str, np.ndarray] = {}

    def _render_frame(idx: int) -> tuple[int, np.ndarray]:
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
            frame = blend_transition(sc_a, sc_b, t_sec - sc_a.start, t_sec - sc_b.start, alpha, sc_a.transition)

        frame = np.clip(frame * VIGNETTE, 0.0, 1.0)
        if grade_preset != "none" or film_grain > 0.0:
            frame = apply_color_grade(frame, preset=grade_preset, strength=grade_strength, grain_amount=film_grain, seed=idx)
        frame = hook_comp.overlay_at(frame, t_sec)
        frame = sub_comp.overlay_at(frame, t_sec)
        u8 = (np.clip(frame, 0.0, 1.0) * 255.0).astype(np.uint8)
        return idx, u8

    workers = min(8, max(2, os.cpu_count() or 4))
    batch_size = workers * 2
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for b0 in range(0, n_frames, batch_size):
            b1 = min(n_frames, b0 + batch_size)
            rendered = list(pool.map(_render_frame, range(b0, b1)))
            for idx, u8 in rendered:
                proc.stdin.write(u8.tobytes())
                if idx in qa_indices:
                    qa_frames[qa_indices[idx]] = u8.copy()
            write_status(status_path, "running", 0.05 + 0.80 * (b1 / n_frames), f"[{quality.upper()}] Rendered {b1}/{n_frames} frames...")

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    if proc.wait() != 0:
        write_status(status_path, "failed", 0.0, f"ffmpeg failed: {err[-400:]}")
        raise RuntimeError(f"ffmpeg failed: {err[-600:]}")

    write_status(status_path, "running", 0.88, "Mixing voice + ducked BGM + transition SFX...")
    narration_wav, _ = build_narration_track(pdir, project, timeline, total_dur)
    mux_audio_and_video(video_tmp, narration_wav, bgm_wav, sfx_wav, bgm_cfg, sfx_cfg, total_dur, final_mp4)

    qa_sheet = qa_dir / ("qa_draft_keyframes.png" if is_draft else "qa_video_keyframes.png")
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
        draw.text((x + 4, pad + 14), lbl, fill=(235, 242, 255))
    sheet.save(qa_sheet)

    result = {
        "ok": True,
        "quality": quality,
        "output_mp4": str(final_mp4),
        "width": W,
        "height": H,
        "fps": FPS,
        "duration": total_dur,
        "size_mb": round(final_mp4.stat().st_size / 1024 / 1024, 2),
        "subtitles_srt": str(out_dir / "subtitles.srt"),
        "subtitles_ass": str(out_dir / "subtitles.ass"),
        "qa_keyframes": str(qa_sheet),
    }
    write_status(status_path, "done", 1.0, f"{quality.upper()} render complete.", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Render multi-scene 60fps 2.5D parallax video.")
    parser.add_argument("--project", required=True, help="Path to NanoVideoBanano project directory")
    parser.add_argument("--quality", default="final", choices=["final", "draft"], help="final (full res 60fps) or draft (half res 30fps)")
    args = parser.parse_args()
    res = render_project(Path(args.project), quality=args.quality)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
