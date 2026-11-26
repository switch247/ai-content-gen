"""Placeholders so a clean clone always renders, even before keys and GPUs exist.

Every placeholder is logged with status="placeholder" in runs.jsonl, so a draft
film can never be mistaken for a finished one.
"""

from __future__ import annotations

import io
import math
import struct
import wave
from pathlib import Path


def silence(seconds: float, rate: int = 24000, channels: int = 1) -> bytes:
    frames = max(1, int(round(seconds * rate)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames * channels)
    return buf.getvalue()


def soft_pad(seconds: float, rate: int = 48000, root_hz: float = 146.83) -> bytes:
    """A very quiet two-note pad, only used when no music has been generated yet.

    It exists so the ducking and loudness chain can be tested end to end; it is
    not a score and the run log marks it as a placeholder.
    """
    frames = max(1, int(round(seconds * rate)))
    samples = bytearray()
    for i in range(frames):
        t = i / rate
        # slow swell, two sine partials a fifth apart, well below speech level
        env = 0.02 * (0.6 + 0.4 * math.sin(2 * math.pi * t / 12.0))
        value = env * (math.sin(2 * math.pi * root_hz * t) + 0.5 * math.sin(2 * math.pi * root_hz * 1.5 * t))
        samples += struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(samples))
    return buf.getvalue()


def estimate_speech_s(text: str, chars_per_second: float = 13.0) -> float:
    return max(1.2, len(text) / chars_per_second)


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path
