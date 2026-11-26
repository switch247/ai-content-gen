"""edge-tts: the free narration path for drafts and tests.

`edge-tts` is an unofficial client for Microsoft's Edge read-aloud service. It
has no key and no documented daily quota, which makes it the right choice for
drafts and for the radio cut, where the text may change after every listen.

It returns MP3, so this adapter transcodes to 24 kHz mono WAV with ffmpeg and
hands the rest of the pipeline the same `(bytes, meta)` shape as every other
provider. The transcoding ffmpeg call is timed and logged like any other.

Licence note: there is no commercial-use grant for this output. It is logged as
`provider: "edge"` and disclosed in ETHICS.md and COSTS.md.
"""

from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path

from . import ProviderError

DEFAULT_VOICE = "am-ET-MekdesNeural"
DEFAULT_RATE = "-8%"
DEFAULT_PITCH = "-2Hz"
DEFAULT_VOLUME = "+0%"
SAMPLE_RATE = 24000

# The service occasionally closes the stream without sending audio, even for a
# line it synthesised successfully a moment earlier. It is transient, so a short
# repeat is enough; retries only resend, they do not slow down.
TRANSIENT_ATTEMPTS = 4


def available() -> bool:
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return False
    return True


async def _collect(text: str, voice: str, rate: str, pitch: str, volume: str) -> bytes:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume)
    chunks = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks += chunk["data"]
    return bytes(chunks)


def synthesize(
    text: str,
    *,
    voice: str = DEFAULT_VOICE,
    rate: str = DEFAULT_RATE,
    pitch: str = DEFAULT_PITCH,
    volume: str = DEFAULT_VOLUME,
    timeout: int = 120,
    log=None,
    stage: str = "narration",
    unit: str | None = None,
    attempts: int = TRANSIENT_ATTEMPTS,
) -> tuple[bytes, dict]:
    """One narration line -> one 24 kHz mono WAV, as bytes.

    Retries inside this function because the failure is a dropped stream, not a
    quota: a resend a moment later usually works. Each failed resend is logged
    as an error row with its attempt number.
    """
    started = time.perf_counter()
    last: Exception | None = None
    mp3 = b""
    for attempt in range(1, attempts + 1):
        try:
            mp3 = asyncio.run(asyncio.wait_for(_collect(text, voice, rate, pitch, volume), timeout=timeout))
            if mp3:
                break
            last = ProviderError("edge-tts returned no audio (empty stream)")
        except asyncio.TimeoutError as exc:
            last = ProviderError(f"edge-tts timed out after {timeout}s")
            last.retry_after = None
            raise last from exc
        except Exception as exc:  # noqa: BLE001 - edge-tts raises several undocumented types
            last = ProviderError(f"edge-tts failed: {exc}")
        if log is not None and attempt < attempts:
            log.failure(stage, unit or "edge", "edge", "edge-tts", str(last), attempt)
        if attempt < attempts:
            time.sleep(0.75 * attempt)

    if not mp3:
        raise last if last else ProviderError("edge-tts returned no audio")

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "line.mp3"
        dst = Path(tmp) / "line.wav"
        src.write_bytes(mp3)
        # Imported here so this module stays usable without the pipeline package.
        from .. import proc

        proc.run(
            ["-i", str(src), "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
            timeout=60,
            label=f"tts-transcode:{unit or 'edge'}",
            log=log,
            stage=stage,
            unit=None,  # the provider row below is the meaningful one; this is the transcode
        )
        audio = dst.read_bytes()

    latency_ms = int((time.perf_counter() - started) * 1000)
    meta = {
        "latency_ms": latency_ms,
        "model": "edge-tts",
        "voice": voice,
        "rate": rate,
        "pitch": pitch,
        "volume": volume,
        "characters": len(text),
        "mime": "audio/wav",
        "bytes": len(audio),
        "source_mime": "audio/mpeg",
    }
    return audio, meta


def list_voices(prefix: str = "am-ET") -> list[str]:
    async def _run() -> list[str]:
        import edge_tts

        voices = await edge_tts.list_voices()
        return sorted(v["ShortName"] for v in voices if v["ShortName"].startswith(prefix))

    return asyncio.run(_run())
