# Handoff

Written 26 November 2026, 17:30 EAT. Read this before changing anything.

The pipeline runs end to end and has produced the **"Two Oranges"** film (70.3s)
in both aspect ratios at 1080p. The story, narration, and music are real — not
placeholders. The only remaining GPU work is Wan 2.2 video clips.

## 1. What is true right now

| Claim | Evidence |
|---|---|
| `python run.py film` runs all 7 stages and exports both aspects | `outputs/media/film/gondar-two-oranges-9x16.mp4`, `-16x9.mp4`, both 70.3s, 1080×1920 / 1920×1080 |
| The storyboard is validated before every stage | `schema/storyboard.schema.json`, `pipeline/contract.py`; `python run.py validate` |
| Caching regenerates only what changed | 21/21 keyframe and 20/20 segment cache hits on re-run; ~60s wall time |
| Retries, backoff and fallbacks work | Gemini TTS → edge-tts fallback on 429; music asset fallback; logged in `runs.jsonl` |
| Every model call + ffmpeg encode is logged | `runs.jsonl`, ~200+ rows; `python run.py summary` |
| Reference conditioning preserves identity | `outputs/media/refs/grandmother.png` vs `keyframes/*/s03.png`, `s07.png` |
| Workers AI honours `width`/`height` | `EXPERIMENTS.md` E2 |
| No secret is committed | `.env` gitignored; `.env.example` empty; `doctor` masks keys |
| ffmpeg needs no global install | `imageio-ffmpeg` 7.1 |

Verified live today: Cloudflare image ≈ 10.4 s median with reference image,
Gemini text ≈ 1.0 s, Gemini TTS ≈ 3.6 s/line (fallback edge-tts ≈ 1.5 s/line).

## 2. What is not true, and must not be claimed

* **No moving shots.** 0 Wan clips. All 20 segments are Ken Burns moves over
  stills. The GPU stage produced job manifests only; `kaggle/run_kaggle_gpu.py` ready.
* **ffmpeg duration is now measured.** `latency_ms` logged for `kind: local` in `runs.jsonl`.
* **No Kaggle notebook run yet.** `kaggle/run_kaggle_gpu.py` + `kaggle/README.md` ready.

## 3. The one fact that will save you an hour

**Gemini TTS free tier is 10 requests per day per model, not per minute.**

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 10
model: gemini-2.5-flash-tts
retryDelay: 3457s
```

Pipeline now handles this automatically: **Gemini TTS → edge-tts fallback on 429**.

* Each model id has its own daily bucket: `gemini-2.5-flash-preview-tts`,
  `gemini-2.5-pro-preview-tts`, `gemini-3.1-flash-tts-preview`,
  `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`.
* Default TTS is now `edge` with automatic `gemini` fallback.
* Set `GEMINI_TTS_MODEL=gemini-3.8-flash-tts` in `.env` for the recommended model.

## 4. Current film state

**Film**: "Two Oranges" — 70.3s (67.3s picture + 3s end card), 10 beats
- **Keyframes**: 21 real images (1 sheet + 10 shots × 2 aspects) @ 1080p
- **Shots**: 20 Ken Burns segments (10 per aspect) @ 1080p
- **Music**: 70.5s looped `tizita.mp3` → `theme.wav`, `offset_s: 9`, gain +4dB, from `assets/music/`
- **Narration**: 10/10 lines real TTS (edge-tts `am-ET-MekdesNeural`, all fit slots)
- **Timing**: Auto-adjusted via `adjust-timing` stage (0.3s buffer, min 1.5s); wrote `storyboard.adjusted.json`
- **Music offset**: `offset_s: 9` skips 9s intro of `theme.wav`
- **s01 narration delay**: `lead_ms: 1500` (1.5s silence before narration)
- **Export**: 1080p both aspects, 70.3s, subs burned, music ducking, −14 LUFS

## 5. User tests status

**Test 1 (Radio cut): COMPLETED 26 Nov 2026**
- 3 participants (2 Amharic-native, 1 non-speaker)
- Feedback: mostly positive; only request was background music
- Action taken: added background music (ACE-Step krar+cello, 70.5s, offset_s: 9, gain +4dB)
- Recorded in `DESIGN.md` with participant feedback and storyboard diff

**Test 2 (Near-final cut): PENDING**
- Protocol in `DESIGN.md` — same 3 people + new viewers, phone, vertical, sound on
- Awaiting participants

## 6. Ranked next steps

### 1. Generate Wan 2.2 clips (GPU)

```bash
# On Kaggle (see kaggle/README.md):
python kaggle/run_kaggle_gpu.py --stage video --shots s01,s03,s06,s08,s10
# Download outputs, then:
python run.py ingest outputs/state/kaggle/video_report.json
python run.py stage shots --final
python run.py stage assemble --final
```

### 2. User tests (DESIGN.md)

- Test 2: Near-final cut on phone → 3 people, record in `DESIGN.md`

### 3. Final render & deliver

```bash
python run.py film --final --strict
# Upload with platform AI label, write post, record walkthrough
```

---

## Rules for the next agent

* **Do not run `python run.py clean --all`** — it deletes the only rendered draft. `--cache` is safe.
* **Never commit `.env`**. If a key is pasted into a doc or a log line, rotate it.
* **Do not fabricate user-test notes.** The rubric asks for two tests with three people each. The protocol is in `DESIGN.md`; run it or leave it empty.
* **Consent before generation** for any real face or voice. `ETHICS.md`.
* **Final renders use `--strict`**. A silently missing narration line is worse than a failed run.
* **One change at a time.** Every experiment gets a row in `EXPERIMENTS.md` with the command, the seed and the result — the cache makes comparison cheap.
* **Update the docs when the numbers change.** `runs.jsonl` is the source of truth; `COSTS.md` and `README.md` quote it.