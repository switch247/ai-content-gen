"""Subtitles: an .srt for the platforms and an .ass for burning.

Text is wrapped in code (never inside a generated image) and kept inside the
safe area of the vertical frame.
"""

from __future__ import annotations

import textwrap
from pathlib import Path


def _tc_srt(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _tc_ass(seconds: float) -> str:
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def wrap(text: str, max_chars: int = 38) -> str:
    text = " ".join(text.split())
    if not text:
        return ""
    lines = textwrap.wrap(text, width=max_chars, break_long_words=False, break_on_hyphens=False)
    if len(lines) > 2:
        # keep two balanced lines
        mid = len(text) // 2
        cut = text.rfind(" ", 0, mid + 1)
        if cut <= 0:
            cut = mid
        lines = [text[:cut].strip(), text[cut:].strip()]
    return lines


def build(shots: list[dict], spans: list, max_chars: int = 38) -> list[dict]:
    cues = []
    for shot, span in zip(shots, spans):
        text = shot["narration"].get("subtitle") or shot["narration"]["text"]
        lines = wrap(text, max_chars)
        if not lines:
            continue
        cues.append({"start": span.start_s, "end": span.end_s, "lines": lines, "text": " ".join(lines)})
    return cues


def write_srt(cues: list[dict], path: Path) -> Path:
    out = []
    for i, cue in enumerate(cues, 1):
        out.append(str(i))
        out.append(f"{_tc_srt(cue['start'])} --> {_tc_srt(cue['end'])}")
        out.extend(cue["lines"])
        out.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def write_ass(cues: list[dict], path: Path, size: tuple[int, int], font: str, max_chars: int = 38) -> Path:
    w, h = size
    vertical = h > w
    font_size = int(h * (0.036 if vertical else 0.045))
    margin_v = int(h * (0.14 if vertical else 0.07))
    margin_h = int(w * 0.08)
    outline = max(2, int(font_size * 0.06))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{font_size},&H00FFFFFF,&H000000FF,&H00141414,&H78000000,0,0,0,0,100,100,0,0,1,{outline},{max(1, outline // 2)},2,{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for cue in cues:
        text = "\\N".join(cue["lines"]).replace("{", "(").replace("}", ")")
        events.append(
            f"Dialogue: 0,{_tc_ass(cue['start'])},{_tc_ass(cue['end'])},Sub,,0,0,0,,{text}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return path
