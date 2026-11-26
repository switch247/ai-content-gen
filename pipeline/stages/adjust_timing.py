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
        suggested = max(current_slot, narration_dur + BUFFER_S)
        overflow = narration_dur - current_slot

        if suggested != current_slot:
            adjustments.append({
                "shot_id": shot_id,
                "current_slot": round(current_slot, 1),
                "narration_dur": round(narration_dur, 1),
                "suggested_slot": round(suggested, 1),
                "overflow": round(overflow, 1),
            })

    if not adjustments:
        say(f"  {STAGE}: all shots fit narration, no adjustments needed")
        return sb

    # Apply adjustments to storyboard
    for adj in adjustments:
        for shot in sb["shots"]:
            if shot["id"] == adj["shot_id"]:
                shot["duration_s"] = adj["suggested_slot"]
                break

    # Write adjusted storyboard for review
    adjusted_path = cfg.paths.root / "storyboard.adjusted.json"
    write_json(adjusted_path, sb)
    say(f"  {STAGE}: wrote adjusted storyboard to {adjusted_path.relative_to(cfg.paths.root)}")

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