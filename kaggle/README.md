# Kaggle GPU Stage — Contract & Workflow

The GPU work is deliberately out-of-process. Wan 2.2 and ACE-Step are too heavy for a
laptop and too slow to sit inside `python run.py film`, so the pipeline writes a
**job manifest** and picks up the resulting files on the next run. That keeps the
local pipeline fast, resumable, and honest about what it did not do.

---

## 1. Local Pipeline → Kaggle

```bash
# 1. Generate job manifests from your storyboard
python run.py stage music     # writes outputs/state/kaggle/music_jobs.json
python run.py stage shots     # writes outputs/state/kaggle/video_jobs.json

# 2. Copy the repo to Kaggle (or `git clone` inside a Kaggle notebook)
#    The only files Kaggle needs are:
#      - kaggle/run_kaggle_gpu.py
#      - outputs/state/kaggle/*.json
#      - outputs/media/keyframes/9x16/*.png   (referenced by video_jobs.json)
```

---

## 2. On Kaggle (GPU)

### Option A: Interactive Notebook (recommended for first run)

```python
# Cell 1: Install deps (run once per session)
!pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cu121
!pip install -q diffusers transformers accelerate imageio[ffmpeg] pillow
!pip install -q git+https://github.com/ace-step/ACE-Step.git

# Cell 2: Dry-run to verify manifests
%run kaggle/run_kaggle_gpu.py --stage all --dry-run

# Cell 3: Generate music (ACE-Step) — ~1-2 min per cue, 3 candidates each
%run kaggle/run_kaggle_gpu.py --stage music

# Cell 4: Listen to candidates (optional)
import IPython.display as ipd
ipd.Audio("outputs/media/music/theme_cand0.wav")
ipd.Audio("outputs/media/music/theme_cand1.wav")
ipd.Audio("outputs/media/music/theme_cand2.wav")

# Cell 5: Choose your favourite candidate
%run kaggle/run_kaggle_gpu.py --stage music --choose theme=1

# Cell 6: Generate video (Wan 2.2) — ~5-10 min per shot on T4
%run kaggle/run_kaggle_gpu.py --stage video --shots s01,s03,s06  # pick 3-4 key shots

# Cell 7: Download outputs
!zip -r kaggle_outputs.zip outputs/media/audio/music outputs/media/video/9x16
```

### Option B: Script Job (for unattended runs)

```bash
# In Kaggle "New Script" → paste this, attach GPU, run
python kaggle/run_kaggle_gpu.py --stage all --shots s01,s03,s06,s10
# Download the generated `outputs/media/video/9x16/*.mp4` and `outputs/media/audio/music/*.wav`
```

---

## 3. Back to Local

```bash
# 1. Unzip the downloaded outputs into your repo root (preserves paths)
unzip kaggle_outputs.zip -d .

# 2. Ingest GPU minutes into runs.jsonl
python run.py ingest outputs/state/kaggle/music_report.json
python run.py ingest outputs/state/kaggle/video_report.json

# 3. Pick up the generated files
python run.py stage music      # uses generated .wav instead of placeholder pad
python run.py stage shots      # uses Wan clips instead of Ken Burns (primary aspect)
python run.py stage assemble --final  # re-render final film with real assets
```

---

## 4. Manifest Formats

### `music_jobs.json` (written by `stage music`)
```json
{
  "jobs": [
    {
      "id": "theme",
      "caption": "solo krar and soft cello...",
      "duration_s": 54.0,
      "bpm": 62,
      "key": "D minor",
      "seed": 7,
      "instrumental": true,
      "model": "ace-step-1.5",
      "output": "outputs/media/audio/music/theme.wav",
      "candidates": 3
    }
  ]
}
```

### `video_jobs.json` (written by `stage shots`)
```json
{
  "jobs": [
    {
      "shot": "s01",
      "aspect": "9:16",
      "keyframe": "outputs/media/keyframes/9x16/s01.png",
      "prompt": "mist drifts slowly, the small figure keeps walking away, camera holds still",
      "seed": 2101,
      "frames": 81,
      "fps": 24,
      "size": [704, 1280],
      "attempts": 2,
      "model": "wan2.2-ti2v-5b",
      "output": "outputs/media/video/9x16/s01.mp4"
    }
  ]
}
```

---

## 5. Report Formats (written by Kaggle runner, read by `ingest`)

### `music_report.json`
```json
{
  "tool": "acestep",
  "stage": "music",
  "model": "ace-step-1.5",
  "jobs": [
    {
      "id": "theme",
      "status": "ok",
      "seconds": 45.2,
      "gpu_minutes": 0.75,
      "attempts": 1,
      "model": "ace-step-1.5",
      "output": "outputs/media/audio/music/theme.wav",
      "candidates": [
        "outputs/media/audio/music/theme_cand0.wav",
        "outputs/media/audio/music/theme_cand1.wav",
        "outputs/media/audio/music/theme_cand2.wav"
      ]
    }
  ]
}
```

### `video_report.json`
```json
{
  "tool": "wan22",
  "stage": "shots",
  "model": "wan2.2-ti2v-5b",
  "jobs": [
    {
      "shot": "s01",
      "status": "ok",
      "seconds": 320.5,
      "gpu_minutes": 5.3,
      "attempts": 1,
      "model": "wan2.2-ti2v-5b",
      "output": "outputs/media/video/9x16/s01.mp4"
    }
  ]
}
```

---

## 6. Cost & Time Estimates (Kaggle T4 × 2)

| Task | VRAM | Time per unit | 3 cues / 4 shots |
|------|------|---------------|------------------|
| ACE-Step 1.5 (3 candidates) | ~4 GB | 60-90 s | 3-5 min |
| Wan 2.2 TI2V-5B (704×1280, 81f) | ~12 GB | 4-7 min | 16-28 min |

**Weekly budget:** ~30 GPU-hours on Kaggle free tier → plenty for this film.

---

## 7. Troubleshooting

| Symptom | Fix |
|---------|-----|
| `CUDA out of memory` | Reduce `size` to `[544, 960]`, or run shots one at a time with `--shots s01` |
| `ModuleNotFoundError: acestep` | `pip install git+https://github.com/ace-step/ACE-Step.git` |
| `ModuleNotFoundError: diffusers` | `pip install diffusers transformers accelerate` |
| Wan clip has wrong duration | The pipeline trims first 0.25s and holds last frame; verify `frames=81, fps=24` |
| Music too loud/quiet | Adjust `gain_db` in storyboard.json (-20 is default, -16 for featured moments) |
| `ingest` says "report not found" | Run Kaggle first, download zip, unzip at repo root |

---

## 8. What the Local Pipeline Expects

| File | Producer | Consumed by |
|------|----------|-------------|
| `outputs/media/video/9x16/<shot>.mp4` | Wan 2.2 on Kaggle | `stage shots` — used instead of Ken Burns if present |
| `outputs/media/audio/music/<cue>.wav` | ACE-Step on Kaggle | `stage music` — used instead of placeholder pad |

**File names must match the job IDs exactly.** A clip in the wrong directory is silently ignored and the shot falls back to Ken Burns; the only trace is `"source": "kenburns"` in `outputs/state/shots/index.json`.

---

## 9. Current Storyboard Music Cues

| Cue | Start | End | Duration | Purpose |
|-----|-------|-----|----------|---------|
| `theme` | 0.0s | 54.0s | 54.0s | Main bed under the walk and market |
| `turn` | 48.0s | 54.0s | 6.0s | Solo krar for the "two oranges" moment (overlaps theme) |

Both cues are `instrumental: true` with `gain_db` set so narration stays clear.