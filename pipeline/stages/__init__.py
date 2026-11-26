"""Shared stage helpers."""

from __future__ import annotations

import json
from pathlib import Path

from .. import config as configmod


def aspect_dir(aspect: str) -> str:
    return configmod.ASPECT_DIR[aspect]


def say(message: str) -> None:
    print(message, flush=True)


def write_json(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def refs_dir(cfg) -> Path:
    return cfg.paths.media_dir("refs")


def keyframes_dir(cfg, aspect: str) -> Path:
    return cfg.paths.media_dir("keyframes", aspect_dir(aspect))


def shots_dir(cfg, aspect: str) -> Path:
    return cfg.paths.media_dir("shots", aspect_dir(aspect))


def narration_path(cfg, shot_id: str) -> Path:
    return cfg.paths.media_dir("audio", "narration") / f"{shot_id}.wav"


def music_path(cfg, cue_id: str) -> Path:
    return cfg.paths.media_dir("audio", "music") / f"{cue_id}.wav"


def film_path(cfg, slug: str, aspect: str) -> Path:
    return cfg.paths.media_dir("film") / f"{slug}-{aspect_dir(aspect)}.mp4"
