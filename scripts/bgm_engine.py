#!/usr/bin/env python3
"""Royalty-free CC0 procedural BGM generator + custom audio/Lyria loader."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import urllib.request
import wave
from pathlib import Path
from typing import Any

import numpy as np

from common import (
    compute_scene_timeline,
    convert_to_wav_48k,
    get_secret,
    load_project,
    probe_media_duration,
)

SAMPLE_RATE = 48000

MOOD_SPECS: dict[str, dict[str, Any]] = {
    "anime_twilight": {
        "label": "Anime Twilight (Warm Piano & Pads)",
        "bpm": 76.0,
        "chords": [
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [196.00, 246.94, 293.66, 329.63],  # G6
            [164.81, 196.00, 246.94, 293.66],  # Em7
            [220.00, 261.63, 329.63, 493.88],  # Am9
        ],
        "arp_order": [0, 1, 2, 3, 2, 1, 3, 2],
        "bell_prob": 0.45,
        "warmth_hz": 2600.0,
    },
    "lofi_chill": {
        "label": "Lo-Fi Chill (Rhodes & Vinyl Warmth)",
        "bpm": 72.0,
        "chords": [
            [146.83, 174.61, 220.00, 261.63, 329.63],  # Dm9
            [196.00, 246.94, 293.66, 349.23],          # G7
            [130.81, 164.81, 196.00, 246.94, 293.66],  # Cmaj9
            [220.00, 277.18, 329.63, 392.00],          # A7
        ],
        "arp_order": [0, 2, 1, 3, 2, 0, 3, 1],
        "bell_prob": 0.25,
        "warmth_hz": 1800.0,
        "vinyl": True,
    },
    "cinematic_epic": {
        "label": "Cinematic Epic (Orchestral Pads)",
        "bpm": 68.0,
        "chords": [
            [146.83, 220.00, 293.66, 349.23],  # Dm
            [116.54, 174.61, 233.08, 293.66],  # Bb
            [174.61, 261.63, 349.23, 440.00],  # F
            [130.81, 196.00, 261.63, 329.63],  # C
        ],
        "arp_order": [0, 1, 2, 1, 3, 2, 1, 2],
        "bell_prob": 0.35,
        "warmth_hz": 3100.0,
    },
    "cyber_synth": {
        "label": "Cyber Synth (Dreamy Synthwave)",
        "bpm": 96.0,
        "chords": [
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [130.81, 164.81, 196.00, 261.63],  # C
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
        "arp_order": [0, 1, 2, 3, 0, 2, 1, 3],
        "bell_prob": 0.3,
        "warmth_hz": 3400.0,
        "saw_pad": True,
    },
    "dark_mystery": {
        "label": "Dark Mystery (Atmospheric Drone)",
        "bpm": 64.0,
        "chords": [
            [130.81, 155.56, 196.00, 293.66],  # Cm(add9)
            [103.83, 155.56, 196.00, 246.94],  # Abmaj7
            [174.61, 207.65, 261.63, 311.13],  # Fm7
            [196.00, 261.63, 293.66, 349.23],  # G7sus4
        ],
        "arp_order": [0, 2, 3, 1, 2, 0, 3, 2],
        "bell_prob": 0.4,
        "warmth_hz": 1650.0,
    },
    "upbeat_bright": {
        "label": "Upbeat Bright (Warm Plucks)",
        "bpm": 104.0,
        "chords": [
            [130.81, 164.81, 196.00, 293.66],  # Cadd9
            [196.00, 246.94, 293.66, 392.00],  # G
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        ],
        "arp_order": [0, 1, 2, 3, 2, 3, 1, 2],
        "bell_prob": 0.5,
        "warmth_hz": 3200.0,
    },
}


def _lowpass_fft(stereo: np.ndarray, cutoff_hz: float) -> np.ndarray:
    n = stereo.shape[0]
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    rolloff = 1.0 / (1.0 + (freqs / max(200.0, cutoff_hz)) ** 4)
    out = np.empty_like(stereo)
    for ch in range(2):
        spec = np.fft.rfft(stereo[:, ch])
        out[:, ch] = np.fft.irfft(spec * rolloff, n=n)
    return out


def _apply_stereo_reverb(stereo: np.ndarray) -> np.ndarray:
    wet = stereo.copy()
    taps = [(0.037, 0.34, 0, 1), (0.061, 0.26, 1, 0), (0.097, 0.19, 0, 1), (0.143, 0.13, 1, 0)]
    n = stereo.shape[0]
    for delay_s, gain, src_ch, dst_ch in taps:
        d = int(delay_s * SAMPLE_RATE)
        if d < n:
            wet[d:, dst_ch] += stereo[:-d, src_ch] * gain
    return 0.72 * stereo + 0.28 * wet


def synthesize_cc0_bgm(mood: str, duration: float, out_wav: Path, seed: int = 42) -> Path:
    spec = MOOD_SPECS.get(mood, MOOD_SPECS["anime_twilight"])
    rng = np.random.default_rng(seed)
    total_samples = max(SAMPLE_RATE, int(round(duration * SAMPLE_RATE)))
    t = np.arange(total_samples, dtype=np.float32) / SAMPLE_RATE

    bpm = float(spec["bpm"])
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    step_dur = beat_dur * 0.5  # eighth-note arp
    chords = spec["chords"]
    arp_order = spec["arp_order"]

    left = np.zeros(total_samples, dtype=np.float32)
    right = np.zeros(total_samples, dtype=np.float32)

    # 1. Warm detuned stereo pad + sub-bass per bar
    n_bars = int(np.ceil(duration / bar_dur))
    for bar_idx in range(n_bars):
        t0 = bar_idx * bar_dur
        t1 = min(duration, (bar_idx + 1) * bar_dur)
        i0 = int(t0 * SAMPLE_RATE)
        i1 = int(t1 * SAMPLE_RATE)
        if i1 <= i0:
            continue
        seg_t = t[i0:i1] - t0
        seg_len = i1 - i0
        att = min(int(0.45 * SAMPLE_RATE), seg_len // 3)
        rel = min(int(0.55 * SAMPLE_RATE), seg_len // 3)
        env = np.ones(seg_len, dtype=np.float32)
        if att > 0:
            env[:att] = np.linspace(0.0, 1.0, att, dtype=np.float32)
        if rel > 0:
            env[-rel:] = np.linspace(1.0, 0.0, rel, dtype=np.float32)

        chord = chords[bar_idx % len(chords)]
        pad_l = np.zeros(seg_len, dtype=np.float32)
        pad_r = np.zeros(seg_len, dtype=np.float32)
        for freq in chord:
            ph1 = rng.uniform(0.0, 2.0 * np.pi)
            ph2 = rng.uniform(0.0, 2.0 * np.pi)
            if spec.get("saw_pad"):
                w_l = np.sin(2 * np.pi * freq * 0.997 * seg_t + ph1) + 0.35 * np.sin(4 * np.pi * freq * 0.997 * seg_t)
                w_r = np.sin(2 * np.pi * freq * 1.003 * seg_t + ph2) + 0.35 * np.sin(4 * np.pi * freq * 1.003 * seg_t)
            else:
                w_l = np.sin(2 * np.pi * freq * 0.998 * seg_t + ph1) + 0.22 * np.sin(4 * np.pi * freq * 0.998 * seg_t)
                w_r = np.sin(2 * np.pi * freq * 1.002 * seg_t + ph2) + 0.22 * np.sin(4 * np.pi * freq * 1.002 * seg_t)
            pad_l += w_l * (0.14 / len(chord))
            pad_r += w_r * (0.14 / len(chord))

        sub_freq = chord[0] * 0.5
        sub = 0.14 * np.sin(2 * np.pi * sub_freq * seg_t)
        left[i0:i1] += (pad_l + sub) * env
        right[i0:i1] += (pad_r + sub) * env

    # 2. Gentle electric-piano / pluck arpeggios + crystalline bells
    n_steps = int(np.ceil(duration / step_dur))
    for step_idx in range(n_steps):
        t0 = step_idx * step_dur
        if t0 >= duration:
            break
        bar_idx = int(t0 / bar_dur)
        chord = chords[bar_idx % len(chords)]
        note_freq = chord[arp_order[step_idx % len(arp_order)] % len(chord)] * 2.0

        note_len = min(total_samples - int(t0 * SAMPLE_RATE), int(1.6 * SAMPLE_RATE))
        if note_len < 64:
            continue
        i0 = int(t0 * SAMPLE_RATE)
        nt = np.arange(note_len, dtype=np.float32) / SAMPLE_RATE
        decay = np.exp(-nt * 3.6) * (1.0 - np.exp(-nt * 95.0))
        tone = (
            np.sin(2 * np.pi * note_freq * nt)
            + 0.28 * np.sin(2 * np.pi * note_freq * 2.0 * nt) * np.exp(-nt * 5.0)
        ) * decay * 0.085
        pan = 0.35 if (step_idx % 2 == 0) else 0.65
        left[i0 : i0 + note_len] += tone * (1.0 - pan * 0.55)
        right[i0 : i0 + note_len] += tone * (0.45 + pan * 0.55)

        if step_idx % 4 == 0 and rng.random() < float(spec["bell_prob"]):
            bell_f = note_freq * 2.0
            b_decay = np.exp(-nt * 2.4) * (1.0 - np.exp(-nt * 120.0))
            bell = np.sin(2 * np.pi * bell_f * nt) * b_decay * 0.032
            left[i0 : i0 + note_len] += bell * 0.7
            right[i0 : i0 + note_len] += bell * 0.9

    stereo = np.stack([left, right], axis=1)
    if spec.get("vinyl"):
        hiss = rng.normal(0.0, 0.0022, size=stereo.shape).astype(np.float32)
        stereo += hiss

    stereo = _lowpass_fft(stereo, float(spec["warmth_hz"]))
    stereo = _apply_stereo_reverb(stereo)

    # Smooth global edge fade & peak normalize to -3 dBFS
    fade_in = min(int(0.8 * SAMPLE_RATE), total_samples // 6)
    fade_out = min(int(1.2 * SAMPLE_RATE), total_samples // 6)
    if fade_in > 0:
        stereo[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
    if fade_out > 0:
        stereo[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)[:, None]

    peak = float(np.max(np.abs(stereo)))
    if peak > 1e-6:
        stereo = stereo * (0.707 / peak)

    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return out_wav


def prepare_custom_audio(src: Path, duration: float, out_wav: Path) -> Path:
    """Loop or trim a user-supplied audio track cleanly to exact duration."""
    if not src.is_file():
        raise FileNotFoundError(f"Custom BGM file not found: {src}")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-stream_loop",
            "-1",
            "-i",
            str(src),
            "-t",
            f"{duration:.3f}",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Failed preparing custom BGM: {res.stderr[-500:]}")
    return out_wav


def prepare_bgm(project_dir: Path, project: dict[str, Any], duration_override: float | None = None) -> dict[str, Any]:
    bgm = project.get("bgm", {})
    out_wav = project_dir / "audio" / "bgm.wav"
    if not bgm.get("enabled", True):
        return {"ok": True, "enabled": False, "bgm_wav": ""}

    _, total_dur = compute_scene_timeline(project)
    dur = max(2.0, float(duration_override or total_dur or 8.0))
    source = bgm.get("source", "procedural")
    mood = bgm.get("mood", "anime_twilight")

    if source == "file" and bgm.get("file"):
        prepare_custom_audio(Path(bgm["file"]).expanduser().resolve(), dur, out_wav)
    elif source == "url" and bgm.get("url"):
        with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            urllib.request.urlretrieve(bgm["url"], tmp_path)
            prepare_custom_audio(tmp_path, dur, out_wav)
        finally:
            tmp_path.unlink(missing_ok=True)
    elif source == "gemini-lyria":
        cli = shutil.which("gemini-api")
        gm_key = get_secret("GEMINI_API_KEY", project_dir)
        if not cli or not gm_key:
            raise RuntimeError("gemini-lyria requires gemini-api CLI on PATH and GEMINI_API_KEY.")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_raw = Path(tmp.name)
        try:
            prompt = f"Instrumental {mood.replace('_', ' ')} soundtrack, seamless background music, no vocals"
            res = subprocess.run([cli, "music", prompt, "--out", str(tmp_raw)], capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise RuntimeError(f"gemini-api music failed: {res.stderr[-400:]}")
            convert_to_wav_48k(tmp_raw, tmp_raw.with_suffix(".48k.wav"))
            prepare_custom_audio(tmp_raw.with_suffix(".48k.wav"), dur, out_wav)
        finally:
            tmp_raw.unlink(missing_ok=True)
            tmp_raw.with_suffix(".48k.wav").unlink(missing_ok=True)
    else:
        synthesize_cc0_bgm(mood, dur, out_wav, seed=int(bgm.get("seed", 42)))

    return {
        "ok": True,
        "enabled": True,
        "source": source,
        "mood": mood,
        "duration": round(probe_media_duration(out_wav), 3),
        "bgm_wav": str(out_wav),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate or prepare royalty-free BGM for NanoVideoBanano.")
    parser.add_argument("--project", help="Path to project directory")
    parser.add_argument("--mood", default="anime_twilight", choices=list(MOOD_SPECS))
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--out", default=None, help="Explicit output WAV path when used standalone")
    args = parser.parse_args()

    if args.project:
        pdir, project = load_project(Path(args.project))
        if args.mood:
            project.setdefault("bgm", {})["mood"] = args.mood
        res = prepare_bgm(pdir, project, duration_override=args.duration)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        out_path = Path(args.out or "bgm.wav").expanduser().resolve()
        dur = args.duration or 10.0
        synthesize_cc0_bgm(args.mood, dur, out_path)
        print(json.dumps({"ok": True, "mood": args.mood, "duration": dur, "bgm_wav": str(out_path)}, indent=2))


if __name__ == "__main__":
    main()
