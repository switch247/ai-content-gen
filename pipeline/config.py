"""Configuration, paths and credentials.

Nothing here prints a secret. `mask()` exists so `doctor` can prove a key is
present without leaking it.
"""

from __future__ import annotations

import json
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ASPECT_DIR = {"9:16": "9x16", "16:9": "16x9"}


class MissingCredential(RuntimeError):
    pass


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is a convenience, not a requirement
        return
    load_dotenv(ROOT / ".env", override=False)


def mask(value: str | None) -> str:
    if not value:
        return "MISSING"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]} (len {len(value)})"


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    if value is not None and value.strip() == "":
        return default
    return value


def require(name: str) -> str:
    value = env(name)
    if not value:
        raise MissingCredential(
            f"{name} is not set. Copy .env.example to .env and fill it in, or export it in your shell."
        )
    return value


@dataclass
class Paths:
    root: Path = ROOT
    outputs: Path = field(default_factory=lambda: ROOT / "outputs")
    media: Path = field(default_factory=lambda: ROOT / "outputs" / "media")
    state: Path = field(default_factory=lambda: ROOT / "outputs" / "state")
    cache: Path = field(default_factory=lambda: ROOT / "outputs" / ".cache")
    storyboard: Path = field(default_factory=lambda: ROOT / "storyboard.json")
    runs: Path = field(default_factory=lambda: ROOT / "runs.jsonl")

    def ensure(self) -> None:
        for p in (self.outputs, self.media, self.state, self.cache):
            p.mkdir(parents=True, exist_ok=True)

    def stage_dir(self, stage: str) -> Path:
        d = self.state / stage
        d.mkdir(parents=True, exist_ok=True)
        return d

    def media_dir(self, *parts: str) -> Path:
        d = self.media.joinpath(*parts)
        d.mkdir(parents=True, exist_ok=True)
        return d


@dataclass
class Config:
    raw: dict
    paths: Paths = field(default_factory=Paths)
    final: bool = False
    strict: bool = False

    # ---- model settings -------------------------------------------------
    def model(self, kind: str) -> dict:
        spec = dict(self.raw["models"][kind])
        override = spec.get("env_override")
        if override and env(override):
            spec["id"] = env(override)
        return spec

    def price(self, key: str) -> dict:
        return self.raw["prices"][key]

    # ---- render settings ------------------------------------------------
    @property
    def fps(self) -> int:
        return int(self.raw["render"].get("fps", 24))

    def size(self, aspect: str) -> tuple[int, int]:
        mode = "final" if self.final else "draft"
        w, h = self.raw["render"]["aspects"][aspect][mode]
        return int(w), int(h)

    def keyframe_size(self, aspect: str) -> tuple[int, int]:
        mode = "final" if self.final else "draft"
        w, h = self.raw["render"]["keyframe_size"][aspect][mode]
        return int(w), int(h)

    def subtitle_font(self) -> str:
        fonts = self.raw["render"]["subtitle_font"]
        return fonts.get(platform.system().lower(), fonts.get("linux", "DejaVu Sans"))

    @property
    def render(self) -> dict:
        return self.raw["render"]

    # ---- api credentials ------------------------------------------------
    @staticmethod
    def gemini_key() -> str:
        return require("GEMINI_API_KEY")

    @staticmethod
    def cloudflare() -> tuple[str, str]:
        return require("CLOUDFLARE_ACCOUNT_ID"), require("CLOUDFLARE_API_TOKEN")


def load(final: bool = False, strict: bool = False) -> Config:
    _load_dotenv()
    cfg_path = ROOT / "config" / "pipeline.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg = Config(raw=raw, final=final, strict=strict)
    cfg.paths.ensure()
    return cfg
