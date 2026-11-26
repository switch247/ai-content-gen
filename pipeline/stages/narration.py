"""Stage 5 - narration, one file per shot.

One file per shot keeps re-takes cheap and makes timing trivial: the assembly
stage just places each file at its shot's start time.
"""

from __future__ import annotations

import time
import wave

from ..cache import Cache
from ..contract import timeline
from ..providers import gemini, placeholder
from ..retry import RetryExhausted, with_retries
from . import narration_path, say, write_json

STAGE = "narration"
PROMPT_VERSION = 1


def wav_duration(path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def run(cfg, sb: dict, log, only: set[str] | None = None, force: bool = False) -> dict:
    film = sb["film"]
    spec = cfg.model("tts")
    voice_default = film.get("voice") or spec.get("voice") or "Kore"
    style_default = film.get("voice_style")
    key_present = True
    try:
        key = cfg.gemini_key()
    except Exception:
        key = ""
        key_present = False
        if cfg.strict:
            raise SystemExit("narration: GEMINI_API_KEY is required with --strict")

    cache = Cache(cfg.paths.cache, STAGE)
    spans = {s.id: s for s in timeline(sb)}
    index: dict = {"model": spec["id"], "voice": voice_default, "units": {}}

    for shot in sb["shots"]:
        sid = shot["id"]
        if only and sid not in only:
            continue
        line = shot["narration"]
        text = line["text"]
        voice = line.get("voice") or voice_default
        style = line.get("style") or style_default
        key_id = cache.key(
            {"stage": STAGE, "text": text, "voice": voice, "style": style,
             "model": spec["id"], "v": PROMPT_VERSION}
        )
        dest = narration_path(cfg, sid)
        entry = None if force else cache.lookup(sid, key_id)

        if entry:
            cache.publish(entry["paths"]["line.wav"], dest)
            log.cache_hit(STAGE, sid, spec["id"], "gemini", [str(dest)], kind="model")
        elif key_present:
            say(f"  narration: {sid} ({len(text)} chars)")

            def call(text=text, voice=voice, style=style):
                return gemini.synthesize(text, key=key, model=spec["id"], voice=voice, style=style)

            try:
                audio, meta = with_retries(
                    call, attempts=4,
                    on_error=lambda attempt, exc, sid=sid: log.failure(
                        STAGE, sid, "gemini", spec["id"], str(exc), attempt
                    ),
                )
            except RetryExhausted as exc:
                if cfg.strict:
                    raise
                seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
                placeholder.write(dest, placeholder.silence(seconds))
                log.placeholder(STAGE, sid, "silent-narration-after-failure", error=str(exc.last)[:200])
                say(f"  narration: {sid} FALLBACK silence (TTS failed: {str(exc.last)[:60]})")
            else:
                cache.store(sid, key_id, {"line.wav": audio}, {"text": text, **meta})
                placeholder.write(dest, audio)
                log.write(
                    stage=STAGE, unit=sid, provider="gemini", model=spec["id"],
                    latency_ms=meta["latency_ms"], voice=voice, style=style,
                    params={"characters": meta["characters"], "voice": voice},
                    outputs=[str(dest)], kind="model",
                    cost_usd=(
                        cfg.price("tts_per_mchar")["charged_usd"] * meta["characters"] / 1_000_000
                    ),
                    list_usd=(
                        cfg.price("tts_per_mchar")["list_usd"] * meta["characters"] / 1_000_000
                    ),
                )
                time.sleep(float(cfg.render.get("tts_spacing_s", 7)))  # free tier allows 10 TTS calls per minute
        else:
            seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
            placeholder.write(dest, placeholder.silence(seconds))
            log.placeholder(STAGE, sid, "silent-narration", seconds=round(seconds, 2))
            say(f"  narration: {sid} PLACEHOLDER (no GEMINI_API_KEY)")

        duration = wav_duration(dest)
        index["units"][sid] = {
            "path": str(dest.relative_to(cfg.paths.root)),
            "duration_s": round(duration, 3),
            "shot_duration_s": shot["duration_s"],
            "overflow_s": round(max(0.0, duration - float(shot["duration_s"]) + 0.2), 3),
            "text": text,
        }

    write_json(cfg.paths.stage_dir(STAGE) / "index.json", index)
    return index
