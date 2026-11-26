"""The storyboard contract: load, validate, lay out a timeline.

`storyboard.json` is the only state the stages share. This module is the only
place that knows how to read it, so a schema change is a one-file change.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "storyboard.schema.json"


class StoryboardError(ValueError):
    pass


@dataclass
class ShotSpan:
    shot: dict
    index: int
    start_s: float
    end_s: float

    @property
    def id(self) -> str:
        return self.shot["id"]

    @property
    def duration_s(self) -> float:
        return float(self.shot["duration_s"])


def canonical(payload) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha(payload, length: int = 16) -> str:
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()[:length]


def sha_file(path: Path, length: int = 16) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:length]


def load(path: Path | None = None, validate: bool = True) -> dict:
    path = path or (ROOT / "storyboard.json")
    if not path.exists():
        raise StoryboardError(f"storyboard not found: {path}")
    try:
        sb = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StoryboardError(f"{path.name} is not valid JSON: {exc}") from exc

    if validate:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        try:
            import jsonschema
        except ImportError as exc:  # pragma: no cover
            raise StoryboardError("jsonschema is required: pip install -r requirements.txt") from exc
        validator = jsonschema.Draft7Validator(schema)
        errors = sorted(validator.iter_errors(sb), key=lambda e: list(e.path))
        if errors:
            lines = ["storyboard.json does not match schema/storyboard.schema.json:"]
            for err in errors[:12]:
                where = "/".join(str(p) for p in err.path) or "<root>"
                lines.append(f"  - {where}: {err.message}")
            if len(errors) > 12:
                lines.append(f"  ... and {len(errors) - 12} more")
            raise StoryboardError("\n".join(lines))

    warnings = check_semantics(sb)
    for warning in warnings:
        print(f"warning: {warning}")
    return sb


def timeline(sb: dict) -> list[ShotSpan]:
    spans: list[ShotSpan] = []
    t = 0.0
    for i, shot in enumerate(sb["shots"]):
        d = float(shot["duration_s"])
        spans.append(ShotSpan(shot=shot, index=i, start_s=t, end_s=t + d))
        t += d
    return spans


def total_duration(sb: dict) -> float:
    return sum(float(s["duration_s"]) for s in sb["shots"]) + float(sb["film"]["end_card"]["duration_s"])


def film_duration(sb: dict) -> float:
    return sum(float(s["duration_s"]) for s in sb["shots"])


def check_semantics(sb: dict) -> list[str]:
    warnings: list[str] = []
    errors: list[str] = []

    shot_ids = [s["id"] for s in sb["shots"]]
    if len(set(shot_ids)) != len(shot_ids):
        errors.append("shot ids must be unique")

    char_ids = {c["id"] for c in sb["characters"]}
    for shot in sb["shots"]:
        for ref in shot.get("keyframe", {}).get("characters", []):
            if ref not in char_ids:
                errors.append(f"{shot['id']}: unknown character reference '{ref}'")

    aspects = sb["film"].get("aspects", ["9:16", "16:9"])
    primary = sb["film"].get("primary_aspect", "9:16")
    if primary not in aspects:
        errors.append(f"primary_aspect {primary} is not in aspects {aspects}")

    dur = film_duration(sb)
    if dur < 60:
        warnings.append(f"picture is {dur:.1f}s before the end card; the brief asks for 60-90s")
    if dur > 90:
        warnings.append(f"picture is {dur:.1f}s; the brief asks for 60-90s")
    if total_duration(sb) > 90:
        warnings.append(f"total with end card is {total_duration(sb):.1f}s, above 90s")

    cue_end = max((c["end_s"] for c in sb["music"]["cues"]), default=0)
    if cue_end > total_duration(sb) + 0.5:
        warnings.append(f"music cue runs to {cue_end:.1f}s but the film ends at {total_duration(sb):.1f}s")
    if cue_end < total_duration(sb) - 1:
        warnings.append(f"music stops at {cue_end:.1f}s, {total_duration(sb) - cue_end:.1f}s early")

    for shot in sb["shots"]:
        text = shot["narration"]["text"]
        available = float(shot["duration_s"]) - 0.3
        # ~14 characters per second is a rough floor for a calm narration in most languages
        if len(text) / 14.0 > available:
            warnings.append(
                f"{shot['id']}: narration is {len(text)} chars in a {shot['duration_s']}s shot; it may not fit"
            )
        subtitle = shot["narration"].get("subtitle", "")
        if len(subtitle) > 95:
            warnings.append(f"{shot['id']}: subtitle is {len(subtitle)} chars, more than two comfortable lines")

    if errors:
        raise StoryboardError("storyboard.json is inconsistent:\n  - " + "\n  - ".join(errors))
    return warnings


def missing_placeholder(sb: dict) -> list[str]:
    """Return paths of fields still marked [PLACEHOLDER]."""
    hits: list[str] = []

    def walk(node, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k.startswith("_"):
                    continue
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, str) and "[PLACEHOLDER]" in node:
            hits.append(path)

    walk(sb, "")
    return hits


def save(sb: dict, path: Path) -> None:
    """Save storyboard to JSON file."""
    path.write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
