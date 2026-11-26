"""Stage: adjust-timing — automatic shot duration adjustment after narration.

Runs after narration generation. Reads actual narration durations and adjusts
shot durations to fit (with a small buffer). Writes an adjusted storyboard
(storyboard.adjusted.json) for review and uses adjusted durations for the
rest of the pipeline run.

This is fully automatic (no interactive mode). Buffer of 0.3s added.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..contract import timeline
from . import say, write_json

STAGE = "adjust-timing"
BUFFER_S = 0.3


def run(cfg, sb: dict, log) -> dict:
    """Adjust shot durations to fit actual narration lengths."""
    # Load narration index
    narration_index_path = cfg.paths.state / "narration" / "index.json"
    if not narration_index_path.exists():
        say(f"  {STAGE}: no narration index found, skipping adjustment")
        return sb

    try:
        narration_index = json.loads(narration_index_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        say(f"  {STAGE}: failed to parse narration index, skipping")
        return sb

    units = narration_index.get("units", {})
    spans = timeline(sb)
    adjustments = []

    for span in spans:
        shot_id = span.id
        unit = units.get(shot_id, {})
        narration_dur = unit.get("duration_s")
        if narration_dur is None:
            continue

        current_slot = span.duration_s
        suggested = round(max(narration_dur + BUFFER_S, 2.0), 1)  # enforce schema min 2s
        overflow = narration_dur - current_slot

        if suggested != current_slot:
            adjustments.append({
                "shot_id": shot_id,
                "current_slot": round(current_slot, 1),
                "narration_dur": round(narration_dur, 1),
                "suggested_slot": round(suggested, 1),
                "overflow": round(overflow, 1),
            })

    # Apply adjustments to storyboard
    for adj in adjustments:
        for shot in sb["shots"]:
            if shot["id"] == adj["shot_id"]:
                shot["duration_s"] = adj["suggested_slot"]
                break

    # Also update music cue duration to match adjusted picture duration
    picture_duration = sum(shot["duration_s"] for shot in sb["shots"])
    for cue in sb["music"]["cues"]:
        if cue["duration_s"] > picture_duration:
            old_dur = cue["duration_s"]
            cue["duration_s"] = round(picture_duration, 1)
            cue["end_s"] = round(picture_duration, 1)
            say(f"  {STAGE}: updated music cue '{cue['id']}' duration {old_dur}s -> {cue['duration_s']}s")

    # Update original storyboard.json with adjusted durations (including music)
    original_path = cfg.paths.root / "storyboard.json"
    write_json(original_path, sb)
    say(f"  {STAGE}: updated storyboard.json with adjusted durations")

    if not adjustments:
        say(f"  {STAGE}: all shots fit narration, no adjustments needed")
        return sb

    # Log adjustments
    for adj in adjustments:
        log.write(
            stage=STAGE, unit=adj["shot_id"], provider="pipeline", model="adjust-timing",
            status="ok", latency_ms=0, kind="local",
            params=adj,
        )

    say(f"  {STAGE}: adjusted {len(adjustments)} shot(s)")
    for adj in adjustments:
        say(f"    {adj['shot_id']}: {adj['current_slot']}s -> {adj['suggested_slot']}s "
            f"(narration {adj['narration_dur']}s, overflow was {adj['overflow']}s)")

    return sb