"""Stage 5 - narration, one file per shot.

One file per shot keeps re-takes cheap and makes timing trivial: the assembly
stage just places each file at its shot's start time.

Providers (chosen with `--tts` or `TTS_PROVIDER`):

* `gemini` (default) - better prosody, but free tier allows 10 requests/day/model.
  Falls back to `edge` on rate limit (429) or quota exhaustion.
* `edge` - free, no key, no documented quota. Drafts, tests, radio cut.

A failed line falls back to silence of estimated length, logged as placeholder.
`--strict` turns that into a hard error.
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
PROVIDERS = ("gemini", "edge")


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


def is_rate_limit_error(exc: Exception) -> bool:
    """Check if exception is a rate limit (429) error."""
    msg = str(exc).lower()
    return "429" in msg or "quota" in msg or "rate limit" in msg


def run(
    cfg,
    sb: dict,
    log,
    only: set[str] | None = None,
    force: bool = False,
    provider: str | None = None,
) -> dict:
    film = sb["film"]
    # Default to gemini, fallback order: gemini -> edge
    provider = provider or configmod.env("TTS_PROVIDER") or "gemini"
    fallback_provider = cfg.raw.get("models", {}).get("tts_fallback", "edge")
    spec, voice_default = provider_spec(cfg, provider, film)
    fallback_spec, _ = provider_spec(cfg, fallback_provider, film)
    # voice_style is a voice description for TTS engine docs, not text to speak
    # Only use shot-level style if explicitly provided in shot.narration.style
    style_default = None

    key = ""
    if provider == "gemini":
        try:
            key = cfg.gemini_key()
        except Exception:  # noqa: BLE001
            if cfg.strict:
                raise SystemExit("narration: GEMINI_API_KEY is required with --strict")
            provider = fallback_provider
            spec, voice_default = provider_spec(cfg, provider, film)
            say(f"  narration: no GEMINI_API_KEY, falling back to {provider}")
    elif provider == "edge" and not edge.available():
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
            # No key, try fallback
            provider = fallback_provider
            spec, voice_default = provider_spec(cfg, provider, film)
            voice = (line.get("voice") or voice_default) if provider == "gemini" else voice_default
            say(f"  narration: {sid} falling back to {provider}")
        elif provider == "edge" and not edge.available():
            if cfg.strict:
                raise SystemExit("narration: edge-tts is not installed (pip install edge-tts)")
            seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
            placeholder.write(dest, placeholder.silence(seconds))
            log.placeholder(STAGE, sid, "silent-narration-no-edge", seconds=round(seconds, 2))
            continue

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
                attempts=4,
                base_delay=2.0,
                on_error=lambda attempt, exc, sid=sid: log.failure(
                    STAGE, sid, provider, spec["id"], str(exc), attempt
                ),
            )
        except RetryExhausted as exc:
            # Check if it's a rate limit error and we can fallback
            last_exc = exc.last
            if provider == "gemini" and is_rate_limit_error(last_exc) and fallback_provider != "gemini":
                say(f"  narration: {sid} rate limited on {spec['id']}, falling back to {fallback_provider}")
                provider = fallback_provider
                spec = fallback_spec
                # Use appropriate voice for fallback provider
                if fallback_provider == "gemini":
                    voice = (line.get("voice") or voice_default)
                else:
                    voice = film.get("voice_edge") or spec.get("voice") or edge.DEFAULT_VOICE
                # Retry with fallback provider
                try:
                    audio, meta = with_retries(
                        call,
                        attempts=4,
                        base_delay=2.0,
                        on_error=lambda attempt, exc, sid=sid: log.failure(
                            STAGE, sid, provider, spec["id"], str(exc), attempt
                        ),
                    )
                except RetryExhausted as exc2:
                    if cfg.strict:
                        raise
                    seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
                    placeholder.write(dest, placeholder.silence(seconds))
                    log.placeholder(STAGE, sid, "silent-narration-after-fallback", error=str(exc2.last)[:200])
                    say(f"  narration: {sid} FALLBACK silence (fallback also failed: {str(exc2.last)[:60]})")
                else:
                    cache.store(sid, key_id, {"line.wav": audio}, {"text": text, **meta})
                    placeholder.write(dest, audio)
            else:
                if cfg.strict:
                    raise
                seconds = min(spans[sid].duration_s - 0.1, placeholder.estimate_speech_s(text))
                placeholder.write(dest, placeholder.silence(seconds))
                log.placeholder(STAGE, sid, "silent-narration-after-failure", error=str(last_exc)[:200])
                say(f"  narration: {sid} FALLBACK silence (TTS failed: {str(last_exc)[:60]})")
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
