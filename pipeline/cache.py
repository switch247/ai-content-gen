"""Content-addressed cache for stage outputs.

The key is a hash of everything that can change the output: model id, prompt,
seed, size, and the bytes of any reference images. If the key matches and the
files still exist, the stage returns the cached result without calling a model,
so editing one shot in storyboard.json regenerates only that shot.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .contract import sha


class Cache:
    def __init__(self, root: Path, stage: str):
        self.stage = stage
        self.dir = Path(root) / stage
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.dir / "index.json"
        self._index = self._read()

    def _read(self) -> dict:
        if self.index_path.exists():
            try:
                return json.loads(self.index_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def key(self, payload) -> str:
        return sha(payload, 20)

    def lookup(self, unit: str, key: str) -> dict | None:
        entry = self._index.get("units", {}).get(unit)
        if not entry or entry.get("key") != key:
            return None
        base = self.dir / entry["rel"]
        files = {}
        for name, rel in entry.get("files", {}).items():
            path = base / rel
            if not path.exists():
                return None
            files[name] = path
        entry = dict(entry)
        entry["paths"] = files
        return entry

    def store(self, unit: str, key: str, files: dict[str, bytes], meta: dict) -> dict:
        safe_unit = "".join(c if (c.isalnum() or c in "._-") else "_" for c in unit)
        rel = f"{safe_unit}/{key}"
        base = self.dir / rel
        base.mkdir(parents=True, exist_ok=True)
        stored = {}
        for name, data in files.items():
            safe = name.replace("/", "_")
            (base / safe).write_bytes(data)
            stored[name] = safe
        entry = {"key": key, "rel": rel, "files": stored, "meta": meta}
        self._index.setdefault("units", {})[unit] = entry
        self._flush()
        entry = dict(entry)
        entry["paths"] = {name: base / f for name, f in stored.items()}
        return entry

    def _flush(self) -> None:
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._index, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.index_path)

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def publish(src: Path, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return dest
