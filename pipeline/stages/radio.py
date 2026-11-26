"""The radio cut: narration over a black frame, no image or video generation.

This is test 1 in DESIGN.md. It exists so the writing can be judged before a
single image is paid for, and so the same command can be re-run after every
change to the script.

  python run.py radio --print-script     text, slots and estimated length, no network
  python run.py radio                    black 9:16, voice + soft pad + subtitles
  python run.py radio --music none       voice only
  python run.py radio --only s04         one line, re-timed from zero
  python run.py radio --share            also writes an .m4a to forward to testers

Every ffmpeg invocation is timed and written to runs.jsonl as a local row.
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import proc, subtitles
from ..contract import ShotSpan, film_duration, timeline, total_duration
from ..providers import placeholder
from . import aspect_dir, music_path, narration_path, say, write_json

STAGE = "radio"
EST_CHARS_PER_S = 10.5  # measured Gemini Amharic output on this script's register


def measured_units(cfg, sb: dict) -> dict[str, dict]:
    """Narration index entries, but only where the text still matches."""
    path = cfg.paths.state / "narration" / "index.json"
    if not path.exists():
        return {}
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    units = index.get("units", {})
    texts = {shot["id"]: shot["narration"]["text"] for shot in sb["shots"]}
    return {sid: u for sid, u in units.items() if u.get("text") == texts.get(sid)}


def print_script(cfg, sb: dict) -> int:
    film = sb["film"]
    measured = measured_units(cfg, sb)
    spans = timeline(sb)
    print(f"\n{film['title']}  [{film['slug']}]  {film['narration_language_label']} -> {film['subtitle_language']}\n")
    print(f"{'id':<5}{'slot':>6}{'chars':>7}{'est@10.5':>10}{'measured':>10}{'headroom':>10}")
    print("-" * 48)
    speech_total = 0.0
    for span in spans:
        text = span.shot["narration"]["text"]
        estimate = len(text) / EST_CHARS_PER_S
        actual = measured.get(span.id, {}).get("duration_s")
        used = float(actual) if actual else estimate
        speech_total += used
        headroom = span.duration_s - used
        flag = "!" if headroom < 0.3 else ""
        actual_s = f"{actual:.2f}s" if actual else "-"
        print(f"{span.id:<5}{span.duration_s:>6.1f}{len(text):>7}{estimate:>9.2f}s{actual_s:>10}{headroom:>9.2f}{flag:>3}")

    picture = film_duration(sb)
    card = float(film["end_card"]["duration_s"])
    print("-" * 48)
    print(f"picture {picture:.1f}s + end card {card:.1f}s = {total_duration(sb):.1f}s")
    print(f"spoken  {speech_total:.1f}s  ({speech_total / picture * 100:.0f}% of picture), "
          f"silence {picture - speech_total:.1f}s")
    print()
    for span in spans:
        line = span.shot["narration"]
        print(f"{span.id}  {line['text']}")
        if line.get("subtitle"):
            print(f"      {line['subtitle']}")
    if not measured:
        print("\n(no measured narration yet - estimates only; run `python run.py radio` to measure)")
    return 0


def _spans_for_radio(sb: dict, only: set[str] | None, measured: dict[str, dict]) -> list[ShotSpan]:
    spans = timeline(sb)
    if not only:
        return spans
    out: list[ShotSpan] = []
    t = 0.0
    for span in spans:
        if span.id not in only:
            continue
        actual = measured.get(span.id, {}).get("duration_s")
        duration = (float(actual) + 0.4) if actual else min(span.duration_s, 4.0)
        out.append(ShotSpan(shot=span.shot, index=span.index, start_s=t, end_s=t + duration))
        t += duration + 0.4
    if not out:
        raise SystemExit(f"radio: none of {sorted(only)} are shots in this storyboard")
    return out


def _music_input(cfg, sb: dict, choice: str, music_file: str | None) -> Path | None:
    if choice == "none":
        return None
    if choice == "file":
        if not music_file:
            raise SystemExit("radio: --music file needs --music-file <path>")
        path = Path(music_file)
        if not path.is_absolute():
            path = cfg.paths.root / path
        if not path.exists():
            raise SystemExit(f"radio: music file not found: {path}")
        return path
    cue = sb["music"]["cues"][0]
    real = music_path(cfg, cue["id"])
    # A file only counts as a real score if the music stage says it was generated.
    # Otherwise it is the placeholder pad from an earlier run and may be shorter
    # than this cut, which would leave the last shots silent.
    source = None
    music_index = cfg.paths.state / "music" / "index.json"
    if music_index.exists():
        try:
            source = json.loads(music_index.read_text(encoding="utf-8")).get("units", {}).get(cue["id"], {}).get("source")
        except json.JSONDecodeError:
            source = None
    if real.exists() and source != "placeholder":
        return real
    pad = cfg.paths.media_dir("audio", "radio") / "pad.wav"
    needed = float(cue["duration_s"])
    if not pad.exists() or pad.stat().st_size < 1000 or proc.duration_of(pad) < needed - 0.5:
        say(f"  radio: writing a {needed:.0f}s placeholder pad (no generated score yet)")
        placeholder.write(pad, placeholder.soft_pad(needed))
    return pad


def run(
    cfg,
    sb: dict,
    log,
    music: str = "pad",
    music_file: str | None = None,
    subtitles_on: bool = True,
    only: set[str] | None = None,
    share: bool = False,
) -> dict:
    film = sb["film"]
    slug = film["slug"]
    fps = int(film["fps"])
    mode = "final" if cfg.final else "draft"
    aspect = "9:16"
    ad = aspect_dir(aspect)
    width, height = cfg.size(aspect)
    max_chars = int(cfg.render.get("subtitle_max_chars", 38))
    lead_ms = int(film.get("narration_lead_ms", cfg.render.get("narration_lead_ms", 150)))
    gain = float(sb["music"]["cues"][0].get("gain_db", cfg.render.get("music_gain_db", -20)))
    lufs = cfg.render.get("loudness_lufs", -14)
    peak = cfg.render.get("true_peak_db", -1)

    measured = measured_units(cfg, sb)
    spans = _spans_for_radio(sb, only, measured)
    total = spans[-1].end_s + (0.6 if only else 0.0)
    tag = f"-{'-'.join(sorted(only))}" if only else ""
    say(f"  radio: {total:.1f}s, {width}x{height}, music={music}, subtitles={subtitles_on}")

    args: list = ["-f", "lavfi", "-t", f"{total:.3f}", "-i",
                  f"color=c=black:s={width}x{height}:r={fps}"]
    filters: list[str] = []
    voice_labels: list[str] = []
    index = 1
    for span in spans:
        path = narration_path(cfg, span.id)
        if not path.exists():
            say(f"  radio: {span.id} has no narration file - skipped")
            continue
        args += ["-i", str(path)]
        delay = int(round(span.start_s * 1000)) + lead_ms
        filters.append(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay}:all=1[vox{index}]"
        )
        voice_labels.append(f"[vox{index}]")
        index += 1

    if not voice_labels:
        raise SystemExit("radio: no narration files exist. Run `python run.py stage narration --tts edge` first.")

    if len(voice_labels) == 1:
        filters.append(f"{voice_labels[0]}anull[vox]")
    else:
        filters.append(
            "".join(voice_labels) + f"amix=inputs={len(voice_labels)}:normalize=0:dropout_transition=0[vox]"
        )

    bed = _music_input(cfg, sb, music, music_file)
    if bed is not None:
        args += ["-i", str(bed)]
        fade_out = max(0.0, total - 2.0)
        filters.append(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={gain}dB,"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out:.3f}:d=2[mus]"
        )
        filters += [
            "[vox]asplit=2[vA][vB]",
            "[mus][vB]sidechaincompress=threshold=0.02:ratio=6:attack=300:release=1500[ducked]",
            f"[vA][ducked]amix=inputs=2:normalize=0,loudnorm=I={lufs}:TP={peak}:LRA=11,"
            f"alimiter=limit=0.95[aout]",
        ]
    else:
        filters.append(
            f"[vox]loudnorm=I={lufs}:TP={peak}:LRA=11,alimiter=limit=0.95[aout]"
        )

    cues: list[dict] = []
    ass_path = None
    if subtitles_on:
        cues = subtitles.build([s.shot for s in spans], spans, max_chars=max_chars)
        if cues:
            ass_path = subtitles.write_ass(
                cues, cfg.paths.stage_dir(STAGE) / f"{slug}-radio{tag}.ass",
                (width, height), cfg.subtitle_font(), max_chars,
            )

    vf = "setsar=1"
    if ass_path is not None:
        vf = f"subtitles={ass_path.name},setsar=1"
    filters.insert(0, f"[0:v]format=yuv420p,{vf}[v]")

    out = cfg.paths.media_dir("radio") / f"{slug}-radio{tag}-{ad}.mp4"
    proc.run(
        [
            *args,
            "-filter_complex", ";".join(filters),
            "-map", "[v]", "-map", "[aout]",
            "-t", f"{total:.3f}", "-r", fps,
            "-c:v", "libx264", "-preset", proc.PRESET[mode], "-crf", str(proc.CRF[mode]),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(out),
        ],
        cwd=ass_path.parent if ass_path is not None else None,
        label=f"radio{tag}:{ad}",
        log=log,
        stage=STAGE,
        unit=f"radio{tag}:{ad}",
        meta={"duration_s": round(total, 3), "music": music, "subtitles": bool(cues)},
    )
    info = proc.probe(out)
    srt = None
    if cues:
        srt = subtitles.write_srt(cues, cfg.paths.media_dir("radio") / f"{slug}-radio{tag}-{ad}.srt")

    share_path = None
    if share:
        share_path = out.with_suffix(".m4a")
        proc.run(
            ["-i", str(out), "-vn", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(share_path)],
            label=f"radio{tag}:m4a",
            log=log,
            stage=STAGE,
            unit=f"radio{tag}:m4a",
        )

    units = []
    for span in spans:
        unit = measured.get(span.id, {})
        units.append({
            "id": span.id,
            "start_s": round(span.start_s, 3),
            "end_s": round(span.end_s, 3),
            "narration_s": unit.get("duration_s"),
            "overflow_s": unit.get("overflow_s"),
            "text": span.shot["narration"]["text"],
            "subtitle": span.shot["narration"].get("subtitle", ""),
        })
    result = {
        "path": str(out.relative_to(cfg.paths.root)),
        "duration_s": round(float(info["duration_s"] or total), 2),
        "size": [info["width"], info["height"]],
        "music": music,
        "subtitles": str(srt.relative_to(cfg.paths.root)) if srt else None,
        "share": str(share_path.relative_to(cfg.paths.root)) if share_path else None,
        "provider": measured.get(spans[0].id, {}).get("provider") if spans else None,
        "units": units,
    }
    write_json(cfg.paths.stage_dir(STAGE) / f"index{tag}.json", result)
    return result
