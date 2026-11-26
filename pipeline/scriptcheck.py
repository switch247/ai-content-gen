"""`python run.py check-script` - a machine check on Amharic narration.

The author does not edit the Amharic by hand, so the pipeline checks it instead:

1. Back-translates every line with a Gemini **text** model (a different, much
   larger free quota than TTS) and prints it next to the intended English.
2. Measures every line against its slot, using the measured WAV duration when
   narration exists and a characters-per-second estimate when it does not.

This is not a substitute for a native ear. It catches gross drift, dropped
clauses and lines that will not fit, before a TTS call is spent.
"""

from __future__ import annotations

import difflib
import json
import re
import time

from . import config as configmod
from .contract import timeline
from .providers import gemini
from .retry import with_retries
from .stages import write_json

STAGE = "check-script"
CACHE_NAME = "translations.json"
CACHE_VERSION = 2
EST_CHARS_PER_S = 10.5
DRIFT_FAIL = 0.35  # below this word-sequence similarity, treat the line as drifted
DRIFT_WARN = 0.55


def _norm(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower()).split()


def similarity(back: str, intended: str) -> float:
    a, b = _norm(back), _norm(intended)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _cache_path(cfg):
    return cfg.paths.stage_dir(STAGE) / CACHE_NAME


def _load_cache(cfg) -> dict:
    path = _cache_path(cfg)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _measured(cfg, sb: dict) -> dict[str, float]:
    path = cfg.paths.state / "narration" / "index.json"
    if not path.exists():
        return {}
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    out = {}
    for shot in sb["shots"]:
        unit = index.get("units", {}).get(shot["id"], {})
        if unit.get("text") == shot["narration"]["text"]:
            out[shot["id"]] = float(unit.get("duration_s") or 0)
    return out


def _backtranslate(
    cfg, log, text: str, cache: dict, sid: str = "", force: bool = False
) -> tuple[str, str]:
    """Return (english, source) where source is 'cache' or 'gemini'."""
    cached = cache.get(text)
    if not force and isinstance(cached, dict) and cached.get("v") == CACHE_VERSION:
        return cached["english"], "cache"

    key = cfg.gemini_key()
    model = cfg.model("text")["id"]
    prompt = (
        "Translate this Amharic sentence into plain English. Keep the order of ideas "
        "and the literal meaning; do not improve or poeticise it. Reply with the "
        f"translation only, no quotation marks.\n\n{text}"
    )
    started = time.perf_counter()
    english, meta = with_retries(
        lambda: gemini.generate_text(
            prompt,
            key=key,
            model=model,
            temperature=0.0,
            max_output_tokens=1024,
            thinking_budget=0,
        ),
        attempts=4,
        base_delay=2.0,
        on_error=lambda attempt, exc, sid=sid: log.failure(
            STAGE, sid or text[:24], "gemini", model, str(exc), attempt
        ),
    )
    elapsed = int((time.perf_counter() - started) * 1000)
    english = english.strip().strip('"').strip()
    cache[text] = {
        "english": english,
        "model": model,
        "v": CACHE_VERSION,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    log.write(
        stage=STAGE, unit=sid or text[:24], provider="gemini", model=model,
        latency_ms=meta.get("latency_ms", elapsed), kind="model",
        params={"characters": len(text), "output_tokens": meta.get("output_tokens", 0)},
    )
    return english, "gemini"


def run(cfg, sb: dict, log, use_llm: bool = True, force: bool = False) -> int:
    film = sb["film"]
    measured = _measured(cfg, sb)
    cache = _load_cache(cfg)
    spans = timeline(sb)
    failures = 0
    use_llm = use_llm and bool(configmod.env("GEMINI_API_KEY"))

    print(f"\n{film['title']}  script check ({film['narration_language_label']})\n")
    header = f"{'id':<5}{'chars':>6}{'est':>6}{'spoken':>8}{'slot':>6}{'fit':>6}  {'drift':>6}  verdict"
    print(header)
    print("-" * len(header))

    for span in spans:
        line = span.shot["narration"]
        text = line["text"]
        subtitle = line.get("subtitle", "")
        estimate = len(text) / EST_CHARS_PER_S
        spoken = measured.get(span.id, estimate)
        fit = span.duration_s - spoken

        if use_llm and subtitle:
            try:
                back, source = _backtranslate(cfg, log, text, cache, sid=span.id, force=force)
            except Exception as exc:  # noqa: BLE001 - the check must never kill a run
                back, source = f"(translation failed: {str(exc)[:80]})", "error"
                print(f"warning: {span.id}: back-translation failed: {str(exc)[:120]}")
            ratio = similarity(back, subtitle) if source != "error" else 0.0
        else:
            back, source, ratio = "", "skipped", 1.0

        verdict = "ok"
        if fit < 0.3:
            verdict = "TOO LONG"
            failures += 1
        if ratio < DRIFT_FAIL:
            verdict = "DRIFT" if verdict == "ok" else verdict + " / DRIFT"
            failures += 1
        elif ratio < DRIFT_WARN and verdict == "ok":
            verdict = "check"

        fit_s = f"{fit:+.2f}s" if fit >= 0 else f"{fit:.2f}s"
        print(f"{span.id:<5}{len(text):>6}{estimate:>5.1f}s{spoken:>7.2f}s{span.duration_s:>5.1f}s"
              f"{fit_s:>6}  {ratio:>6.2f}  {verdict}")
        print(f"      am   {text}")
        print(f"      sub  {subtitle}")
        if back:
            print(f"      back {back}  ({source}, {ratio:.2f})")
        print()

    write_json(_cache_path(cfg), cache)

    if failures:
        print(f"{failures} line(s) need attention. A drift flag is a machine guess, not a verdict: "
              "read the back-translation before changing the Amharic.")
        return 1
    print("all lines fit their slots and back-translate close to the intended subtitle.")
    if not use_llm:
        print("note: LLM back-translation was skipped, so only timing was checked")
    return 0
