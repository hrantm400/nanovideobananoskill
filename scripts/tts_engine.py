#!/usr/bin/env python3
"""Multi-provider TTS synthesis engine with word-level timestamp extraction."""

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


def synthesize_scene(
    project_dir: Path,
    project: dict[str, Any],
    scene: dict[str, Any],
) -> dict[str, Any]:
    tts_cfg = project.get("tts", {})
    provider = scene.get("tts_provider") or tts_cfg.get("provider", "edge-tts")
    voice = scene.get("tts_voice") or tts_cfg.get("voice", "")
    language = tts_cfg.get("language", project.get("language", "ru"))
    rate = tts_cfg.get("rate", "+0%")
    pitch = tts_cfg.get("pitch", "+0Hz")
    model = tts_cfg.get("model", "")
    instruct = scene.get("tts_instruct") or tts_cfg.get("instruct", "")
    endpoint = tts_cfg.get("endpoint") or get_secret("QWEN_TTS_URL", project_dir)

    text = (scene.get("narration") or "").strip()
    sc_id = scene["id"]
    audio_dir = project_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    wav_rel = f"audio/{sc_id}.wav"
    words_rel = f"audio/{sc_id}_words.json"
    out_wav = project_dir / wav_rel
    out_words = project_dir / words_rel

    if not text or provider == "none":
        dur = max(float(scene.get("min_duration", 4.0)), float(scene.get("duration", 5.0)))
        words = estimate_word_timings(text, max(0.5, dur - float(scene.get("pad_before", 0.35)) - float(scene.get("pad_after", 0.55))))
        out_words.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
        scene["audio_file"] = ""
        scene["audio_duration"] = 0.0
        scene["words_file"] = words_rel
        scene["duration"] = round(dur, 3)
        return {"scene_id": sc_id, "provider": provider, "duration": scene["duration"], "words": len(words), "silent": True}

    if provider == "edge-tts":
        words = synthesize_edge_tts(text, voice, rate, pitch, out_wav)
    elif provider == "elevenlabs":
        words = synthesize_elevenlabs(text, voice, model, get_secret("ELEVENLABS_API_KEY", project_dir), out_wav)
    elif provider == "gemini-tts":
        words = synthesize_gemini_tts(text, voice, model, get_secret("GEMINI_API_KEY", project_dir), out_wav)
    elif provider == "kittentts":
        words = synthesize_kittentts(text, voice, out_wav)
    elif provider == "kokoro":
        words = synthesize_kokoro(text, voice, language, out_wav)
    elif provider == "qwen3-tts":
        words = synthesize_qwen3_tts(text, voice, language, instruct, endpoint, out_wav)
    else:
        raise ValueError(f"Unsupported TTS provider: {provider}")

    audio_dur = round(probe_media_duration(out_wav), 4)
    pad_before = float(scene.get("pad_before", 0.35))
    pad_after = float(scene.get("pad_after", 0.55))
    min_dur = float(scene.get("min_duration", 3.5))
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
    parser.add_argument("--scene", default=None, help="Synthesize only this scene ID")
    parser.add_argument("--check", action="store_true", help="Print provider availability & voices JSON")
    args = parser.parse_args()

    if args.check:
        pdir = Path(args.project).expanduser().resolve() if args.project else None
        print(json.dumps(check_providers(pdir), ensure_ascii=False, indent=2))
        return

    if not args.project:
        raise SystemExit("Provide --project <dir> or --check.")

    pdir, project = load_project(Path(args.project))
    results = []
    for sc in project.get("scenes", []):
        if args.scene and sc.get("id") != args.scene:
            continue
        results.append(synthesize_scene(pdir, project, sc))

    save_project(pdir, project)
    print(json.dumps({"ok": True, "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
