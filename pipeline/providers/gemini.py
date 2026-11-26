"""Gemini: text for the script stage, TTS for narration.

TTS returns raw PCM inside JSON; this module wraps it in a WAV container so the
rest of the pipeline only ever deals with WAV files.
"""

from __future__ import annotations

import base64
import io
import re
import time
import wave

import requests

from . import ProviderError

API = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_TEXT_MODEL = "gemini-2.5-flash"
DEFAULT_TTS_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "Kore"


def _post(path: str, key: str, body: dict, timeout: int = 120) -> tuple[dict, int]:
    started = time.perf_counter()
    try:
        resp = requests.post(
            f"{API}/{path}",
            headers={"x-goog-api-key": key, "content-type": "application/json"},
            json=body,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise ProviderError(f"network error: {exc}") from exc
    latency_ms = int((time.perf_counter() - started) * 1000)
    if resp.status_code != 200:
        hint = None
        try:
            info = resp.json().get("error", {}).get("details", [])
            for item in info if isinstance(info, list) else []:
                if str(item.get("@type", "")).endswith("RetryInfo"):
                    hint = float(str(item.get("retryDelay", "")).rstrip("s") or 0) or None
        except Exception:  # noqa: BLE001
            hint = None
        raise ProviderError(
            f"Gemini {resp.status_code}: {resp.text[:400]}", status=resp.status_code, retry_after=hint
        )
    return resp.json(), latency_ms


def generate_text(
    prompt: str,
    *,
    key: str,
    model: str = DEFAULT_TEXT_MODEL,
    system: str | None = None,
    temperature: float = 0.7,
    max_output_tokens: int = 8192,
    json_mode: bool = False,
    thinking_budget: int | None = None,
    timeout: int = 120,
) -> tuple[str, dict]:
    body: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_output_tokens},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if thinking_budget is not None:
        body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": thinking_budget}

    payload, latency_ms = _post(f"models/{model}:generateContent", key, body, timeout=timeout)
    try:
        candidate = payload["candidates"][0]
        parts = candidate["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError) as exc:
        raise ProviderError(f"Gemini returned no text: {str(payload)[:300]}") from exc

    usage = payload.get("usageMetadata", {})
    meta = {
        "latency_ms": latency_ms,
        "model": model,
        "input_tokens": usage.get("promptTokenCount", 0),
        "output_tokens": usage.get("candidatesTokenCount", 0),
        "finish_reason": candidate.get("finishReason"),
        "temperature": temperature,
    }
    return text, meta


_PCM_RATE = re.compile(r"rate=(\d+)")


def _wrap_wav(pcm: bytes, rate: int, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def synthesize(
    text: str,
    *,
    key: str,
    model: str = DEFAULT_TTS_MODEL,
    voice: str = DEFAULT_VOICE,
    style: str | None = None,
    timeout: int = 180,
) -> tuple[bytes, dict]:
    """One narration line -> one WAV file."""
    # Only prepend style if it's a short instruction (not a long voice description)
    # Long descriptions (>100 chars) are voice docs, not speaking instructions
    if style and len(style) < 100:
        spoken = f"Say {style}: {text}"
    else:
        spoken = text
    body = {
        "contents": [{"role": "user", "parts": [{"text": spoken}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    payload, latency_ms = _post(f"models/{model}:generateContent", key, body, timeout=timeout)
    try:
        part = payload["candidates"][0]["content"]["parts"][0]
        inline = part["inlineData"]
        raw = base64.b64decode(inline["data"])
        mime = inline.get("mimeType", "audio/L16;rate=24000")
    except (KeyError, IndexError) as exc:
        raise ProviderError(f"Gemini TTS returned no audio: {str(payload)[:300]}") from exc

    if "wav" in mime:
        audio = raw
    else:
        rate = int(_PCM_RATE.search(mime).group(1)) if _PCM_RATE.search(mime) else 24000
        audio = _wrap_wav(raw, rate)

    meta = {
        "latency_ms": latency_ms,
        "model": model,
        "voice": voice,
        "style": style,
        "characters": len(text),
        "mime": mime,
        "bytes": len(audio),
    }
    return audio, meta


def list_models(key: str, timeout: int = 30) -> list[str]:
    resp = requests.get(f"{API}/models?pageSize=200", headers={"x-goog-api-key": key}, timeout=timeout)
    if resp.status_code != 200:
        raise ProviderError(f"Gemini {resp.status_code}: {resp.text[:300]}", status=resp.status_code)
    return [m["name"].split("/")[-1] for m in resp.json().get("models", [])]
