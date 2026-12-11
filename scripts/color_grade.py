#!/usr/bin/env python3
"""Vectorized cinema color grading presets and subtle organic film grain."""

from __future__ import annotations

import numpy as np


def apply_color_grade(
    frame_rgb: np.ndarray,
    preset: str = "none",
    strength: float = 0.75,
    grain_amount: float = 0.0,
    seed: int = 0,
) -> np.ndarray:
    """Apply fast split-tone color grade and optional deterministic grain to float32 [0,1] RGB."""
    out = frame_rgb
    s = max(0.0, min(1.0, float(strength)))

    if preset != "none" and s > 0.0:
        r, g, b = out[..., 0], out[..., 1], out[..., 2]
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b

        if preset == "bw_noir":
            c = np.clip((lum - 0.5) * 1.24 + 0.5, 0.0, 1.0)
            graded = np.stack([c * 0.99, c * 0.98, c * 1.02], axis=-1)
        else:
            # Soft filmic S-curve contrast
            curved = np.clip(out * out * (3.0 - 2.0 * out), 0.0, 1.0)
            base = 0.72 * out + 0.28 * curved

            if preset == "anime_twilight":
                sh = np.array([0.03, 0.02, 0.09], dtype=np.float32)
                hi = np.array([0.07, 0.02, -0.02], dtype=np.float32)
                sat = 1.08
            elif preset == "teal_orange":
                sh = np.array([-0.03, 0.03, 0.07], dtype=np.float32)
                hi = np.array([0.08, 0.02, -0.05], dtype=np.float32)
                sat = 1.06
            elif preset == "warm_cinema":
                sh = np.array([0.04, 0.01, -0.02], dtype=np.float32)
                hi = np.array([0.07, 0.04, -0.03], dtype=np.float32)
                sat = 1.04
            elif preset == "cyber_neon":
                sh = np.array([0.05, -0.01, 0.09], dtype=np.float32)
                hi = np.array([-0.02, 0.05, 0.07], dtype=np.float32)
                sat = 1.15
            else:  # vintage_film
                sh = np.array([0.05, 0.04, 0.02], dtype=np.float32)
                hi = np.array([0.04, 0.02, -0.04], dtype=np.float32)
                sat = 0.88

            sh_w = np.clip(1.0 - lum * 1.35, 0.0, 1.0)[..., None]
            hi_w = np.clip((lum - 0.35) * 1.45, 0.0, 1.0)[..., None]
            tinted = np.clip(base + sh * sh_w + hi * hi_w, 0.0, 1.0)

            l_t = (0.2126 * tinted[..., 0] + 0.7152 * tinted[..., 1] + 0.0722 * tinted[..., 2])[..., None]
            graded = np.clip(l_t + (tinted - l_t) * sat, 0.0, 1.0)

        out = np.clip((1.0 - s) * out + s * graded, 0.0, 1.0)

    g_amp = max(0.0, min(0.08, float(grain_amount)))
    if g_amp > 0.0:
        rng = np.random.default_rng(seed)
        h, w, _ = out.shape
        # Coarse 2x2 film grain for natural organic texture
        gh, gw = max(1, h // 2), max(1, w // 2)
        noise = rng.normal(0.0, g_amp, size=(gh, gw, 1)).astype(np.float32)
        noise_full = np.repeat(np.repeat(noise, 2, axis=0), 2, axis=1)[:h, :w, :]
        out = np.clip(out + noise_full, 0.0, 1.0)

    return out
