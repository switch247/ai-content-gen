"""Stage 2 - moving shots.

Two sources are allowed, and the storyboard decides nothing about which one you
get: if a Wan 2.2 clip exists for this shot and aspect it is used, otherwise the
approved keyframe becomes a Ken Burns shot. The choice is recorded per shot in
outputs/state/shots/index.json so the edit can be audited.

Wan 2.2 runs on a borrowed GPU, so this stage only writes the job manifest. The
notebook reads it, writes clips into outputs/media/video/<aspect>/, and this
stage picks them up on the next run.
"""

from __future__ import annotations

from ..cache import Cache
from ..contract import sha_file, timeline
from ..proc import fit_clip, kenburns
from . import aspect_dir, keyframes_dir, say, shots_dir, write_json

STAGE = "shots"
TRIM_START_S = 0.25  # generated clips usually have a weak first quarter second


def run(cfg, sb: dict, log, aspects: list[str], only: set[str] | None = None, force: bool = False) -> dict:
    film = sb["film"]
    fps = int(film["fps"])
    mode = "final" if cfg.final else "draft"
    video_model = cfg.model("video")["id"]
    cache = Cache(cfg.paths.cache, STAGE)
    index: dict = {"units": {}, "primary_aspect": film.get("primary_aspect", "9:16")}
    jobs = []

    for aspect in aspects:
        width, height = cfg.size(aspect)
        for span in timeline(sb):
            shot = span.shot
            if only and shot["id"] not in only:
                continue
            unit = f"{shot['id']}:{aspect}"
            out = shots_dir(cfg, aspect) / f"{shot['id']}.mp4"
            clip = cfg.paths.media / "video" / aspect_dir(aspect) / f"{shot['id']}.mp4"
            keyframe = keyframes_dir(cfg, aspect) / f"{shot['id']}.png"

            if clip.exists():
                source = "wan-clip"
                key = cache.key(
                    {"stage": STAGE, "kind": "clip", "src": sha_file(clip), "size": (width, height),
                     "duration": shot["duration_s"], "fps": fps, "mode": mode, "trim": TRIM_START_S}
                )
            else:
                if not keyframe.exists():
                    raise SystemExit(
                        f"shots: {keyframe} is missing. Run the keyframes stage first."
                    )
                fallback = shot.get("fallback") or {}
                source = "kenburns"
                key = cache.key(
                    {"stage": STAGE, "kind": "kenburns", "img": sha_file(keyframe),
                     "size": (width, height), "duration": shot["duration_s"], "fps": fps,
                     "mode": mode, "zoom": fallback.get("zoom", 1.06),
                     "direction": fallback.get("direction", "in")}
                )

            entry = None if force else cache.lookup(unit, key)
            if entry:
                cache.publish(entry["paths"]["clip.mp4"], out)
                log.cache_hit(STAGE, unit, video_model if source == "wan-clip" else "kenburns",
                              "kaggle" if source == "wan-clip" else "ffmpeg", [str(out)], kind="local")
            else:
                if source == "wan-clip":
                    say(f"  shots: {shot['id']} {aspect} <- Wan clip")
                    fit_clip(clip, out, (width, height), float(shot["duration_s"]), fps,
                             mode=mode, trim_start=TRIM_START_S)
                else:
                    say(f"  shots: {shot['id']} {aspect} <- Ken Burns")
                    fallback = shot.get("fallback") or {}
                    kenburns(keyframe, out, (width, height), float(shot["duration_s"]), fps,
                             zoom=float(fallback.get("zoom", 1.06)),
                             direction=str(fallback.get("direction", "in")), mode=mode)
                cache.store(unit, key, {"clip.mp4": out.read_bytes()},
                            {"source": source, "duration_s": shot["duration_s"]})
                log.write(
                    stage=STAGE, unit=unit,
                    provider="kaggle" if source == "wan-clip" else "ffmpeg",
                    model=video_model if source == "wan-clip" else "kenburns",
                    status="ok", latency_ms=0, outputs=[str(out)], kind="local",
                    source=source,
                )

            index["units"][unit] = {
                "path": str(out.relative_to(cfg.paths.root)),
                "source": source,
                "duration_s": shot["duration_s"],
                "size": [width, height],
            }

            motion = shot.get("motion") or {}
            if aspect == film.get("primary_aspect", "9:16") and motion.get("enabled", True):
                jobs.append(
                    {
                        "shot": shot["id"],
                        "aspect": aspect,
                        "keyframe": str(keyframe.relative_to(cfg.paths.root)).replace("\\", "/"),
                        "prompt": motion.get("prompt") or "gentle natural movement, camera static",
                        "seed": motion.get("seed", 0),
                        "frames": int(cfg.model("video")["frames"]),
                        "fps": int(cfg.model("video")["fps"]),
                        "size": list(cfg.model("video")["final_size"]),
                        "attempts": motion.get("attempts", 2),
                        "model": motion.get("model") or video_model,
                        "output": f"outputs/media/video/{aspect_dir(aspect)}/{shot['id']}.mp4",
                    }
                )

    write_json(cfg.paths.state / "kaggle" / "video_jobs.json",
               {"note": "Run the Wan job on Kaggle (see kaggle/README.md), then re-run `python run.py stage shots`.",
                "jobs": jobs})
    write_json(cfg.paths.stage_dir(STAGE) / "index.json", index)
    return index
