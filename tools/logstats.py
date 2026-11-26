"""Turn runs.jsonl into the tables used in COSTS.md.

    python tools/logstats.py

Reads the log only; makes no network calls.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    path = ROOT / "runs.jsonl"
    if not path.exists():
        print("runs.jsonl not found")
        return 1
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    print(f"{'stage':<11}{'provider':<11}{'calls':>6}{'real':>5}{'cached':>7}{'err':>4}{'ph':>4}{'median ms':>10}{'p95 ms':>8}")
    print("-" * 66)
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for row in rows:
        groups[(row.get("stage", "?"), row.get("provider") or "-")].append(row)

    for (stage, provider), items in sorted(groups.items()):
        lat = [r["latency_ms"] for r in items if r.get("latency_ms")]
        real = sum(1 for r in items if r.get("status") == "ok" and not r.get("cached"))
        cached = sum(1 for r in items if r.get("cached"))
        errors = sum(1 for r in items if r.get("status") == "error")
        placeholders = sum(1 for r in items if r.get("status") == "placeholder")
        median = statistics.median(lat) if lat else 0
        ordered = sorted(lat)
        p95 = ordered[max(0, int(len(ordered) * 0.95) - 1)] if ordered else 0
        print(f"{stage:<11}{provider:<11}{len(items):>6}{real:>5}{cached:>7}{errors:>4}{placeholders:>4}{median:>10.0f}{p95:>8.0f}")

    print()
    images = sum(1 for r in rows if r["stage"] == "keyframes" and r["status"] == "ok" and not r.get("cached"))
    clips = sum(1 for r in rows if r["stage"] == "shots" and r.get("source") == "wan-clip")
    tts_ok = sum(1 for r in rows if r["stage"] == "narration" and r["status"] == "ok" and not r.get("cached"))
    tts_err = sum(1 for r in rows if r["stage"] == "narration" and r["status"] == "error")
    charged = sum(float(r.get("cost_usd") or 0) for r in rows)
    list_total = sum(float(r.get("list_usd") or 0) for r in rows)
    gpu = sum(float(r.get("gpu_minutes") or 0) for r in rows)
    print(f"images generated     {images}")
    print(f"wan clips used       {clips}")
    print(f"tts lines ok / error {tts_ok} / {tts_err}")
    print(f"charged USD          {charged:.4f}")
    print(f"list-price USD       {list_total:.4f}")
    print(f"gpu minutes          {gpu:.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
