"""Stage 4 - music.

ACE-Step runs on a GPU, not here. This stage owns the cue list and the choice:
if a generated candidate exists at outputs/media/audio/music/<cue>.wav it is
used; otherwise the stage writes the job manifest and a clearly-labelled
placeholder pad so the mix can still be tested.
"""

from __future__ import annotations

import wave

from ..providers import placeholder
from ..proc import duration_of
from . import music_path, say, write_json

STAGE = "music"


def wav_duration(path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def run(cfg, sb: dict, log) -> dict:
    film = sb["film"]
    jobs = []
    index = {"units": {}}

    for cue in sb["music"]["cues"]:
        dest = music_path(cfg, cue["id"])
        job = {
            "id": cue["id"],
            "caption": cue["caption"],
            "duration_s": cue["duration_s"],
            "bpm": cue.get("bpm"),
            "key": cue.get("key"),
            "seed": cue.get("seed", 0),
            "instrumental": cue.get("instrumental", True),
            "model": cfg.model("music")["id"],
            "output": f"outputs/media/audio/music/{cue['id']}.wav",
            "candidates": 3,
        }
        jobs.append(job)

        if dest.exists():
            seconds = wav_duration(dest)
            log.write(
                stage=STAGE, unit=cue["id"], provider="file", model=cfg.model("music")["id"],
                status="ok", latency_ms=0, seconds=round(seconds, 2),
                outputs=[str(dest)], kind="local",
            )
            index["units"][cue["id"]] = {"path": str(dest), "duration_s": seconds, "source": "generated"}
            continue

        if cfg.strict:
            raise SystemExit(
                f"music: {dest} is missing. Run the ACE-Step job on Kaggle and drop the chosen "
                f"candidate here, or drop --strict to render with a placeholder."
            )

        say(f"  music: {cue['id']} PLACEHOLDER (no generated cue yet)")
        data = placeholder.soft_pad(cue["duration_s"])
        placeholder.write(dest, data)
        log.placeholder(STAGE, cue["id"], "soft-pad", seconds=cue["duration_s"])
        index["units"][cue["id"]] = {
            "path": str(dest), "duration_s": cue["duration_s"], "source": "placeholder",
        }

    write_json(cfg.paths.state / "kaggle" / "music_jobs.json", {"jobs": jobs})
    write_json(cfg.paths.stage_dir(STAGE) / "index.json", index)
    return index
