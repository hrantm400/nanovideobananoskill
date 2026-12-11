#!/usr/bin/env python3
"""Multi-provider TTS synthesis engine with continuous keyword-synced shot alignment."""

from __future__ import annotations

import argparse
import asyncio
import base64
import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from common import (
    PACING_PRESETS,
    convert_to_wav_48k,
    get_secret,
    load_project,
    probe_media_duration,
    save_project,
)

VOICE_CATALOG: dict[str, list[dict[str, str]]] = {
    "edge-tts": [
        {"id": "ru-RU-SvetlanaNeural", "label": "Russian · Svetlana (Female)"},
        {"id": "ru-RU-DmitryNeural", "label": "Russian · Dmitry (Male)"},
        {"id": "en-US-AndrewNeural", "label": "English US · Andrew (Male)"},
        {"id": "en-US-AriaNeural", "label": "English US · Aria (Female)"},
        {"id": "en-GB-RyanNeural", "label": "English UK · Ryan (Male)"},
        {"id": "ja-JP-NanamiNeural", "label": "Japanese · Nanami (Female)"},
        {"id": "ja-JP-KeitaNeural", "label": "Japanese · Keita (Male)"},
        {"id": "tr-TR-EmelNeural", "label": "Turkish · Emel (Female)"},
        {"id": "tr-TR-AhmetNeural", "label": "Turkish · Ahmet (Male)"},
    ],
    "elevenlabs": [
        {"id": "rachel", "label": "Rachel (Warm Narrative)"},
        {"id": "adam", "label": "Adam (Deep Cinema)"},
        {"id": "bella", "label": "Bella (Soft Storytelling)"},
        {"id": "antoni", "label": "Antoni (Expressive)"},
        {"id": "josh", "label": "Josh (Young Clear)"},
        {"id": "charlotte", "label": "Charlotte (Crisp)"},
    ],
    "gemini-tts": [
        {"id": "Kore", "label": "Kore (Clear Neutral)"},
        {"id": "Puck", "label": "Puck (Upbeat Expressive)"},
        {"id": "Charon", "label": "Charon (Deep Informative)"},
        {"id": "Fenrir", "label": "Fenrir (Excitable Dramatic)"},
        {"id": "Aoede", "label": "Aoede (Breezy Story)"},
        {"id": "Zephyr", "label": "Zephyr (Bright)"},
    ],
    "kittentts": [
        {"id": "expr-voice-2-f", "label": "Kitten Female 2"},
        {"id": "expr-voice-2-m", "label": "Kitten Male 2"},
        {"id": "expr-voice-3-f", "label": "Kitten Female 3"},
        {"id": "expr-voice-3-m", "label": "Kitten Male 3"},
    ],
    "kokoro": [
        {"id": "af_heart", "label": "Kokoro Heart (EN Female)"},
        {"id": "am_adam", "label": "Kokoro Adam (EN Male)"},
        {"id": "jf_alpha", "label": "Kokoro Alpha (JP Female)"},
    ],
    "qwen3-tts": [
        {"id": "Vivian", "label": "Vivian (Expressive)"},
        {"id": "Ryan", "label": "Ryan (Dynamic)"},
        {"id": "Serena", "label": "Serena (Warm)"},
    ],
    "none": [{"id": "silent", "label": "Silent / Music Only"}],
}

ELEVENLABS_ALIASES: dict[str, str] = {
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "adam": "pNInz6obpgDQGcFmaJgB",
    "bella": "EXAVITQu4vr4xnSDxMaL",
    "antoni": "ErXwobaYiN019PkySvjV",
    "josh": "TxGEqnHWrfWFTfGW9XjX",
    "charlotte": "XB0fDUnXU5powFXDhCwa",
}


def has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def check_providers(project_dir: Path | None = None) -> dict[str, Any]:
    el_key = bool(get_secret("ELEVENLABS_API_KEY", project_dir))
    gm_key = bool(get_secret("GEMINI_API_KEY", project_dir))
    qwen_url = bool(get_secret("QWEN_TTS_URL", project_dir))
    return {
        "providers": {
            "edge-tts": {"available": has_module("edge_tts"), "requires_key": False, "key_configured": True},
            "kittentts": {"available": has_module("kittentts"), "requires_key": False, "key_configured": True},
            "kokoro": {"available": has_module("kokoro") or has_module("kokoro_onnx"), "requires_key": False, "key_configured": True},
            "qwen3-tts": {"available": qwen_url or has_module("qwen_tts"), "requires_key": False, "key_configured": qwen_url},
            "gemini-tts": {"available": gm_key, "requires_key": True, "key_configured": gm_key, "cli": shutil.which("gemini-api") is not None},
            "elevenlabs": {"available": el_key, "requires_key": True, "key_configured": el_key},
            "none": {"available": True, "requires_key": False, "key_configured": True},
        },
        "voices": VOICE_CATALOG,
    }


def estimate_word_timings(text: str, duration: float) -> list[dict[str, Any]]:
    """Build character-weighted word timings across [0, duration]."""
    tokens = [tok for tok in re.split(r"\s+", text.strip()) if tok]
    if not tokens or duration <= 0:
        return []
    pad_start = min(0.06, duration * 0.04)
    pad_end = min(0.08, duration * 0.05)
    usable = max(0.1, duration - pad_start - pad_end)

    weights = []
    for tok in tokens:
        w = max(2, len(re.sub(r"[^\wа-яА-ЯёЁ]", "", tok)))
        if tok.endswith((",", ";", ":")):
            w += 2
        elif tok.endswith((".", "!", "?", "—")):
            w += 4
        weights.append(float(w))

    total_w = sum(weights) or float(len(tokens))
    cursor = pad_start
    words: list[dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        span = usable * (w / total_w)
        words.append({"word": tok, "start": round(cursor, 4), "end": round(cursor + span, 4)})
        cursor += span
    return words


def synthesize_edge_tts(text: str, voice: str, rate: str, pitch: str, out_wav: Path) -> list[dict[str, Any]]:
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("edge-tts is not installed. Run: pip install edge-tts") from exc

    async def _run_once(target_voice: str) -> tuple[bytes, list[dict[str, Any]]]:
        try:
            comm = edge_tts.Communicate(
                text,
                voice=target_voice,
                rate=rate or "+0%",
                pitch=pitch or "+0Hz",
                boundary="WordBoundary",
            )
        except TypeError:
            comm = edge_tts.Communicate(text, voice=target_voice, rate=rate or "+0%", pitch=pitch or "+0Hz")
        audio_chunks: list[bytes] = []
        boundaries: list[dict[str, Any]] = []
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_chunks.append(chunk["data"])
            elif ctype == "WordBoundary":
                start_s = float(chunk["offset"]) / 10_000_000.0
                dur_s = float(chunk["duration"]) / 10_000_000.0
                boundaries.append(
                    {
                        "word": str(chunk["text"]).strip(),
                        "start": round(start_s, 4),
                        "end": round(start_s + max(0.04, dur_s), 4),
                    }
                )
        return b"".join(audio_chunks), boundaries

    primary = voice or "ru-RU-SvetlanaNeural"
    candidates = [primary]
    if primary.startswith("ru-") and primary != "ru-RU-SvetlanaNeural":
        candidates.append("ru-RU-SvetlanaNeural")
    elif primary.startswith("en-") and primary != "en-US-AriaNeural":
        candidates.append("en-US-AriaNeural")

    mp3_bytes = b""
    words: list[dict[str, Any]] = []
    last_err: Exception | None = None
    for cand in candidates:
        for _attempt in range(2):
            try:
                mp3_bytes, words = asyncio.run(_run_once(cand))
                if mp3_bytes:
                    break
            except Exception as exc:
                last_err = exc
        if mp3_bytes:
            break
    if not mp3_bytes:
        raise RuntimeError(f"edge-tts failed ({last_err})")
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp.write(mp3_bytes)
        tmp_path = Path(tmp.name)
    try:
        convert_to_wav_48k(tmp_path, out_wav)
    finally:
        tmp_path.unlink(missing_ok=True)
    dur = probe_media_duration(out_wav)
    if not words:
        words = estimate_word_timings(text, dur)
    return words


def _alignment_to_words(text: str, chars: list[str], starts: list[float], ends: list[float]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    cur_chars: list[str] = []
    w_start: float | None = None
    w_end: float = 0.0
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur_chars and w_start is not None:
                words.append({"word": "".join(cur_chars), "start": round(w_start, 4), "end": round(w_end, 4)})
                cur_chars = []
                w_start = None
        else:
            if w_start is None:
                w_start = float(st)
            w_end = float(en)
            cur_chars.append(ch)
    if cur_chars and w_start is not None:
        words.append({"word": "".join(cur_chars), "start": round(w_start, 4), "end": round(w_end, 4)})
    return words


def synthesize_elevenlabs(text: str, voice: str, model: str, api_key: str, out_wav: Path) -> list[dict[str, Any]]:
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing. Add it in Studio UI -> Voice & Keys or .env.local.")
    voice_id = ELEVENLABS_ALIASES.get(voice.lower().strip(), voice.strip() or ELEVENLABS_ALIASES["rachel"])
    payload = json.dumps({"text": text, "model_id": model or "eleven_multilingual_v2"}).encode("utf-8")

    url_ts = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
    req = urllib.request.Request(
        url_ts,
        data=payload,
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        audio_bytes = base64.b64decode(data["audio_base64"])
        align = data.get("alignment") or data.get("normalized_alignment") or {}
        words = _alignment_to_words(
            text,
            align.get("characters", []),
            align.get("character_start_times_seconds", []),
            align.get("character_end_times_seconds", []),
        )
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"ElevenLabs API error HTTP {err.code}: {detail}") from err

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = Path(tmp.name)
    try:
        convert_to_wav_48k(tmp_path, out_wav)
    finally:
        tmp_path.unlink(missing_ok=True)

    if not words:
        words = estimate_word_timings(text, probe_media_duration(out_wav))
    return words


def synthesize_gemini_tts(text: str, voice: str, model: str, api_key: str, out_wav: Path) -> list[dict[str, Any]]:
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it in Studio UI -> Voice & Keys or .env.local.")

    cli = shutil.which("gemini-api")
    if cli and model == "gemini-3.8-flash-tts":
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = Path(tmp.name)
        try:
            env = {"GEMINI_API_KEY": api_key, "PATH": "/usr/local/bin:/usr/bin:/bin"}
            res = subprocess.run(
                [cli, "tts", text, "-v", voice or "Kore", "-m", model, "--out", str(tmp_wav)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0 and tmp_wav.is_file():
                convert_to_wav_48k(tmp_wav, out_wav)
                return estimate_word_timings(text, probe_media_duration(out_wav))
        finally:
            tmp_wav.unlink(missing_ok=True)

    target_model = model or "gemini-2.5-flash-preview-tts"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent?key={api_key}"
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice or "Kore"}}},
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Gemini TTS HTTP {err.code}: {detail}") from err

    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    inline = next((p["inlineData"] for p in parts if "inlineData" in p), None)
    if not inline:
        raise RuntimeError("Gemini TTS response contained no inlineData audio.")
    raw = base64.b64decode(inline["data"])
    mime = inline.get("mimeType", "audio/L16;rate=24000")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        if "L16" in mime or "pcm" in mime.lower():
            m_rate = re.search(r"rate=(\d+)", mime)
            sr = int(m_rate.group(1)) if m_rate else 24000
            with wave.open(tmp, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(raw)
        else:
            tmp.write(raw)
    try:
        convert_to_wav_48k(tmp_path, out_wav)
    finally:
        tmp_path.unlink(missing_ok=True)
    return estimate_word_timings(text, probe_media_duration(out_wav))


def synthesize_kittentts(text: str, voice: str, out_wav: Path) -> list[dict[str, Any]]:
    try:
        from kittentts import KittenTTS  # type: ignore
    except ImportError as exc:
        raise RuntimeError("kittentts is not installed. Install with: pip install kittentts") from exc
    import numpy as np

    model = KittenTTS("KittenML/kitten-tts-nano-0.2")
    audio = model.generate(text, voice=voice or "expr-voice-2-f")
    pcm = (np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0) * 32767.0).astype(np.int16)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        with wave.open(tmp, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm.tobytes())
    try:
        convert_to_wav_48k(tmp_path, out_wav)
    finally:
        tmp_path.unlink(missing_ok=True)
    return estimate_word_timings(text, probe_media_duration(out_wav))


def synthesize_kokoro(text: str, voice: str, language: str, out_wav: Path) -> list[dict[str, Any]]:
    try:
        from kokoro import KPipeline  # type: ignore
    except ImportError as exc:
        raise RuntimeError("kokoro is not installed. Install with: pip install kokoro soundfile") from exc
    import numpy as np

    lang_code = "j" if language.startswith("ja") else "a"
    pipe = KPipeline(lang_code=lang_code)
    chunks = [np.asarray(audio, dtype=np.float32) for _, _, audio in pipe(text, voice=voice or "af_heart")]
    if not chunks:
        raise RuntimeError("Kokoro returned no audio.")
    merged = np.concatenate(chunks)
    pcm = (np.clip(merged, -1.0, 1.0) * 32767.0).astype(np.int16)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        with wave.open(tmp, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm.tobytes())
    try:
        convert_to_wav_48k(tmp_path, out_wav)
    finally:
        tmp_path.unlink(missing_ok=True)
    return estimate_word_timings(text, probe_media_duration(out_wav))


def synthesize_qwen3_tts(
    text: str,
    voice: str,
    language: str,
    instruct: str,
    endpoint: str,
    out_wav: Path,
) -> list[dict[str, Any]]:
    if endpoint:
        url = endpoint.rstrip("/")
        if not url.endswith("/audio/speech"):
            url = f"{url}/v1/audio/speech" if not url.endswith("/v1") else f"{url}/audio/speech"
        payload = {
            "model": "qwen3-tts",
            "input": text,
            "voice": voice or "Vivian",
            "response_format": "wav",
            "language": language,
            "instruct": instruct,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = Path(tmp.name)
        try:
            convert_to_wav_48k(tmp_path, out_wav)
        finally:
            tmp_path.unlink(missing_ok=True)
        return estimate_word_timings(text, probe_media_duration(out_wav))

    if has_module("qwen_tts"):
        raise RuntimeError("Direct qwen_tts Python weights require configuring model path or setting QWEN_TTS_URL endpoint.")
    raise RuntimeError("qwen3-tts requires QWEN_TTS_URL (local OpenAI-compatible server) or qwen-tts installed.")


def _synthesize_text(
    project_dir: Path,
    project: dict[str, Any],
    text: str,
    out_wav: Path,
    provider_override: str = "",
    voice_override: str = "",
    instruct_override: str = "",
) -> list[dict[str, Any]]:
    tts_cfg = project.get("tts", {})
    provider = provider_override or tts_cfg.get("provider", "edge-tts")
    voice = voice_override or tts_cfg.get("voice", "")
    language = tts_cfg.get("language", project.get("language", "ru"))
    rate = tts_cfg.get("rate", "+0%")
    pitch = tts_cfg.get("pitch", "+0Hz")
    model = tts_cfg.get("model", "")
    instruct = instruct_override or tts_cfg.get("instruct", "")
    endpoint = tts_cfg.get("endpoint") or get_secret("QWEN_TTS_URL", project_dir)

    if provider == "edge-tts":
        return synthesize_edge_tts(text, voice, rate, pitch, out_wav)
    if provider == "elevenlabs":
        return synthesize_elevenlabs(text, voice, model, get_secret("ELEVENLABS_API_KEY", project_dir), out_wav)
    if provider == "gemini-tts":
        return synthesize_gemini_tts(text, voice, model, get_secret("GEMINI_API_KEY", project_dir), out_wav)
    if provider == "kittentts":
        return synthesize_kittentts(text, voice, out_wav)
    if provider == "kokoro":
        return synthesize_kokoro(text, voice, language, out_wav)
    if provider == "qwen3-tts":
        return synthesize_qwen3_tts(text, voice, language, instruct, endpoint, out_wav)
    raise ValueError(f"Unsupported TTS provider: {provider}")


def _norm_token(tok: str) -> str:
    return re.sub(r"[^\wа-яА-ЯёЁ]", "", tok.lower()).replace("ё", "е")


def align_scenes_to_keywords(
    project: dict[str, Any],
    words: list[dict[str, Any]],
    audio_dur: float,
    pad_before: float = 0.25,
    pad_after: float = 0.65,
    lead_sec: float = 0.12,
) -> list[dict[str, Any]]:
    """Snap scene boundaries cleanly to spoken trigger keywords or natural phrase beats."""
    scenes = project.get("scenes", [])
    if not scenes:
        return []
    total_video_dur = max(3.0, audio_dur + pad_before + pad_after)
    n_scenes = len(scenes)
    if n_scenes == 1:
        scenes[0]["start_time"] = 0.0
        scenes[0]["end_time"] = round(total_video_dur, 4)
        scenes[0]["duration"] = round(total_video_dur, 4)
        return [{"scene_id": scenes[0]["id"], "trigger_word": scenes[0].get("trigger_word", ""), "start": 0.0, "end": round(total_video_dur, 4)}]

    cuts: list[float] = [0.0]
    word_cursor = 0
    pacing_cfg = PACING_PRESETS.get(project.get("pacing", "dynamic"), PACING_PRESETS["dynamic"])
    ideal_step = total_video_dur / n_scenes

    for idx in range(1, n_scenes):
        sc = scenes[idx]
        trig = _norm_token(sc.get("trigger_word", ""))
        matched_t: float | None = None
        if trig and words:
            prefix = trig[: max(3, len(trig) - 1)]
            for wi in range(word_cursor, len(words)):
                wt = _norm_token(words[wi]["word"])
                if not wt:
                    continue
                if wt == trig or (len(prefix) >= 3 and wt.startswith(prefix)):
                    matched_t = max(cuts[-1] + 0.9, pad_before + float(words[wi]["start"]) - lead_sec)
                    word_cursor = wi + 1
                    break

        if matched_t is None and words:
            target_t = max(cuts[-1] + 0.9, idx * ideal_step)
            best_wi = min(
                range(word_cursor, len(words)),
                key=lambda i: abs((pad_before + float(words[i]["start"])) - target_t),
                default=word_cursor,
            )
            matched_t = max(cuts[-1] + 0.9, pad_before + float(words[best_wi]["start"]) - lead_sec)
            sc["trigger_word"] = _norm_token(words[best_wi]["word"])
            word_cursor = min(len(words) - 1, best_wi + 1)
        elif matched_t is None:
            matched_t = max(cuts[-1] + 0.9, idx * max(1.2, min(ideal_step, pacing_cfg["target_beat_sec"])))

        max_allowed = total_video_dur - (n_scenes - idx) * 0.9
        cuts.append(round(min(matched_t, max(cuts[-1] + 0.9, max_allowed)), 4))

    cuts.append(round(total_video_dur, 4))
    summary = []
    for idx, sc in enumerate(scenes):
        sc["start_time"] = cuts[idx]
        sc["end_time"] = cuts[idx + 1]
        sc["duration"] = round(cuts[idx + 1] - cuts[idx], 4)
        summary.append(
            {
                "scene_id": sc["id"],
                "trigger_word": sc.get("trigger_word", ""),
                "start": sc["start_time"],
                "end": sc["end_time"],
                "duration": sc["duration"],
            }
        )
    return summary


def parse_dialogue_segments(story: str) -> list[dict[str, str]]:
    """Detect `Speaker: text` lines for multi-speaker synthesis; returns 1 item if single-narrator."""
    lines = [ln.strip() for ln in story.splitlines() if ln.strip()]
    parsed: list[dict[str, str]] = []
    speaker_pat = re.compile(r"^([A-Za-zА-Яа-яЁё0-9_\- ]{2,24})\s*:\s+(.+)$")
    for ln in lines:
        m = speaker_pat.match(ln)
        if m:
            parsed.append({"speaker": m.group(1).strip(), "text": m.group(2).strip()})
    if parsed and len(parsed) == len(lines):
        return parsed
    return [{"speaker": "", "text": story.strip()}]


def _concat_wavs_with_gaps(turn_wavs: list[Path], gap_sec: float, out_wav: Path) -> list[float]:
    """Concatenate 48kHz stereo WAVs with clean conversational gaps; returns start offset per turn."""
    import numpy as np

    sr = 48000
    gap_samples = max(0, int(round(gap_sec * sr)))
    chunks: list[np.ndarray] = []
    offsets: list[float] = []
    cursor = 0
    for idx, p in enumerate(turn_wavs):
        offsets.append(cursor / sr)
        with wave.open(str(p), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            ch = wf.getnchannels()
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
            st = np.stack([pcm, pcm], axis=1) if ch == 1 else pcm.reshape(-1, ch)[:, :2]
        chunks.append(st)
        cursor += st.shape[0]
        if idx < len(turn_wavs) - 1 and gap_samples > 0:
            chunks.append(np.zeros((gap_samples, 2), dtype=np.float32))
            cursor += gap_samples

    merged = np.concatenate(chunks, axis=0) if chunks else np.zeros((sr, 2), dtype=np.float32)
    pcm_out = (np.clip(merged, -1.0, 1.0) * 32767.0).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_out.tobytes())
    return offsets


def synthesize_continuous_story(project_dir: Path, project: dict[str, Any]) -> dict[str, Any]:
    """Synthesize full story (single narrator or multi-speaker) and align scene cuts to keywords."""
    scenes = project.get("scenes", [])
    story = (project.get("story") or "").strip()
    if not story:
        story = " ".join((sc.get("narration") or "").strip() for sc in scenes if (sc.get("narration") or "").strip())
        project["story"] = story

    tts_cfg = project.get("tts", {})
    provider = tts_cfg.get("provider", "edge-tts")
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    wav_rel = "audio/narration_full.wav"
    words_rel = "audio/narration_words.json"
    out_wav = project_dir / wav_rel
    out_words = project_dir / words_rel

    pad_before = float(project.get("pad_before", 0.25))
    pad_after = float(project.get("pad_after", 0.65))

    if not story or provider == "none":
        est_dur = sum(max(1.5, float(sc.get("duration", 2.4))) for sc in scenes)
        plain = " ".join(seg["text"] for seg in parse_dialogue_segments(story))
        words = estimate_word_timings(plain, max(1.0, est_dur - pad_before - pad_after))
        out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
        project["audio_full_file"] = ""
        project["audio_full_duration"] = 0.0
        project["words_full_file"] = words_rel
        aligned = align_scenes_to_keywords(project, words, max(1.0, est_dur - pad_before - pad_after), pad_before, pad_after)
        return {"mode": "continuous", "provider": provider, "silent": True, "words": len(words), "scenes": aligned}

    segments = parse_dialogue_segments(story)
    speakers_cfg = project.get("speakers", {})

    if len(segments) == 1 and not segments[0]["speaker"]:
        words = _synthesize_text(project_dir, project, segments[0]["text"], out_wav)
    else:
        turn_wavs: list[Path] = []
        turn_words: list[list[dict[str, Any]]] = []
        default_palette = ["#FFD54F", "#FF7EB6", "#38BDF8", "#34D399"]
        for idx, seg in enumerate(segments):
            sp_name = seg["speaker"] or f"Speaker {idx + 1}"
            sp_meta = speakers_cfg.get(sp_name, {})
            sp_prov = sp_meta.get("provider", "")
            sp_voice = sp_meta.get("voice", "")
            sp_rate = sp_meta.get("rate", tts_cfg.get("rate", "+0%"))
            sp_pitch = sp_meta.get("pitch", tts_cfg.get("pitch", "+0Hz"))
            sp_accent = sp_meta.get("accent_color") or default_palette[idx % len(default_palette)]

            turn_path = audio_dir / f"_turn_{idx + 1:02d}.wav"
            old_rate, old_pitch = tts_cfg.get("rate"), tts_cfg.get("pitch")
            tts_cfg["rate"], tts_cfg["pitch"] = sp_rate, sp_pitch
            try:
                w_list = _synthesize_text(
                    project_dir,
                    project,
                    seg["text"],
                    turn_path,
                    provider_override=sp_prov,
                    voice_override=sp_voice,
                    instruct_override=sp_meta.get("instruct", ""),
                )
            finally:
                tts_cfg["rate"], tts_cfg["pitch"] = old_rate, old_pitch

            for w in w_list:
                w["speaker"] = sp_name
                w["accent_color"] = sp_accent
            turn_wavs.append(turn_path)
            turn_words.append(w_list)

        offsets = _concat_wavs_with_gaps(turn_wavs, gap_sec=0.22, out_wav=out_wav)
        words = []
        for off, w_list in zip(offsets, turn_words):
            for w in w_list:
                words.append(
                    {
                        "word": w["word"],
                        "start": round(float(w["start"]) + off, 4),
                        "end": round(float(w["end"]) + off, 4),
                        "speaker": w.get("speaker", ""),
                        "accent_color": w.get("accent_color", ""),
                    }
                )
        for p in turn_wavs:
            p.unlink(missing_ok=True)

    audio_dur = round(probe_media_duration(out_wav), 4)
    out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
    project["audio_full_file"] = wav_rel
    project["audio_full_duration"] = audio_dur
    project["words_full_file"] = words_rel
    aligned = align_scenes_to_keywords(project, words, audio_dur, pad_before=pad_before, pad_after=pad_after)
    return {
        "mode": "continuous",
        "multi_speaker": len(segments) > 1 or bool(segments[0]["speaker"]),
        "speakers": [s["speaker"] for s in segments if s["speaker"]],
        "provider": provider,
        "audio_file": wav_rel,
        "audio_duration": audio_dur,
        "words": len(words),
        "scenes": aligned,
    }


def synthesize_scene(
    project_dir: Path,
    project: dict[str, Any],
    scene: dict[str, Any],
) -> dict[str, Any]:
    tts_cfg = project.get("tts", {})
    provider = scene.get("tts_provider") or tts_cfg.get("provider", "edge-tts")
    text = (scene.get("narration") or "").strip()
    sc_id = scene["id"]
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    wav_rel = f"audio/{sc_id}.wav"
    words_rel = f"audio/{sc_id}_words.json"
    out_wav = project_dir / wav_rel
    out_words = project_dir / words_rel

    if not text or provider == "none":
        dur = max(float(scene.get("min_duration", 2.2)), float(scene.get("duration", 4.0)))
        words = estimate_word_timings(text, max(0.5, dur - float(scene.get("pad_before", 0.25)) - float(scene.get("pad_after", 0.4))))
        out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
        scene["audio_file"] = ""
        scene["audio_duration"] = 0.0
        scene["words_file"] = words_rel
        scene["duration"] = round(dur, 3)
        return {"scene_id": sc_id, "provider": provider, "duration": scene["duration"], "words": len(words), "silent": True}

    words = _synthesize_text(
        project_dir,
        project,
        text,
        out_wav,
        provider_override=scene.get("tts_provider", ""),
        voice_override=scene.get("tts_voice", ""),
        instruct_override=scene.get("tts_instruct", ""),
    )

    audio_dur = round(probe_media_duration(out_wav), 4)
    pad_before = float(scene.get("pad_before", 0.25))
    pad_after = float(scene.get("pad_after", 0.45))
    min_dur = float(scene.get("min_duration", 2.2))
    scene["audio_file"] = wav_rel
    scene["audio_duration"] = audio_dur
    scene["words_file"] = words_rel
    scene["duration"] = round(max(min_dur, audio_dur + pad_before + pad_after), 3)
    out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "scene_id": sc_id,
        "provider": provider,
        "audio_file": wav_rel,
        "audio_duration": audio_dur,
        "scene_duration": scene["duration"],
        "words": len(words),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-provider TTS engine for NanoVideoBanano.")
    parser.add_argument("--project", help="Path to project directory containing project.json")
    parser.add_argument("--scene", default=None, help="Synthesize only this scene ID (per-scene mode)")
    parser.add_argument("--align-only", action="store_true", help="Re-align scene cuts to existing narration_words.json")
    parser.add_argument("--check", action="store_true", help="Print provider availability & voices JSON")
    args = parser.parse_args()

    if args.check:
        pdir = Path(args.project).expanduser().resolve() if args.project else None
        print(json.dumps(check_providers(pdir), ensure_ascii=False, indent=2))
        return

    if not args.project:
        raise SystemExit("Provide --project <dir> or --check.")

    pdir, project = load_project(Path(args.project))
    if args.align_only:
        words_path = pdir / (project.get("words_full_file") or "audio/narration_words.json")
        if not words_path.is_file():
            raise SystemExit(f"Words file not found: {words_path}")
        words = json.loads(words_path.read_text(encoding="utf-8"))
        dur = float(project.get("audio_full_duration") or probe_media_duration(pdir / "audio" / "narration_full.wav") or 8.0)
        aligned = align_scenes_to_keywords(project, words, dur, float(project.get("pad_before", 0.25)), float(project.get("pad_after", 0.65)))
        save_project(pdir, project)
        print(json.dumps({"ok": True, "aligned": aligned}, ensure_ascii=False, indent=2))
        return

    if project.get("narration_mode", "per_scene") == "continuous" and not args.scene:
        res = synthesize_continuous_story(pdir, project)
        save_project(pdir, project)
        print(json.dumps({"ok": True, **res}, ensure_ascii=False, indent=2))
        return

    results = []
    for sc in project.get("scenes", []):
        if args.scene and sc.get("id") != args.scene:
            continue
        results.append(synthesize_scene(pdir, project, sc))

    save_project(pdir, project)
    print(json.dumps({"ok": True, "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
