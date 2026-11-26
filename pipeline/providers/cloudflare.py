"""Cloudflare Workers AI - FLUX.2 klein for keyframes and character sheets.

Verified on 2026-11-26 against this account:
  * the endpoint takes multipart/form-data, not JSON
  * `width` / `height` are honoured (tested 768x1344 and 1024x576)
  * `input_image_1` is honoured as a reference image: a generated portrait kept
    the same face when re-rendered in a new scene, which is what makes the
    character sheet approach work
  * a 1024x1024 image takes about 5-7 s and returns base64 JPEG
"""

from __future__ import annotations

import base64
import time
from pathlib import Path

import requests

from . import ProviderError

API = "https://api.cloudflare.com/client/v4/accounts"
DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"


def _decode(payload: dict) -> bytes:
    data = payload.get("result", {}).get("image")
    if not data:
        raise ProviderError(f"unexpected Workers AI payload: {list(payload)[:5]}")
    if "," in data[:64] and data.startswith("data:"):
        data = data.split(",", 1)[1]
    return base64.b64decode(data)


def generate_image(
    prompt: str,
    width: int,
    height: int,
    *,
    account_id: str,
    token: str,
    model: str = DEFAULT_MODEL,
    seed: int | None = None,
    steps: int | None = None,
    references: list[Path] | tuple = (),
    timeout: int = 180,
) -> tuple[bytes, dict]:
    url = f"{API}/{account_id}/ai/run/{model}"
    data = {"prompt": prompt, "width": str(width), "height": str(height)}
    if seed is not None:
        data["seed"] = str(seed)
    if steps is not None:
        data["steps"] = str(steps)

    files = []
    for i, ref in enumerate(references, 1):
        ref = Path(ref)
        files.append((f"input_image_{i}", (ref.name, ref.read_bytes(), "image/png")))

    started = time.perf_counter()
    try:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            files=files or None,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise ProviderError(f"network error: {exc}") from exc
    latency_ms = int((time.perf_counter() - started) * 1000)

    if resp.status_code != 200:
        raise ProviderError(
            f"Workers AI {resp.status_code}: {resp.text[:300]}", status=resp.status_code
        )

    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        payload = resp.json()
        if not payload.get("success", True):
            raise ProviderError(f"Workers AI error: {payload.get('errors')}", status=resp.status_code)
        image = _decode(payload)
    else:
        image = resp.content

    meta = {
        "latency_ms": latency_ms,
        "request": {"prompt": prompt, "width": width, "height": height, "seed": seed, "steps": steps},
        "references": [str(Path(r).name) for r in references],
        "bytes": len(image),
    }
    return image, meta
