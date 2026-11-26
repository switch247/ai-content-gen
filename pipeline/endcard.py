"""The end card: text drawn in code, never inside a generated image."""

from __future__ import annotations

import platform
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = {
    "windows": [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ],
    "darwin": ["/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"],
    "linux": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = {"Windows": "windows", "Darwin": "darwin"}.get(platform.system(), "linux")
    for candidate in FONT_CANDIDATES[key]:
        if bold and "segoeui.ttf" in candidate:
            continue
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def build(
    path: Path,
    size: tuple[int, int],
    headline: str,
    subtext: str = "",
    footnote: str = "",
    title: str = "",
    background: tuple[int, int, int] = (14, 13, 12),
    ink: tuple[int, int, int] = (240, 235, 226),
    accent: tuple[int, int, int] = (196, 150, 74),
) -> Path:
    w, h = size
    img = Image.new("RGB", (w, h), background)
    draw = ImageDraw.Draw(img)

    vertical = h > w
    pad = int(w * (0.1 if vertical else 0.12))
    max_width = w - 2 * pad

    head_size = int(h * (0.062 if vertical else 0.085))
    sub_size = int(head_size * 0.42)
    foot_size = int(head_size * 0.3)
    title_size = int(head_size * 0.32)

    head_font = _font(head_size, bold=True)
    sub_font = _font(sub_size)
    foot_font = _font(foot_size)
    title_font = _font(title_size)

    head_lines = _wrap(draw, headline, head_font, max_width)
    sub_lines = _wrap(draw, subtext, sub_font, max_width) if subtext else []
    foot_lines = _wrap(draw, footnote, foot_font, max_width) if footnote else []

    line_h = int(head_size * 1.15)
    sub_h = int(sub_size * 1.35)
    total = len(head_lines) * line_h + len(sub_lines) * sub_h
    y = (h - total) // 2 + int(head_size * 0.1)

    for line in head_lines:
        tw = draw.textlength(line, font=head_font)
        draw.text(((w - tw) / 2, y), line, font=head_font, fill=ink)
        y += line_h
    y += int(head_size * 0.22)

    rule_w = int(w * 0.18)
    draw.line([(w // 2 - rule_w // 2, y), (w // 2 + rule_w // 2, y)], fill=accent, width=max(2, int(h * 0.002)))
    y += int(head_size * 0.4)

    for line in sub_lines:
        tw = draw.textlength(line, font=sub_font)
        draw.text(((w - tw) / 2, y), line, font=sub_font, fill=ink)
        y += sub_h

    if title:
        tw = draw.textlength(title, font=title_font)
        draw.text(((w - tw) / 2, pad * 0.9), title.upper(), font=title_font, fill=accent)

    fy = h - pad - len(foot_lines) * int(foot_size * 1.4)
    for line in foot_lines:
        tw = draw.textlength(line, font=foot_font)
        draw.text(((w - tw) / 2, fy), line, font=foot_font, fill=(150, 145, 136))
        fy += int(foot_size * 1.4)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path
