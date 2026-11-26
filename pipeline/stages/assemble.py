"""Stage 6 - assembly.

Cut to the narration, duck the score, burn the subtitles, normalise loudness,
add the end card, export both aspect ratios. All of it from storyboard.json.

Video is conformed shot by shot in the shots stage, so this file only has to
concatenate, mix and mux - which is why a changed shot never disturbs the rest.
"""

from __future__ import annotations

from pathlib import Path

from .. import endcard, proc, subtitles
from ..contract import film_duration, timeline, total_duration
from . import aspect_dir, music_path, narration_path, say, shots_dir, write_json

STAGE = "assemble"


def _audio_graph(cfg, sb: dict, aspects_unused=None) -> tuple[list, str]:
    """Return (extra ffmpeg inputs, filter_complex graph producing [aout])."""
    film = sb["film"]
    total = total_duration(sb)
    lead_ms = int(film.get("narration_lead_ms", cfg.render.get("narration_lead_ms", 150)))
    args: list = []
    filters: list = []
    voice_labels: list[str] = []
    index = 1

    for span in timeline(sb):
        path = narration_path(cfg, span.id)
        if not path.exists():
            continue
        args += ["-i", str(path)]
        delay = int(round(span.start_s * 1000)) + lead_ms
        filters.append(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay}:all=1[vox{index}]"
        )
        voice_labels.append(f"[vox{index}]")
        index += 1

    music_labels: list[str] = []
    for cue in sb["music"]["cues"]:
        path = music_path(cfg, cue["id"])
        if not path.exists():
            continue
        args += ["-i", str(path)]
        dur = float(cue["duration_s"])
        gain = cue.get("gain_db", cfg.render.get("music_gain_db", -20))
        offset = float(cue.get("offset_s", 0))
        chain = (
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        )
        if offset > 0:
            chain += f"atrim=start={offset:.3f},asetpts=PTS-STARTPTS,"
        chain += (
            f"atrim=end={dur:.3f},asetpts=PTS-STARTPTS,volume={gain}dB,"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0.0, dur - 2.0):.3f}:d=2"
        )
        start_ms = int(round(float(cue["start_s"]) * 1000))
        if start_ms > 0:
            chain += f",adelay={start_ms}:all=1"
        chain += f"[mus{index}]"
        filters.append(chain)
        music_labels.append(f"[mus{index}]")
        index += 1

    if voice_labels:
        if len(voice_labels) == 1:
            filters.append(f"{voice_labels[0]}anull[vox]")
        else:
            filters.append(
                "".join(voice_labels) + f"amix=inputs={len(voice_labels)}:normalize=0:dropout_transition=0[vox]"
            )
    else:
        args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        filters.append(f"[{index}:a]anull[vox]")
        index += 1

    if music_labels:
        if len(music_labels) == 1:
            filters.append(f"{music_labels[0]}anull[mus]")
        else:
            filters.append(
                "".join(music_labels) + f"amix=inputs={len(music_labels)}:normalize=0:dropout_transition=0[mus]"
            )
    else:
        args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        filters.append(f"[{index}:a]anull[mus]")
        index += 1

    lufs = cfg.render.get("loudness_lufs", -14)
    peak = cfg.render.get("true_peak_db", -1)
    filters += [
        "[vox]asplit=2[vA][vB]",
        "[mus][vB]sidechaincompress=threshold=0.05:ratio=3:attack=500:release=2000[ducked]",
        f"[vA][ducked]amix=inputs=2:normalize=0,loudnorm=I={lufs}:TP={peak}:LRA=11,"
        f"alimiter=limit=0.95[aout]",
    ]
    return args, ";".join(filters)


def run(cfg, sb: dict, log, aspects: list[str]) -> dict:
    film = sb["film"]
    slug = film["slug"]
    fps = int(film["fps"])
    mode = "final" if cfg.final else "draft"
    spans = timeline(sb)
    total = total_duration(sb)
    max_chars = int(cfg.render.get("subtitle_max_chars", 38))
    font = cfg.subtitle_font()
    cues = subtitles.build(sb["shots"], spans, max_chars=max_chars)
    shots_index_path = cfg.paths.stage_dir("shots") / "index.json"

    import json

    shots_index = json.loads(shots_index_path.read_text(encoding="utf-8")) if shots_index_path.exists() else {"units": {}}
    results: dict = {}

    for aspect in aspects:
        width, height = cfg.size(aspect)
        ad = aspect_dir(aspect)
        say(f"  assemble: {aspect} {width}x{height}")

        segments: list[Path] = []
        for span in spans:
            seg = shots_dir(cfg, aspect) / f"{span.id}.mp4"
            if not seg.exists():
                raise SystemExit(f"assemble: missing shot segment {seg}. Run the shots stage first.")
            segments.append(seg)

        card = endcard.build(
            cfg.paths.media_dir("cards", ad) / "endcard.png",
            (width, height),
            headline=film["end_card"]["headline"],
            subtext=film["end_card"].get("subtext", ""),
            footnote=film["end_card"].get("footnote", ""),
            title=film["title"],
        )
        card_seg = cfg.paths.media_dir("build", ad) / "endcard.mp4"
        proc.kenburns(card, card_seg, (width, height), float(film["end_card"]["duration_s"]), fps,
                      zoom=1.0, direction="in", mode=mode, fade_in=0.5,
                      log=log, stage=STAGE, unit=f"endcard:{ad}")
        segments.append(card_seg)

        silent = cfg.paths.media_dir("build", ad) / "silent.mp4"
        proc.concat(segments, silent, mode=mode, log=log, stage=STAGE, unit=f"concat:{ad}")

        ass = subtitles.write_ass(
            cues, cfg.paths.stage_dir(STAGE) / f"{slug}-{ad}.ass", (width, height), font, max_chars
        )
        srt = subtitles.write_srt(cues, cfg.paths.media_dir("film") / f"{slug}-{ad}.srt")

        extra_inputs, graph = _audio_graph(cfg, sb)
        fade_start = max(0.0, total - 0.8)
        vf = f"subtitles={ass.name},setsar=1,fade=t=out:st={fade_start:.3f}:d=0.8"

        out = cfg.paths.media_dir("film") / f"{slug}-{ad}.mp4"
        proc.run(
            [
                "-i", str(silent), *extra_inputs,
                "-filter_complex", f"[0:v]{vf}[v];{graph}",
                "-map", "[v]", "-map", "[aout]",
                "-t", f"{total:.3f}", "-r", fps,
                "-c:v", "libx264", "-preset", proc.PRESET[mode], "-crf", str(proc.CRF[mode]),
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(out),
            ],
            cwd=ass.parent,
        )

        info = proc.probe(out)
        results[aspect] = {
            "path": str(out.relative_to(cfg.paths.root)),
            "duration_s": round(float(info["duration_s"] or 0), 2),
            "size": [info["width"], info["height"]],
            "subtitles": str(srt.relative_to(cfg.paths.root)),
        }
        log.write(
            stage=STAGE, unit=f"film:{ad}", provider="ffmpeg", model="libx264+aac",
            status="ok", latency_ms=proc.LAST_ELAPSED_MS, outputs=[str(out)], kind="local",
            label=f"film:{ad}",
            duration_s=results[aspect]["duration_s"], size=results[aspect]["size"],
        )

        write_json(
            cfg.paths.stage_dir(STAGE) / f"timeline-{ad}.json",
            {
                "aspect": aspect,
                "size": [width, height],
                "fps": fps,
                "total_s": round(total, 3),
                "picture_s": round(film_duration(sb), 3),
                "shots": [
                    {
                        "id": span.id,
                        "start_s": round(span.start_s, 3),
                        "end_s": round(span.end_s, 3),
                        "source": shots_index["units"].get(f"{span.id}:{aspect}", {}).get("source", "unknown"),
                        "narration": str(narration_path(cfg, span.id).relative_to(cfg.paths.root)),
                        "reason": span.shot.get("reason", ""),
                    }
                    for span in spans
                ],
                "music_cues": sb["music"]["cues"],
                "end_card": {"start_s": round(total - float(film["end_card"]["duration_s"]), 3),
                             "duration_s": film["end_card"]["duration_s"]},
            },
        )

    write_json(cfg.paths.stage_dir(STAGE) / "index.json", results)
    return results
