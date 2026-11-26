#!/usr/bin/env python3
"""run_kaggle_gpu.py - Standalone GPU runner for Kaggle kernels.

Supports both interactive notebook execution and Kaggle script jobs.
Reads:
  - outputs/state/kaggle/music_jobs.json
  - outputs/state/kaggle/video_jobs.json
Writes:
  - outputs/media/audio/music/<cue>.wav
  - outputs/media/video/9x16/<shot>.mp4
  - outputs/state/kaggle/music_report.json
  - outputs/state/kaggle/video_report.json

Usage:
  python kaggle/run_kaggle_gpu.py --stage all
  python kaggle/run_kaggle_gpu.py --stage music
  python kaggle/run_kaggle_gpu.py --stage video --shots s01,s02
  python kaggle/run_kaggle_gpu.py --dry-run
  python kaggle/run_kaggle_gpu.py --choose theme=0  # pick candidate 0 for theme cue
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing required manifest: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# ACE-Step 1.5 music generation
# ---------------------------------------------------------------------------
def _load_ace_step(device: str = "cuda"):
    """Load ACE-Step model once per session."""
    import torch
    from acestep.pipeline_ace_step import ACEStepPipeline

    pipe = ACEStepPipeline.from_pretrained(
        "ACE-Step/ACE-Step-v1-3.5B",
        torch_dtype=torch.bfloat16,
        device_map="auto" if device == "cuda" else "cpu",
    )
    pipe.enable_model_cpu_offload()
    return pipe


def run_music(jobs_manifest: dict, dry_run: bool = False, choose: dict | None = None) -> dict:
    jobs = jobs_manifest.get("jobs", [])
    report_jobs = []
    print(f"\n[ACE-Step 1.5] Processing {len(jobs)} music job(s)...")

    pipe = None
    if not dry_run:
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"CUDA available: {torch.cuda.is_available()}, device: {device}")
            if device == "cuda":
                print(f"GPU: {torch.cuda.get_device_name(0)}")
            pipe = _load_ace_step(device)
        except Exception as exc:  # noqa: BLE001
            print(f"Warning: failed to load ACE-Step: {exc}")
            dry_run = True

    for job in jobs:
        cue_id = job["id"]
        out_path = ROOT / job["output"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        dur = job.get("duration_s", 60.0)
        seed = job.get("seed", 7)
        caption = job.get("caption", "")
        bpm = job.get("bpm", 62)
        key = job.get("key", "D minor")
        instrumental = job.get("instrumental", True)

        # Build prompt with metadata
        meta_parts = []
        if bpm:
            meta_parts.append(f"bpm={bpm}")
        if key:
            meta_parts.append(f"key={key}")
        if instrumental:
            meta_parts.append("instrumental")
        full_prompt = caption + (" [" + ", ".join(meta_parts) + "]" if meta_parts else "")

        started = time.perf_counter()
        candidates = 3  # generate 3, user picks one
        generated_paths = []

        if dry_run:
            print(f"  [DRY-RUN] music: {cue_id} (dur={dur}s, seed={seed})")
            status = "dry-run"
            gpu_minutes = 0.0
        else:
            print(f"  music: generating cue {cue_id} ({candidates} candidates)...")
            try:
                import torch
                torch.manual_seed(seed)
                for c in range(candidates):
                    c_seed = seed + c
                    torch.manual_seed(c_seed)
                    audio = pipe(
                        prompt=full_prompt,
                        duration=dur,
                        guidance_scale=3.0,
                        num_inference_steps=50,
                        generator=torch.Generator(device="cuda").manual_seed(c_seed),
                    ).audios[0]
                    # audio is (channels, samples) at 44.1kHz
                    import torchaudio
                    c_path = out_path.with_stem(f"{out_path.stem}_cand{c}")
                    torchaudio.save(str(c_path), audio.cpu(), 44100)
                    generated_paths.append(str(c_path.relative_to(ROOT)))
                    print(f"    candidate {c}: {c_path.name}")
                status = "ok"
            except Exception as exc:  # noqa: BLE001
                print(f"    ERROR: {exc}")
                status = "error"
                generated_paths = []
            gpu_minutes = round((time.perf_counter() - started) / 60.0, 3)

        # If user chose a candidate, copy it to the final output path
        chosen_path = None
        if choose and cue_id in choose and generated_paths:
            idx = int(choose[cue_id])
            if 0 <= idx < len(generated_paths):
                src = ROOT / generated_paths[idx]
                import shutil
                shutil.copy2(src, out_path)
                chosen_path = str(out_path.relative_to(ROOT))
                print(f"  -> chose candidate {idx} -> {out_path.name}")

        report_jobs.append({
            "id": cue_id,
            "status": status,
            "seconds": round(time.perf_counter() - started, 2),
            "gpu_minutes": gpu_minutes,
            "attempts": 1,
            "model": job.get("model", "ace-step-1.5"),
            "output": chosen_path or str(out_path.relative_to(ROOT)),
            "candidates": generated_paths,
        })

    report = {
        "tool": "acestep",
        "stage": "music",
        "model": "ace-step-1.5",
        "jobs": report_jobs,
    }
    report_path = ROOT / "outputs" / "state" / "kaggle" / "music_report.json"
    write_json(report_path, report)
    print(f"Wrote music report to {report_path.relative_to(ROOT)}")
    return report


# ---------------------------------------------------------------------------
# Wan 2.2 TI2V-5B video generation
# ---------------------------------------------------------------------------
def _load_wan(device: str = "cuda"):
    """Load Wan 2.2 TI2V pipeline once per session."""
    import torch
    from diffusers import WanPipeline

    pipe = WanPipeline.from_pretrained(
        "Wan-AI/Wan2.2-TI2V-5B",
        torch_dtype=torch.bfloat16,
        device_map="auto" if device == "cuda" else "cpu",
    )
    pipe.enable_model_cpu_offload()
    return pipe


def run_video(jobs_manifest: dict, wanted_shots: set[str] | None = None, dry_run: bool = False) -> dict:
    jobs = jobs_manifest.get("jobs", [])
    report_jobs = []
    print(f"\n[Wan 2.2 TI2V-5B] Processing video jobs...")

    pipe = None
    if not dry_run:
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"CUDA available: {torch.cuda.is_available()}, device: {device}")
            if device == "cuda":
                print(f"GPU: {torch.cuda.get_device_name(0)}")
            pipe = _load_wan(device)
        except Exception as exc:  # noqa: BLE001
            print(f"Warning: failed to load Wan 2.2: {exc}")
            dry_run = True

    for job in jobs:
        shot_id = job.get("shot")
        if wanted_shots and shot_id not in wanted_shots:
            continue

        out_path = ROOT / job["output"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        keyframe_path = ROOT / job["keyframe"]
        prompt = job.get("prompt", "gentle natural movement, camera static")
        seed = job.get("seed", 2101)
        frames = job.get("frames", 81)
        fps = job.get("fps", 24)
        size = job.get("size", [704, 1280])

        started = time.perf_counter()

        if dry_run:
            print(f"  [DRY-RUN] video: {shot_id} (keyframe={keyframe_path.name}, frames={frames}, seed={seed})")
            status = "dry-run"
            gpu_minutes = 0.0
        else:
            print(f"  video: generating shot {shot_id} with Wan 2.2...")
            try:
                import torch
                from PIL import Image

                init_image = Image.open(keyframe_path).convert("RGB")
                init_image = init_image.resize((size[0], size[1]), Image.LANCZOS)

                torch.manual_seed(seed)
                video_frames = pipe(
                    image=init_image,
                    prompt=prompt,
                    negative_prompt="text, watermark, logo, distorted, blurry, low quality",
                    num_frames=frames,
                    height=size[1],
                    width=size[0],
                    num_inference_steps=30,
                    guidance_scale=5.0,
                    generator=torch.Generator(device="cuda").manual_seed(seed),
                ).frames[0]  # list of PIL Images

                # Save as MP4
                import imageio
                imageio.mimsave(str(out_path), video_frames, fps=fps, codec="libx264", quality=8)
                status = "ok"
            except Exception as exc:  # noqa: BLE001
                print(f"    ERROR: {exc}")
                status = "error"
            gpu_minutes = round((time.perf_counter() - started) / 60.0, 3)

        report_jobs.append({
            "shot": shot_id,
            "status": status,
            "seconds": round(time.perf_counter() - started, 2),
            "gpu_minutes": gpu_minutes,
            "attempts": 1,
            "model": job.get("model", "wan2.2-ti2v-5b"),
            "output": str(out_path.relative_to(ROOT)),
        })

    report = {
        "tool": "wan22",
        "stage": "shots",
        "model": "wan2.2-ti2v-5b",
        "jobs": report_jobs,
    }
    report_path = ROOT / "outputs" / "state" / "kaggle" / "video_report.json"
    write_json(report_path, report)
    print(f"Wrote video report to {report_path.relative_to(ROOT)}")
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Kaggle GPU runner for ACE-Step 1.5 and Wan 2.2")
    parser.add_argument("--stage", choices=["music", "video", "all"], default="all")
    parser.add_argument("--shots", help="Comma-separated subset of shot IDs (e.g. s01,s02)")
    parser.add_argument("--dry-run", action="store_true", help="Validate manifests and output dummy reports")
    parser.add_argument("--choose", help="Pick candidate for cue: --choose theme=0", action="append")
    args = parser.parse_args()

    choose = {}
    if args.choose:
        for pair in args.choose:
            k, v = pair.split("=")
            choose[k] = v

    music_manifest_path = ROOT / "outputs" / "state" / "kaggle" / "music_jobs.json"
    video_manifest_path = ROOT / "outputs" / "state" / "kaggle" / "video_jobs.json"

    if args.stage in ("music", "all"):
        if music_manifest_path.exists():
            music_jobs = load_json(music_manifest_path)
            run_music(music_jobs, dry_run=args.dry_run, choose=choose)
        else:
            print(f"Warning: {music_manifest_path} not found. Run 'python run.py stage music' first.")

    if args.stage in ("video", "all"):
        if video_manifest_path.exists():
            video_jobs = load_json(video_manifest_path)
            wanted = {s.strip() for s in args.shots.split(",")} if args.shots else None
            run_video(video_jobs, wanted_shots=wanted, dry_run=args.dry_run)
        else:
            print(f"Warning: {video_manifest_path} not found. Run 'python run.py stage shots' first.")

    return 0


if __name__ == "__main__":
    sys.exit(main())