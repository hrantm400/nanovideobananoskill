#!/usr/bin/env python3
"""Cinema-grade CC0 procedural transitional SFX engine (whoosh, zoom-punch, shimmer, hook chime)."""

from __future__ import annotations

import argparse
import json
import wave
from pathlib import Path
from typing import Any

import numpy as np

from common import compute_scene_timeline, load_project

SAMPLE_RATE = 48000


def _pink_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    """Generate smooth pink-spectrum noise (1/f) via FFT shaping."""
    white = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    shaping = 1.0 / np.maximum(freqs, 35.0) ** 0.55
    shaping[0] = 0.0
    pink = np.fft.irfft(np.fft.rfft(white) * shaping, n=n).astype(np.float32)
    peak = float(np.max(np.abs(pink)))
    return pink / peak if peak > 1e-6 else pink


def _lowpass_fft(sig: np.ndarray, cutoff_hz: float) -> np.ndarray:
    n = sig.shape[0]
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    rolloff = 1.0 / (1.0 + (freqs / max(60.0, cutoff_hz)) ** 4)
    if sig.ndim == 1:
        return np.fft.irfft(np.fft.rfft(sig) * rolloff, n=n).astype(np.float32)
    out = np.empty_like(sig)
    for c in range(sig.shape[1]):
        out[:, c] = np.fft.irfft(np.fft.rfft(sig[:, c]) * rolloff, n=n)
    return out.astype(np.float32)


def _sweep_bandpass(sig: np.ndarray, f_start: float, f_peak: float, f_end: float, q: float = 2.4) -> np.ndarray:
    """Smooth time-varying biquad bandpass filter for airy cinema whooshes."""
    n = len(sig)
    out = np.zeros(n, dtype=np.float32)
    block = 256
    x1 = x2 = y1 = y2 = 0.0
    for i0 in range(0, n, block):
        i1 = min(n, i0 + block)
        pos = (i0 + i1) * 0.5 / max(1, n)
        if pos < 0.45:
            fc = f_start + (f_peak - f_start) * (pos / 0.45) ** 1.3
        else:
            fc = f_peak + (f_end - f_peak) * ((pos - 0.45) / 0.55) ** 0.9
        w0 = 2.0 * np.pi * min(fc, SAMPLE_RATE * 0.42) / SAMPLE_RATE
        alpha = np.sin(w0) / (2.0 * q)
        b0 = alpha
        b1 = 0.0
        b2 = -alpha
        a0 = 1.0 + alpha
        a1 = -2.0 * np.cos(w0)
        a2 = 1.0 - alpha
        ib0, ib2, ia1, ia2 = b0 / a0, b2 / a0, a1 / a0, a2 / a0
        for j in range(i0, i1):
            x0 = float(sig[j])
            y0 = ib0 * x0 + ib2 * x2 - ia1 * y1 - ia2 * y2
            x2, x1 = x1, x0
            y2, y1 = y1, y0
            out[j] = y0
    return out


def _stereo_reverb(stereo: np.ndarray, wet_mix: float = 0.25) -> np.ndarray:
    wet = np.zeros_like(stereo)
    n = stereo.shape[0]
    for delay_s, gain, sc, dc in [(0.029, 0.38, 0, 1), (0.047, 0.30, 1, 0), (0.079, 0.22, 0, 1), (0.118, 0.14, 1, 0)]:
        d = int(delay_s * SAMPLE_RATE)
        if d < n:
            wet[d:, dc] += stereo[:-d, sc] * gain
    return (1.0 - wet_mix) * stereo + wet_mix * wet


def synth_whoosh_pan(direction: str = "right", seed: int = 10) -> tuple[np.ndarray, float]:
    """Velvety directional air whoosh with subtle warm chest thump."""
    dur = 0.58
    n = int(dur * SAMPLE_RATE)
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    u = t / dur
    env = np.sin(np.pi * u) ** 1.6

    pink = _pink_noise(n, rng)
    air = _sweep_bandpass(pink, 170.0, 1380.0, 220.0, q=2.2) * env
    body_freq = 92.0 - 44.0 * u
    phase = 2.0 * np.pi * np.cumsum(body_freq) / SAMPLE_RATE
    body = np.sin(phase).astype(np.float32) * (np.sin(np.pi * u) ** 2.0) * 0.28
    mono = air * 0.85 + body

    if direction == "left":
        pan = np.linspace(0.85, 0.15, n, dtype=np.float32)
    elif direction == "right":
        pan = np.linspace(0.15, 0.85, n, dtype=np.float32)
    else:
        pan = np.full(n, 0.5, dtype=np.float32)

    stereo = np.stack([mono * np.cos(pan * np.pi * 0.5), mono * np.sin(pan * np.pi * 0.5)], axis=1)
    stereo = _stereo_reverb(_lowpass_fft(stereo, 4200.0), wet_mix=0.22)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = stereo * (0.72 / peak)
    return stereo, 0.28  # anchor peak at cut


def synth_zoom_punch_hit(seed: int = 20) -> tuple[np.ndarray, float]:
    """Smooth airy riser leading into a warm cinema sub-bass impact."""
    riser_s = 0.26
    tail_s = 0.72
    n_r = int(riser_s * SAMPLE_RATE)
    n_t = int(tail_s * SAMPLE_RATE)
    n = n_r + n_t
    rng = np.random.default_rng(seed)

    # Pre-cut airy swell
    tr = np.arange(n_r, dtype=np.float32) / SAMPLE_RATE
    env_r = (tr / riser_s) ** 2.2
    riser = _sweep_bandpass(_pink_noise(n_r, rng), 180.0, 1450.0, 1650.0, q=2.5) * env_r * 0.55

    # Sub-bass drop at cut
    tt = np.arange(n_t, dtype=np.float32) / SAMPLE_RATE
    f_sub = 38.0 + 78.0 * np.exp(-tt * 14.0)
    ph = 2.0 * np.pi * np.cumsum(f_sub) / SAMPLE_RATE
    sub = np.tanh(1.35 * np.sin(ph)).astype(np.float32) * np.exp(-tt * 4.6) * (1.0 - np.exp(-tt * 180.0))
    air_hit = _lowpass_fft(_pink_noise(n_t, rng), 820.0) * np.exp(-tt * 9.0) * 0.30

    mono = np.zeros(n, dtype=np.float32)
    mono[:n_r] += riser
    mono[n_r:] += sub * 0.85 + air_hit
    stereo = np.stack([mono, mono], axis=1)
    stereo = _stereo_reverb(_lowpass_fft(stereo, 3200.0), wet_mix=0.20)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = stereo * (0.78 / peak)
    return stereo, riser_s


def synth_light_leak_shimmer(seed: int = 30) -> tuple[np.ndarray, float]:
    """Ethereal anime Maj9 crystalline bell shimmer + warm air bloom."""
    dur = 0.95
    n = int(dur * SAMPLE_RATE)
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE

    freqs = [880.0, 1318.51, 1975.53, 2217.46]  # A5, E6, B6, C#7
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    for idx, f in enumerate(freqs):
        delay = int(idx * 0.045 * SAMPLE_RATE)
        if delay >= n:
            continue
        tn = t[: n - delay]
        env = np.exp(-tn * (3.0 + idx * 0.4)) * (1.0 - np.exp(-tn * 45.0))
        tone = (np.sin(2 * np.pi * f * tn) + 0.3 * np.sin(2 * np.pi * (f * 1.003) * tn)) * env * 0.24
        pan = 0.25 + 0.5 * (idx / max(1, len(freqs) - 1))
        left[delay:] += tone * (1.0 - pan * 0.5)
        right[delay:] += tone * (0.5 + pan * 0.5)

    air = _lowpass_fft(_pink_noise(n, rng), 2100.0) * (np.sin(np.pi * (t / dur)) ** 1.8) * 0.14
    stereo = np.stack([left + air, right + air], axis=1)
    stereo = _stereo_reverb(stereo, wet_mix=0.36)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = stereo * (0.62 / peak)
    return stereo, 0.18


def synth_soft_swell(seed: int = 40) -> tuple[np.ndarray, float]:
    dur = 0.55
    n = int(dur * SAMPLE_RATE)
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    env = np.sin(np.pi * (t / dur)) ** 1.8
    air = _lowpass_fft(_pink_noise(n, rng), 1100.0) * env * 0.45
    stereo = _stereo_reverb(np.stack([air, air], axis=1), wet_mix=0.25)
    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = stereo * (0.45 / peak)
    return stereo, dur * 0.5


def build_sfx_track(project_dir: Path, project: dict[str, Any]) -> dict[str, Any]:
    """Place CC0 transitional SFX onto audio/sfx_track.wav aligned with exact scene cuts."""
    sfx_cfg = project.get("sfx", {})
    out_wav = project_dir / "audio" / "sfx_track.wav"
    if not sfx_cfg.get("enabled", True):
        return {"ok": True, "enabled": False, "sfx_wav": ""}

    timeline, total_dur = compute_scene_timeline(project)
    if total_dur <= 0:
        return {"ok": True, "enabled": False, "sfx_wav": ""}

    total_samples = max(SAMPLE_RATE, int(round(total_dur * SAMPLE_RATE)))
    mix = np.zeros((total_samples, 2), dtype=np.float32)
    events: list[dict[str, Any]] = []

    def _place(stereo: np.ndarray, at_sec: float, anchor_sec: float, gain: float = 1.0) -> None:
        i0 = int(round((at_sec - anchor_sec) * SAMPLE_RATE))
        src_start = max(0, -i0)
        dst_start = max(0, i0)
        avail = min(stereo.shape[0] - src_start, total_samples - dst_start)
        if avail > 0:
            mix[dst_start : dst_start + avail] += stereo[src_start : src_start + avail] * gain

    if project.get("hook", {}).get("enabled", False):
        chime, anc = synth_light_leak_shimmer(seed=77)
        _place(chime, 0.14, anc, gain=0.65)
        events.append({"at": 0.14, "type": "hook_intro_chime"})

    for idx, ti in enumerate(timeline[:-1]):
        trans = ti["transition"]
        cut_t = float(ti["cut_end"])
        if trans == "cut":
            continue
        if trans in ("zoom_punch", "zoom_fade"):
            snd, anc = synth_zoom_punch_hit(seed=100 + idx)
            sfx_name = "zoom_punch_hit"
        elif trans == "whip_left":
            snd, anc = synth_whoosh_pan("left", seed=200 + idx)
            sfx_name = "whoosh_left"
        elif trans == "whip_right":
            snd, anc = synth_whoosh_pan("right", seed=200 + idx)
            sfx_name = "whoosh_right"
        elif trans == "whip_up":
            snd, anc = synth_whoosh_pan("center", seed=200 + idx)
            sfx_name = "whoosh_up"
        elif trans == "light_leak":
            snd, anc = synth_light_leak_shimmer(seed=300 + idx)
            sfx_name = "light_leak_shimmer"
        else:
            snd, anc = synth_soft_swell(seed=400 + idx)
            sfx_name = "soft_swell"
        _place(snd, cut_t, anc, gain=1.0)
        events.append({"at": round(cut_t, 3), "transition": trans, "sfx": sfx_name})

    peak = float(np.max(np.abs(mix)))
    if peak > 0.92:
        mix = mix * (0.90 / peak)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())

    return {"ok": True, "enabled": True, "sfx_wav": str(out_wav), "events": events}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build transitional CC0 SFX track for NanoVideoBanano.")
    parser.add_argument("--project", required=True, help="Path to project directory")
    args = parser.parse_args()

    pdir, project = load_project(Path(args.project))
    res = build_sfx_track(pdir, project)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
