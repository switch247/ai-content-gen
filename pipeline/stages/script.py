"""Stage 0 - script.

Turns a plain-language brief into a draft storyboard. It never overwrites
storyboard.json: you review the draft, then promote it by hand. The model is
the assistant here, not the author.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..contract import ROOT, StoryboardError
from ..providers import gemini
from . import say, write_json


def run(cfg, brief_path: Path, out_path: Path, log) -> dict:
    key = cfg.gemini_key()
    model = cfg.model("text")["id"]
    schema = (ROOT / "schema" / "storyboard.schema.json").read_text(encoding="utf-8")
    brief = Path(brief_path).read_text(encoding="utf-8")

    prompt = f"""You are the story editor on a 60-90 second heritage short film.

Write a storyboard as JSON that validates against the schema below. Rules:
- 8 to 12 shots, 6 to 9 seconds each, picture total between 60 and 90 seconds.
- narration.text is in the film's narration language; narration.subtitle is a faithful English translation.
- narration lines must be speakable in the shot's duration: roughly 13 characters per second or less.
- every shot has a `reason` explaining why the film needs it.
- keyframe prompts describe subject, framing, light and texture; never ask for text inside the image.
- characters are declared once with a `sheet_prompt` that fixes their face and clothing.
- music cues are one or two, instrumental, with a caption describing style, instruments and texture.

Brief:
{brief}

Schema:
{schema}

Return only the JSON object."""
    text, meta = gemini.generate_text(prompt, key=key, model=model, json_mode=True, temperature=0.8)
    try:
        draft = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"script: model did not return JSON ({exc}). Raw head: {text[:200]}")

    import jsonschema

    validator = jsonschema.Draft7Validator(json.loads(schema))
    errors = sorted(validator.iter_errors(draft), key=lambda e: list(e.path))
    if errors:
        raise StoryboardError(
            "script: draft failed validation:\n  - "
            + "\n  - ".join(f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errors[:10])
        )

    write_json(Path(out_path), draft)
    log.write(
        stage="script", unit="draft", provider="gemini", model=model, status="ok",
        latency_ms=meta["latency_ms"], input_tokens=meta["input_tokens"],
        output_tokens=meta["output_tokens"], outputs=[str(out_path)], kind="model",
        cost_usd=(
            cfg.price("text_per_mtok_input")["charged_usd"] * meta["input_tokens"] / 1_000_000
            + cfg.price("text_per_mtok_output")["charged_usd"] * meta["output_tokens"] / 1_000_000
        ),
        list_usd=(
            cfg.price("text_per_mtok_input")["list_usd"] * meta["input_tokens"] / 1_000_000
            + cfg.price("text_per_mtok_output")["list_usd"] * meta["output_tokens"] / 1_000_000
        ),
    )
    say(f"  script: wrote {out_path} - review it, then copy it over storyboard.json")
    return draft
