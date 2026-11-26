"""Deterministic repairs for model output.

FLUX.2 klein sometimes composes a widescreen scene inside a vertical canvas and
fills the rest with white. That is cheaper to repair than to re-roll: find the
flat bands, crop them, keep the pixels. Logged as `letterbox_removed` so the
repair is visible in runs.jsonl rather than silently changing the picture.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

BAND_STD = 5.0
BAND_WHITE = 235
BAND_BLACK = 18
MIN_CONTENT = 0.25


def _bars(arr: np.ndarray) -> np.ndarray:
    means = arr.mean(axis=(1, 2))
    stds = arr.std(axis=(1, 2))
    return (stds < BAND_STD) & ((means > BAND_WHITE) | (means < BAND_BLACK))


def _bounds(mask: np.ndarray) -> tuple[int, int]:
    content = np.where(~mask)[0]
    if content.size == 0:
        return 0, mask.shape[0]
    return int(content[0]), int(content[-1]) + 1


def repair(data: bytes) -> tuple[bytes, dict]:
    image = Image.open(io.BytesIO(data)).convert("RGB")
    arr = np.asarray(image)
    h, w = arr.shape[:2]

    top, bottom = _bounds(_bars(arr))
    left, right = _bounds(_bars(arr.transpose(1, 0, 2)))

    keep_h, keep_w = bottom - top, right - left
    removed = (keep_h * keep_w) < 0.95 * h * w
    if removed and keep_h >= h * MIN_CONTENT and keep_w >= w * MIN_CONTENT:
        image = image.crop((left, top, right, bottom))
    else:
        removed = False

    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), {
        "letterbox_removed": removed,
        "crop": [left, top, right, bottom],
        "source_size": [w, h],
        "result_size": list(image.size),
    }
