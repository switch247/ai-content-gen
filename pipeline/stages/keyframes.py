"""Stage 1 - keyframes.

A character sheet first, then every shot generated against it. Consistency is
bought with a reference image, not with repeated adjectives in the prompt.

Reference conditioning was verified against Workers AI on 2026-11-26: the same
face survived a full scene change, so the sheet is passed as input_image_1.
"""

from __future__ import annotations

from pathlib import Path

from ..cache import Cache
from ..contract import sha_file
from ..imageops import repair
from ..providers import cloudflare
from ..retry import with_retries
from . import keyframes_dir, refs_dir, say, write_json

STAGE = "keyframes"
PROMPT_VERSION = 2


def build_prompt(shot: dict, film: dict, aspect: str) -> str:
    kf = shot["keyframe"]
    base = (kf.get("aspect_prompts") or {}).get(aspect) or kf["prompt"]
    parts = [base.rstrip("."), film["style_block"].rstrip(".")]
    negative = kf.get("negative_prompt") or film.get("negative_prompt")
    if negative:
        parts.append("avoid " + negative.rstrip("."))
    if aspect == "9:16":
        parts.append(
            "full-bleed vertical photograph, subject centred with headroom above and clear space at the bottom "
            "for subtitles, no borders, no white bars, no letterboxing"
        )
    else:
        parts.append("horizontal cinematic framing, subject centred, generous side margins for cropping")
    parts.append("no text, no lettering, no watermark")
    return ". ".join(p.strip() for p in parts if p) + "."


def _sheet_prompt(character: dict, film: dict) -> str:
    return (
        f"{character['sheet_prompt'].rstrip('.')}. "
        f"{film['style_block'].rstrip('.')}. "
        "neutral background, even soft light, front and three-quarter view readable, no text"
    )


def run(cfg, sb: dict, log, aspects: list[str], only: set[str] | None = None, force: bool = False) -> dict:
    film = sb["film"]
    model = cfg.model("image")
    account_id, token = cfg.cloudflare()
    cache = Cache(cfg.paths.cache, STAGE)
    index: dict = {"model": model["id"], "prompts_version": PROMPT_VERSION, "units": {}}

    # --- character sheets ------------------------------------------------
    sheets: dict[str, Path] = {}
    list_size = (1024, 1024) if cfg.final else (768, 768)
    for character in sb["characters"]:
        prompt = _sheet_prompt(character, film)
        seed = character.get("seed", 100)
        key = cache.key(
            {"stage": STAGE, "kind": "sheet", "model": model["id"], "prompt": prompt,
             "seed": seed, "size": list_size, "v": PROMPT_VERSION}
        )
        dest = refs_dir(cfg) / f"{character['id']}.png"
        entry = None if force else cache.lookup(f"sheet:{character['id']}", key)
        if entry:
            fixed, rep = repair(entry["paths"]["image.png"].read_bytes())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(fixed)
            log.cache_hit(STAGE, f"sheet:{character['id']}", model["id"], "cloudflare", [str(dest)],
                          kind="model", letterbox_removed=rep["letterbox_removed"])
        else:
            say(f"  keyframes: sheet {character['id']}")

            def call():
                return cloudflare.generate_image(
                    prompt, list_size[0], list_size[1], account_id=account_id, token=token,
                    model=model["id"], seed=seed,
                )

            image, meta = with_retries(
                call,
                attempts=3,
                on_error=lambda attempt, exc: log.failure(
                    STAGE, f"sheet:{character['id']}", "cloudflare", model["id"], str(exc), attempt
                ),
            )
            image, rep = repair(image)
            entry = cache.store(f"sheet:{character['id']}", key, {"image.png": image},
                                {"prompt": prompt, "seed": seed, "size": list_size, **meta, **rep})
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(image)
            log.write(
                stage=STAGE, unit=f"sheet:{character['id']}", provider="cloudflare", model=model["id"],
                latency_ms=meta["latency_ms"], seed=seed, params=meta["request"],
                outputs=[str(dest)], cost_usd=cfg.price("image_per_call")["charged_usd"],
                list_usd=cfg.price("image_per_call")["list_usd"], kind="model",
            )
        sheets[character["id"]] = dest
        index["units"][f"sheet:{character['id']}"] = {
            "key": key, "path": str(dest.relative_to(cfg.paths.root)), "seed": seed,
        }

    # --- shot keyframes --------------------------------------------------
    do_refs_ready = all(sheets.get(c) for shot in sb["shots"]
                        for c in shot["keyframe"].get("characters", []))
    if not do_refs_ready:
        missing = {c for shot in sb["shots"] for c in shot["keyframe"].get("characters", []) if c not in sheets}
        raise SystemExit(f"keyframes: missing character sheets for {sorted(missing)}")

    for aspect in aspects:
        width, height = cfg.keyframe_size(aspect)
        for shot in sb["shots"]:
            if only and shot["id"] not in only:
                continue
            prompt = build_prompt(shot, film, aspect)
            refs = [sheets[c] for c in shot["keyframe"].get("characters", [])]
            seed = shot["keyframe"].get("seed", 1000)
            key = cache.key(
                {"stage": STAGE, "kind": "shot", "model": model["id"], "prompt": prompt, "seed": seed,
                 "size": (width, height), "refs": [sha_file(r) for r in refs], "v": PROMPT_VERSION}
            )
            unit = f"{shot['id']}:{aspect}"
            dest = keyframes_dir(cfg, aspect) / f"{shot['id']}.png"
            entry = None if force else cache.lookup(unit, key)
            if entry:
                fixed, rep = repair(entry["paths"]["image.png"].read_bytes())
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(fixed)
                log.cache_hit(STAGE, unit, model["id"], "cloudflare", [str(dest)], kind="model",
                              letterbox_removed=rep["letterbox_removed"])
            else:
                say(f"  keyframes: {shot['id']} {aspect}")

                def call(prompt=prompt, seed=seed, refs=refs, width=width, height=height):
                    return cloudflare.generate_image(
                        prompt, width, height, account_id=account_id, token=token,
                        model=model["id"], seed=seed, references=refs,
                    )

                image, meta = with_retries(
                    call, attempts=3,
                    on_error=lambda attempt, exc, unit=unit: log.failure(
                        STAGE, unit, "cloudflare", model["id"], str(exc), attempt
                    ),
                )
                image, rep = repair(image)
                cache.store(unit, key, {"image.png": image},
                            {"prompt": prompt, "seed": seed, "size": (width, height),
                             "refs": meta["references"], **meta, **rep})
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(image)
                log.write(
                    stage=STAGE, unit=unit, provider="cloudflare", model=model["id"],
                    latency_ms=meta["latency_ms"], seed=seed, params=meta["request"],
                    references=meta["references"], outputs=[str(dest)],
                    repair=rep,
                    cost_usd=cfg.price("image_per_call")["charged_usd"],
                    list_usd=cfg.price("image_per_call")["list_usd"], kind="model",
                )
            index["units"][unit] = {
                "key": key, "path": str(dest.relative_to(cfg.paths.root)), "seed": seed,
                "prompt": prompt, "characters": shot["keyframe"].get("characters", []),
            }

    write_json(cfg.paths.stage_dir(STAGE) / "index.json", index)
    return index
