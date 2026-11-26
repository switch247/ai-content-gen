# Kaggle stage — what the notebooks must do

The GPU work is deliberately out of process. Wan 2.2 and ACE-Step are too heavy
for a laptop and too slow to sit inside a pipeline run, so the pipeline writes a
**job manifest** and picks up the resulting files on the next run. That keeps
`python run.py film` fast, resumable and honest about what it did not do.

No notebook is committed yet. This file is the contract it must satisfy.

## Inputs the pipeline writes

| File | Written by | Contents |
|---|---|---|
| `outputs/state/kaggle/video_jobs.json` | `pipeline/stages/shots.py` | one job per shot: keyframe path, motion prompt, seed, frames, fps, size, attempts, model, output path |
| `outputs/state/kaggle/music_jobs.json` | `pipeline/stages/music.py` | one job per cue: caption, duration, bpm, key, seed, instrumental flag, output path |

Both are plain JSON with a `jobs` array and paths relative to the repository
root. Read them, do not hard-code shot lists.

## Outputs the pipeline reads

| File | Producer | Consumed by |
|---|---|---|
| `outputs/media/video/9x16/<shot>.mp4` | Wan 2.2 notebook | `stage shots` — used instead of Ken Burns if present |
| `outputs/media/video/16x9/<shot>.mp4` | optional second pass | `stage shots` |
| `outputs/media/audio/music/<cue>.wav` | ACE-Step notebook | `stage music` — used instead of the placeholder pad |

File names must match the job ids exactly. A clip in the wrong directory is
silently ignored and the shot falls back to Ken Burns; the only trace is
`"source": "kenburns"` in `outputs/state/shots/index.json`.

## Music first (cheaper, bigger quality jump)

ACE-Step 1.5, MIT licence, ~4 GB VRAM, seconds per candidate.

1. Load the model once per session; generate **three candidates per cue** with
   different seeds.
2. Use the manifest fields, not the caption alone: `bpm`, `key`, `duration_s`
   and `instrumental` belong in the model's metadata fields, not the caption.
3. Normalise all three to the same loudness before auditioning, otherwise you
   are choosing the loudest.
4. Download the chosen one as `<cue>.wav`, 44.1 or 48 kHz, stereo.
5. Write the seed, the candidates and one sentence of justification into
   `EXPERIMENTS.md` E10 and into `runs.jsonl` (`stage: "music"`,
   `provider: "kaggle"`, `gpu_minutes`).

## Video second (expensive)

Wan 2.2 TI2V-5B, Apache 2.0, 704×1280 for the vertical primary aspect.

1. Use the keyframe as the first frame. Do **not** paste the keyframe prompt into
   the motion prompt: the image already holds the subject, so the prompt is only
   motion, camera and light (`shots[].motion.prompt`).
2. Keep clips short and the movement gentle. One movement per shot.
3. At most 2 attempts per shot, then fall back to Ken Burns and log why.
4. 81 frames at 24 fps ≈ 3.4 s; the assembly stage trims the first 0.25 s and
   holds the last frame to fill the slot.
5. Write `attempts`, `seed`, `gpu_minutes` and the accepted file name into
   `runs.jsonl` with `provider: "kaggle"`.

## Draft/queue discipline

* Draft at 480p, batch jobs, and leave the session running while you do something
  else. Kaggle gives roughly 30 GPU hours a week; the queue is the constraint.
* Save each clip to the output directory as soon as it is accepted — Kaggle
  sessions time out and lose unsaved state.
* Zip the `outputs/media/video` and `outputs/media/audio/music` folders at the
  end of a session and download them; do not rely on the notebook staying alive.

## What to record for COSTS.md

Per accepted clip: wall-clock minutes from job start to file saved, resolution,
attempts, and whether it was kept. The `gpu_minutes` field in `runs.jsonl` exists
for this; `COSTS.md` currently says 0 GPU minutes because none of this has run.
