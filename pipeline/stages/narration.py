"""Stage 5 - narration, one file per shot.

One file per shot keeps re-takes cheap and makes timing trivial: the assembly
stage just places each file at its shot's start time.

Two providers, chosen with `--tts` or `TTS_PROVIDER`:

* `edge` (default) - free, no key, no documented quota. Drafts, tests, the radio
  cut, and anything the text may still change after.
* `gemini` - better prosody, but the free tier allows 10 requests per day per
  model. Only for a locked final cut, and only after the text is approved.

A failed line falls back to silence of the estimated length and is logged as a
placeholder, so a draft always renders. `--strict` turns that into a hard error.
"""

from __future__ import annotations

import json
import time
import wave

from .. import config as configmod
from ..cache import Cache
from ..contract import timeline
from ..providers import edge, gemini, placeholder
from ..retry import RetryExhausted, with_retries
from . import narration_path, say, write_json

STAGE = "narration"
PROMPT_VERSION = 2
PROVIDERS = ("edge", "gemini")


def wav_duration(path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def provider_spec(cfg, provider: str, film: dict) -> tuple[dict, str]:
    """Return (model spec, default voice) for the chosen provider."""
    if provider == "gemini":
        spec = cfg.model("tts")
        voice = film.get("voice") or spec.get("voice") or "Kore"
    elif provider == "edge":
        spec = cfg.model("tts_edge")
        voice = film.get("voice_edge") or spec.get("voice") or edge.DEFAULT_VOICE
    else:
        raise SystemExit(f"unknown TTS provider {provider!r}; choose {', '.join(PROVIDERS)}")
    return spec, voice


def run(
    cfg,
    sb: dict,
    log,
    only: set[str] | None = None,
    force: bool = False,
    provider: str | None = None,
) -> dict:
    film = sb["film"]
    provider = provider or configmod.env("TTS_PROVIDER") or "edge"
    spec, voice_default = provider_spec(cfg, provider, film)
    style_default = film.get("voice_style")

    key = ""
    if provider == "gemini":
        try:
            key = cfg.gemini_key()
        except Exception:  # noqa: BLE001
            if cfg.strict:
                raise SystemExit("narration: GEMINI_API_KEY is required with --strict")
    elif not edge.available():
        if cfg.strict:
            raise SystemExit("narration: edge-tts is not installed (pip install edge-tts)")
        say("  narration: edge-tts is not installed - falling back to silence")

    cache = Cache(cfg.paths.cache, STAGE)
    spans = {s.id: s for s in timeline(sb)}
    index_path = cfg.paths.stage_dir(STAGE) / "index.json"
    index: dict = {"provider": provider, "model": spec["id"], "voice": voice_default, "units": {}}
    # A partial run (--only) must not erase the lines it did not touch, or the
    # radio cut and the timing table lose their measurements.
    if index_path.exists() and only:
        try:
            previous = json.loads(index_path.read_text(encoding="utf-8"))
            index["units"] = {
                sid: unit for sid, unit in previous.get("units", {}).items()
                if sid not in only
            }
        except json.JSONDecodeError:
            pass

    for shot in sb["shots"]:
        sid = shot["id"]
        if only and sid not in only:
            continue
        line = shot["narration"]
        text = line["text"]
        style = line.get("style") or style_default
        # Per-line overrides are provider-specific: only honour a Gemini voice
        # name when Gemini is the provider.
        voice = (line.get("voice") or voice_default) if provider == "gemini" else voice_default

        key_id = cache.key(
            {
                "stage": STAGE,
                "provider": provider,
                "text": text,
                "voice": voice,
                "style": style,
                "rate": spec.get("rate"),
                "pitch": spec.get("pitch"),
                "model": spec["id"],
                "v": PROMPT_VERSION,
            }
        )
        dest = narration_path(cfg, sid)
        entry = None if force else cache.lookup(sid, key_id)

        if entry:
            cache.publish(entry["paths"]["line.wav"], dest)
            log.cache_hit(STAGE, sid, spec["id"], provider, [str(dest)], kind="model")
        elif provider == "gemini" and not key:
            seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
            placeholder.write(dest, placeholder.silence(seconds))
            log.placeholder(STAGE, sid, "silent-narration", seconds=round(seconds, 2))
            say(f"  narration: {sid} PLACEHOLDER (no GEMINI_API_KEY)")
        elif provider == "edge" and not edge.available():
            seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
            placeholder.write(dest, placeholder.silence(seconds))
            log.placeholder(STAGE, sid, "silent-narration-no-edge", seconds=round(seconds, 2))
        else:
            say(f"  narration: {sid} {provider} ({len(text)} chars)")

            def call(text=text, voice=voice, style=style, sid=sid):
                if provider == "gemini":
                    return gemini.synthesize(text, key=key, model=spec["id"], voice=voice, style=style)
                return edge.synthesize(
                    text,
                    voice=voice,
                    rate=str(spec.get("rate", edge.DEFAULT_RATE)),
                    pitch=str(spec.get("pitch", edge.DEFAULT_PITCH)),
                    volume=str(spec.get("volume", edge.DEFAULT_VOLUME)),
                    log=None,
                    stage=STAGE,
                    unit=sid,
                    attempts=1,
                )

            try:
                audio, meta = with_retries(
                    call,
                    attempts=4 if provider == "edge" else 4,
                    base_delay=2.0 if provider == "edge" else 2.0,
                    on_error=lambda attempt, exc, sid=sid: log.failure(
                        STAGE, sid, provider, spec["id"], str(exc), attempt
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
                charged = 0.0
                listed = 0.0
                if provider == "gemini":
                    charged = cfg.price("tts_per_mchar")["charged_usd"] * meta["characters"] / 1_000_000
                    listed = cfg.price("tts_per_mchar")["list_usd"] * meta["characters"] / 1_000_000
                log.write(
                    stage=STAGE, unit=sid, provider=provider, model=spec["id"],
                    latency_ms=meta["latency_ms"], voice=voice, style=style,
                    params={"characters": meta["characters"], "voice": voice},
                    outputs=[str(dest)], kind="model",
                    cost_usd=charged, list_usd=listed,
                    licence_note=(
                        "unofficial edge read-aloud client; no commercial grant"
                        if provider == "edge" else None
                    ),
                )
                spacing = (
                    float(cfg.render.get("tts_spacing_s", 7))
                    if provider == "gemini"
                    else float(cfg.render.get("edge_spacing_s", 1))
                )
                time.sleep(spacing)

        duration = wav_duration(dest)
        index["units"][sid] = {
            "path": str(dest.relative_to(cfg.paths.root)),
            "provider": provider,
            "duration_s": round(duration, 3),
            "shot_duration_s": shot["duration_s"],
            "overflow_s": round(max(0.0, duration - float(shot["duration_s"]) + 0.2), 3),
            "text": text,
        }

    write_json(cfg.paths.stage_dir(STAGE) / "index.json", index)
    return index
