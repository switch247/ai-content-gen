"""Command line: one command runs the whole film.

  python run.py doctor     what is configured, what is missing
  python run.py smoke      one real call to each provider, logged
  python run.py validate   schema + timing + warnings
  python run.py film       keyframes -> shots -> music -> narration -> adjust-timing -> assemble
  python run.py shot s03   regenerate one shot and rebuild the film
  python run.py radio      black-screen radio cut for the first user test
  python run.py radio --print-script    text, slots, estimates; no network
  python run.py check-script            back-translation + slot fit for the Amharic
  python run.py stage shots             run one stage only
  python run.py ingest <report.json>    fold Kaggle GPU minutes into runs.jsonl
  python run.py summary    measured latency and cost from runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from . import config, contract, proc, runlog, scriptcheck
from .cache import Cache
from .providers import cloudflare, gemini
from .stages import adjust_timing, assemble, keyframes, music, narration, radio, script, shots

STAGE_ORDER = ["keyframes", "shots", "music", "narration", "adjust-timing", "assemble"]


def _banner(title: str) -> None:
    print(f"\n{title}\n{'-' * len(title)}")


def _aspects(cfg, sb, args) -> list[str]:
    wanted = getattr(args, "aspects", None) or []
    declared = sb["film"].get("aspects", ["9:16", "16:9"])
    if not wanted:
        return declared
    for a in wanted:
        if a not in declared:
            raise SystemExit(f"aspect {a} is not declared in storyboard.json ({declared})")
    return wanted


def _only(args) -> set[str] | None:
    raw = getattr(args, "only", None)
    if not raw:
        return None
    return {s.strip() for s in raw.split(",") if s.strip()}


# --------------------------------------------------------------------------
def cmd_validate(cfg, args) -> int:
    sb = contract.load(validate=True)
    film = sb["film"]
    spans = contract.timeline(sb)

    _banner(f"{film['title']}  [{film['slug']}]")
    print(f"language      {film['narration_language_label']} ({film['narration_language']}) -> subs {film['subtitle_language']}")
    print(f"aspects       {', '.join(film.get('aspects', []))}  (primary {film.get('primary_aspect')})")
    print(f"picture       {contract.film_duration(sb):.1f}s  +  end card {film['end_card']['duration_s']}s"
          f"  =  {contract.total_duration(sb):.1f}s")
    print(f"shots         {len(spans)}")
    print()
    print(f"{'id':<5}{'start':>7}{'dur':>6}  {'size':<14}{'chars':>6}{'sub':>5}  reason")
    for span in spans:
        shot = span.shot
        narration_text = shot["narration"]["text"]
        sub = shot["narration"].get("subtitle", "")
        print(
            f"{span.id:<5}{span.start_s:>7.1f}{span.duration_s:>6.1f}  "
            f"{shot.get('size', '-'):<14}{len(narration_text):>6}{len(sub):>5}  "
            f"{shot.get('reason', '')[:60]}"
        )

    placeholders = contract.missing_placeholder(sb)
    if placeholders:
        print()
        print(f"NOTE: {len(placeholders)} fields still contain [PLACEHOLDER] - this is a draft storyboard.")
        for p in placeholders[:6]:
            print(f"  {p}")
    return 0


def cmd_doctor(cfg, args) -> int:
    _banner("doctor")
    print(f"python        {sys.version.split()[0]}")
    print(f"ffmpeg        {proc.version()}")
    env_path = config.ROOT / ".env"
    print(f".env          {'present' if env_path.exists() else 'MISSING (copy .env.example)'}")
    for name in ("GEMINI_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "KAGGLE_API_TOKEN"):
        print(f"{name:<22}{config.mask(config.env(name))}")

    try:
        from .providers import edge

        tts_default = config.env("TTS_PROVIDER") or "gemini"
        print(f"edge-tts      {'installed' if edge.available() else 'NOT installed (pip install edge-tts)'}")
        print(f"tts default   {tts_default}")
    except Exception as exc:  # noqa: BLE001
        print(f"edge-tts      {exc}")

    account_id = config.env("CLOUDFLARE_ACCOUNT_ID")
    token = config.env("CLOUDFLARE_API_TOKEN")
    if account_id and token:
        import requests

        try:
            resp = requests.get(
                f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/models/search?task=Text-to-Image",
                headers={"Authorization": f"Bearer {token}"},
                timeout=20,
            )
            ok = resp.status_code == 200 and resp.json().get("success")
            models = [m["name"] for m in resp.json().get("result", [])] if ok else []
            print(f"cloudflare    {'OK' if ok else f'FAILED ({resp.status_code})'}")
            if models:
                wanted = cfg.model("image")["id"]
                print(f"  model       {wanted} {'available' if wanted in models else 'NOT in catalogue'}")
                print(f"  catalogue   {', '.join(m.split('/')[-1] for m in models[:6])}")
        except Exception as exc:  # noqa: BLE001
            print(f"cloudflare    ERROR {exc}")

    try:
        key = config.Config.gemini_key()
        names = gemini.list_models(key)
        print(f"gemini        OK ({len(names)} models visible)")
        tts_models = [n for n in names if "tts" in n.lower()]
        text_model = cfg.model("text")["id"]
        tts_model = cfg.model("tts")["id"]
        print(f"  text model  {text_model} {'found' if text_model in names else 'NOT FOUND'}")
        print(f"  tts model   {tts_model} {'found' if tts_model in names else 'NOT FOUND'}")
        if tts_models and tts_model not in names:
            print(f"  tts options {', '.join(tts_models[:6])}")
            print("  set GEMINI_TTS_MODEL in .env to one of these")
    except Exception as exc:  # noqa: BLE001
        print(f"gemini        {exc}")

    sb = contract.load(validate=True)
    placeholders = contract.missing_placeholder(sb)
    print(f"storyboard    {len(sb['shots'])} shots, {contract.total_duration(sb):.1f}s, "
          f"{len(placeholders)} placeholder fields")
    print("\nnext          python run.py smoke   (one real call to each provider)")
    return 0


def cmd_smoke(cfg, args) -> int:
    log = runlog.RunLog(cfg.paths.runs)
    out = cfg.paths.media_dir("smoke")
    _banner("smoke test")

    if config.env("CLOUDFLARE_ACCOUNT_ID") and config.env("CLOUDFLARE_API_TOKEN"):
        account_id, token = cfg.cloudflare()
        model = cfg.model("image")
        started = time.perf_counter()
        image, meta = cloudflare.generate_image(
            "a single clay coffee cup on a rough wooden table, soft window light, film grain",
            512, 512, account_id=account_id, token=token, model=model["id"], seed=1,
        )
        path = out / "smoke.png"
        path.write_bytes(image)
        log.write(
            stage="smoke", unit="image", provider="cloudflare", model=model["id"],
            latency_ms=int((time.perf_counter() - started) * 1000), seed=1,
            params={"prompt": "clay cup", "width": 512, "height": 512},
            outputs=[str(path)], kind="model",
            cost_usd=cfg.price("image_per_call")["charged_usd"],
            list_usd=cfg.price("image_per_call")["list_usd"],
        )
        print(f"cloudflare    OK  {meta['latency_ms']} ms  {len(image) // 1024} KB  -> {path}")
    else:
        print("cloudflare    skipped (no credentials)")

    key = config.env("GEMINI_API_KEY")
    if key:
        try:
            text, meta = gemini.generate_text("Reply with the single word OK.", key=key, model=cfg.model("text")["id"])
            log.write(stage="smoke", unit="text", provider="gemini", model=cfg.model("text")["id"],
                      latency_ms=meta["latency_ms"], params={"tokens": meta["output_tokens"]}, kind="model")
            print(f"gemini text   OK  {meta['latency_ms']} ms  reply={text.strip()[:40]!r}")
        except Exception as exc:  # noqa: BLE001
            log.failure("smoke", "text", "gemini", cfg.model("text")["id"], str(exc), 1)
            print(f"gemini text   FAILED {exc}")

        try:
            audio, meta = gemini.synthesize(
                "The road is still there.", key=key, model=cfg.model("tts")["id"],
                voice=cfg.model("tts").get("voice", "Kore"), style="warm and unhurried",
            )
            path = out / "smoke-tts.wav"
            path.write_bytes(audio)
            log.write(stage="smoke", unit="tts", provider="gemini", model=cfg.model("tts")["id"],
                      latency_ms=meta["latency_ms"], params={"characters": meta["characters"]},
                      outputs=[str(path)], kind="model")
            print(f"gemini tts    OK  {meta['latency_ms']} ms  {len(audio) // 1024} KB  -> {path}")
        except Exception as exc:  # noqa: BLE001
            log.failure("smoke", "tts", "gemini", cfg.model("tts")["id"], str(exc), 1)
            print(f"gemini tts    FAILED {exc}")
    else:
        print("gemini        skipped (no GEMINI_API_KEY)")

    print("\nruns.jsonl updated.")
    return 0


def cmd_film(cfg, args) -> int:
    sb = contract.load(validate=True)
    aspects = _aspects(cfg, sb, args)
    only = _only(args)
    log = runlog.RunLog(cfg.paths.runs)
    started = time.time()

    _banner(f"film: {sb['film']['title']}")
    print(f"mode {'final' if cfg.final else 'draft'}   aspects {', '.join(aspects)}   run {log.run_id}")
    placeholders = contract.missing_placeholder(sb)
    if placeholders:
        print(f"warning: {len(placeholders)} placeholder fields remain - the output is a draft")

    keyframes.run(cfg, sb, log, aspects, only=only, force=args.force)
    shots.run(cfg, sb, log, aspects, only=only, force=args.force)
    music.run(cfg, sb, log)
    narration.run(cfg, sb, log, only=only, force=args.force, provider=getattr(args, "tts", None))
    # Adjust timing based on actual narration durations
    sb = adjust_timing.run(cfg, sb, log)
    results = assemble.run(cfg, sb, log, aspects)

    _banner("output")
    for aspect, info in results.items():
        print(f"{aspect:<6} {info['duration_s']:>6.1f}s  {info['size'][0]}x{info['size'][1]}  {info['path']}")
    print(f"\n{time.time() - started:.1f}s total. logs: {cfg.paths.runs.relative_to(cfg.paths.root)}")
    return 0


def cmd_stage(cfg, args) -> int:
    sb = contract.load(validate=True)
    aspects = _aspects(cfg, sb, args)
    only = _only(args)
    log = runlog.RunLog(cfg.paths.runs)
    name = args.name

    if name == "keyframes":
        keyframes.run(cfg, sb, log, aspects, only=only, force=args.force)
    elif name == "shots":
        shots.run(cfg, sb, log, aspects, only=only, force=args.force)
    elif name == "music":
        music.run(cfg, sb, log)
    elif name == "narration":
        narration.run(cfg, sb, log, only=only, force=args.force, provider=getattr(args, "tts", None))
    elif name == "assemble":
        assemble.run(cfg, sb, log, aspects)
    elif name == "script":
        script.run(cfg, config.ROOT / "brief.md", config.ROOT / "storyboard.draft.json", log)
    else:
        raise SystemExit(f"unknown stage {name}")
    return 0


def cmd_shot(cfg, args) -> int:
    sb = contract.load(validate=True)
    aspects = _aspects(cfg, sb, args)
    ids = {s.strip() for s in args.ids.split(",") if s.strip()}
    known = {s["id"] for s in sb["shots"]}
    unknown = ids - known
    if unknown:
        raise SystemExit(f"unknown shot ids {sorted(unknown)}; storyboard has {sorted(known)}")

    log = runlog.RunLog(cfg.paths.runs)
    _banner(f"regenerate {', '.join(sorted(ids))}")
    keyframes.run(cfg, sb, log, aspects, only=ids, force=args.force)
    shots.run(cfg, sb, log, aspects, only=ids, force=args.force)
    narration.run(cfg, sb, log, only=ids, force=args.force, provider=getattr(args, "tts", None))
    results = assemble.run(cfg, sb, log, aspects)
    for aspect, info in results.items():
        print(f"{aspect:<6} {info['duration_s']:>6.1f}s  {info['path']}")
    return 0


def cmd_summary(cfg, args) -> int:
    print(runlog.summarise(cfg.paths.runs))
    return 0


def cmd_radio(cfg, args) -> int:
    sb = contract.load(validate=True)
    if args.print_script:
        return radio.print_script(cfg, sb)

    log = runlog.RunLog(cfg.paths.runs)
    only = _only(args)
    _banner(f"radio cut: {sb['film']['title']}")
    narration.run(cfg, sb, log, only=only, force=args.force, provider=args.tts)
    result = radio.run(
        cfg, sb, log,
        music=args.music,
        music_file=args.music_file,
        subtitles_on=not args.no_subtitles,
        only=only,
        share=args.share,
    )
    _banner("radio output")
    print(f"{result['duration_s']:>6.1f}s  {result['size'][0]}x{result['size'][1]}  {result['path']}")
    if result.get("share"):
        print(f"share   {result['share']}")
    if result.get("subtitles"):
        print(f"subs    {result['subtitles']}")
    overflows = [u for u in result["units"] if u.get("overflow_s")]
    for unit in overflows:
        print(f"warning: {unit['id']} narration runs {unit['overflow_s']}s past its slot")
    print("\nplay it once without interruption, then use the questions in DESIGN.md test 1.")
    return 0


def cmd_check_script(cfg, args) -> int:
    sb = contract.load(validate=True)
    log = runlog.RunLog(cfg.paths.runs)
    return scriptcheck.run(cfg, sb, log, use_llm=not args.no_llm, force=args.force)


def cmd_adjust_timing(cfg, args) -> int:
    sb = contract.load(validate=True)
    log = runlog.RunLog(cfg.paths.runs)
    sb = adjust_timing.run(cfg, sb, log)
    if args.write:
        contract.save(sb, cfg.paths.root / "storyboard.json")
        print("Wrote adjusted storyboard.json")
    return 0


def cmd_ingest(cfg, args) -> int:
    path = Path(args.report)
    if not path.is_absolute():
        path = cfg.paths.root / path
    if not path.exists():
        raise SystemExit(f"ingest: report not found: {path}")
    report = json.loads(path.read_text(encoding="utf-8"))
    tool = str(report.get("tool") or report.get("stage") or "")
    stage = {"wan22": "shots", "acestep": "music"}.get(tool, report.get("stage") or "kaggle")
    jobs = report.get("jobs") or []
    log = runlog.RunLog(cfg.paths.runs)
    rows = 0
    for job in jobs:
        unit = job.get("shot") or job.get("id") or job.get("unit") or "job"
        status = job.get("status") or "ok"
        if status in ("ok", "exists", "dry-run", "chosen"):
            status = "ok"
        outputs = job.get("outputs") or ([job["output"]] if job.get("output") else [])
        log.write(
            stage=stage, unit=unit, provider="kaggle",
            model=report.get("model") or job.get("model"),
            status=status, attempt=int(job.get("attempts") or 1),
            latency_ms=int(float(job.get("seconds") or 0) * 1000),
            gpu_minutes=float(job.get("gpu_minutes") or 0),
            outputs=outputs, kind="gpu", note=job.get("error"),
        )
        rows += 1
    print(f"ingested {rows} row(s) from {path.name} into {cfg.paths.runs.name} (stage {stage})")
    print("now re-run: python run.py stage " + ("shots" if stage == "shots" else "music"))
    return 0


def cmd_clean(cfg, args) -> int:
    if args.media or args.all:
        shutil.rmtree(cfg.paths.media, ignore_errors=True)
        print("removed outputs/media")
    if args.cache or args.all:
        shutil.rmtree(cfg.paths.cache, ignore_errors=True)
        print("removed outputs/.cache")
    cfg.paths.ensure()
    return 0


# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--final", action="store_true", help="1080p output instead of draft sizes")
    common.add_argument("--strict", action="store_true", help="fail instead of falling back")
    common.add_argument("--force", action="store_true", help="ignore the cache")
    common.add_argument("--only", help="comma separated shot ids")
    common.add_argument("--tts", choices=["gemini", "edge"], help="narration provider (default gemini)")

    parser = argparse.ArgumentParser(prog="run.py", description="Heritage short pipeline")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--strict", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", parents=[common])
    sub.add_parser("validate", parents=[common])
    sub.add_parser("smoke", parents=[common])
    sub.add_parser("summary", parents=[common])

    p_check = sub.add_parser("check-script", parents=[common])
    p_check.add_argument("--no-llm", action="store_true", help="timing only, no back-translation")

    p_radio = sub.add_parser("radio", parents=[common])
    p_radio.add_argument("--music", choices=["none", "pad", "file"], default="pad",
                         help="bed under the voice (default pad, or a real score if one exists)")
    p_radio.add_argument("--music-file", help="path used with --music file")
    p_radio.add_argument("--no-subtitles", action="store_true", help="pure listening test")
    p_radio.add_argument("--print-script", action="store_true", help="print text, slots and estimates; no network")
    p_radio.add_argument("--share", action="store_true", help="also write an .m4a to forward to testers")

    p_ingest = sub.add_parser("ingest", parents=[common])
    p_ingest.add_argument("report", help="kaggle report JSON, e.g. outputs/state/kaggle/video_report.json")

    p_adjust = sub.add_parser("adjust-timing", parents=[common])
    p_adjust.add_argument("--write", action="store_true", help="write adjusted storyboard.json (overwrite original)")

    p_film = sub.add_parser("film", parents=[common])
    p_film.add_argument("--aspects", nargs="+", help="subset of the declared aspects")

    p_stage = sub.add_parser("stage", parents=[common])
    p_stage.add_argument("name", choices=STAGE_ORDER + ["script"])
    p_stage.add_argument("--aspects", nargs="+")

    p_shot = sub.add_parser("shot", parents=[common])
    p_shot.add_argument("ids", help="comma separated, e.g. s03 or s03,s05")
    p_shot.add_argument("--aspects", nargs="+")

    p_clean = sub.add_parser("clean", parents=[common])
    p_clean.add_argument("--media", action="store_true")
    p_clean.add_argument("--cache", action="store_true")
    p_clean.add_argument("--all", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = config.load(final=args.final, strict=args.strict)

    handlers = {
        "doctor": cmd_doctor,
        "validate": cmd_validate,
        "smoke": cmd_smoke,
        "film": cmd_film,
        "stage": cmd_stage,
        "shot": cmd_shot,
        "summary": cmd_summary,
        "clean": cmd_clean,
        "radio": cmd_radio,
        "check-script": cmd_check_script,
        "ingest": cmd_ingest,
        "adjust-timing": cmd_adjust_timing,
    }
    try:
        return handlers[args.cmd](cfg, args)
    except contract.StoryboardError as exc:
        print(f"\nstoryboard error:\n{exc}\n", file=sys.stderr)
        return 2
    except config.MissingCredential as exc:
        print(f"\nmissing credential: {exc}\n", file=sys.stderr)
        return 3
