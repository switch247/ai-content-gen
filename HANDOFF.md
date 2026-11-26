# Handoff

Written 26 November 2026, 17:30 EAT. Read this before changing anything.

The pipeline runs end to end and has produced the **"Two Oranges"** film (99.4s)
in both aspect ratios at 1080p. The story, narration, and music are real — not
placeholders. The only remaining GPU work is Wan 2.2 video clips.

## 1. What is true right now

| Claim | Evidence |
|---|---|
| `python run.py film` runs all 7 stages and exports both aspects | `outputs/media/film/gondar-two-oranges-9x16.mp4`, `-16x9.mp4`, both 99.4s, 1080×1920 / 1920×1080 |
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
model: gemini-2.5-flash-tts / gemini-3.8-flash-tts
retryDelay: 3457s
```

Pipeline now handles this automatically: **Gemini TTS → edge-tts fallback on 429**.

* Each model id has its own daily bucket: `gemini-2.5-flash-preview-tts`,
  `gemini-2.5-pro-preview-tts`, `gemini-3.1-flash-tts-preview`,
  `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`.
* Default TTS is now `gemini` with automatic `edge` fallback.
* Set `GEMINI_TTS_MODEL=gemini-3.8-flash-tts` in `.env` for the recommended model.

## 4. Current film state

**Film**: "Two Oranges" — 99.4s (96.4s picture + 3s end card), 10 shots
- **Keyframes**: 21 real images (1 sheet + 10 shots × 2 aspects) @ 1080p
- **Shots**: 20 Ken Burns segments (10 per aspect) @ 1080p
- **Music**: 109s looped `tizita.mp3` → `theme.wav`, `offset_s: 9`, gain +4dB, from `assets/music/`
- **Narration**: 10/10 lines real TTS (s01: Gemini `gemini-3.8-flash-tts`, s02-s10: edge-tts fallback)
- **Timing**: Auto-adjusted via `adjust-timing` stage (0.3s buffer); wrote `storyboard.adjusted.json`
- **Music offset**: `offset_s: 9` skips 9s intro of `theme.wav`
- **s01 narration delay**: `lead_ms: 1500` (1.5s silence before narration)
- **Export**: 1080p both aspects, 99.4s, subs burned, music ducking, −14 LUFS

## 5. Ranked next steps

### 1. Generate Wan 2.2 clips (GPU)

```bash
# On Kaggle (see kaggle/README.md):
python kaggle/run_kaggle_gpu.py --stage video --shots s01,s03,s06,s10
# Download outputs, then:
python run.py ingest outputs/state/kaggle/video_report.json
python run.py stage shots --final
python run.py stage assemble --final
```

### 2. User tests (DESIGN.md)

- Test 1: Radio cut (`python run.py radio --share`) → 3 people, record in `DESIGN.md`
- Test 2: Near-final cut on phone → 3 people, record in `DESIGN.md`

### 3. Final render & deliver

```bash
python run.py film --final --strict
# Upload with platform AI label, write post, record walkthrough
```

5. Choose the story. Replace `storyboard.json`: title, logline, audience, intent,
   the eight narration lines in Amharic, English subtitles, prompts, reasons.
   Keep 8–12 shots and 60–90 s.
6. If the story is a relative's, fill the consent block in `ETHICS.md` **first**.
7. `python run.py validate`, then `python run.py film` (new keyframes will
   generate: ~3 min).
8. Radio cut and test 1. Show it to three people; record answers in `DESIGN.md`;
   change the storyboard.

### Hours 3–6 — music and motion on Kaggle

9. ACE-Step first. It is cheap and the quality jump is larger than Wan's.
   Build the notebook from `kaggle/README.md`, generate three candidates per cue,
   choose one, drop it at `outputs/media/audio/music/theme.wav`, and write the
   choice into `EXPERIMENTS.md` E10.
10. Wan 2.2 for 3–4 shots only, at 704×1280, primary aspect. Put clips in
    `outputs/media/video/9x16/`, then `python run.py stage shots`. The stage
    picks them up and trims the first 0.25 s.
11. Record GPU minutes in `runs.jsonl` (the `gpu_minutes` field already exists)
    and update `COSTS.md`.

### Hours 6–8 — the marks that are still unwritten

12. Test 2: near-final cut, three people, record in `DESIGN.md`.
13. `python run.py film --final --strict` → 1080×1920 and 1920×1080.
14. Write the report (audience, what changed, hardest problem, one practice that
    helped and one that did not, ceiling work, what is next).
15. Record the 5-minute walkthrough: architecture, one hard decision, then
    `python run.py shot s03` live. That command regenerates exactly two keyframes,
    two segments, one narration line and both exports — show the log lines.
16. Post with the platform's AI label on, and write the post yourself.

## 5. Known defects, in priority order

1. **No radio-cut command.** `DESIGN.md` test 1 needs narration over black. Add
   `python run.py radio` (≈20 lines in `assemble.py`: concatenate narration WAVs
   with 0.5 s gaps, black video, burn subtitles). Highest design-thinking value
   per line of code.
2. **ffmpeg time is unmeasured.** Time `proc.run` and write `latency_ms` in the
   stage logs. `COSTS.md` needs it for full marks.
3. **TTS retry ladder can hang ~5 minutes.** Fail fast when `retry_after > 120`.
4. **`loudnorm` is single-pass.** Two-pass is more accurate; both are acceptable.
5. **16:9 is stills-only when Wan runs.** Either pay for a second GPU pass or
   state the trade-off in the report (E8 is the experiment).
6. **Wan clips are silently ignored if named wrong.** The stage looks for
   `outputs/media/video/<9x16|16x9>/<shot>.mp4`; anything else falls back to
   Ken Burns without an error, only a `source` field in the index.
7. **`missing_placeholder` counts `_comment`** — fixed in this pass, but check
   `python run.py validate` reports 15, not 16.

## 6. Rules for the next agent

* **Do not run `python run.py clean --all`.** It deletes the only rendered draft.
  `--cache` is safe.
* **Never commit `.env`.** If a key is pasted into a doc or a log line, rotate it.
* **Do not fabricate user-test notes.** The rubric asks for two tests with three
  people each. The protocol is in `DESIGN.md`; run it or leave it empty.
* **Consent before generation** for any real face or voice. `ETHICS.md`.
* **Final renders use `--strict`.** A silently missing narration line is worse
  than a failed run.
* **One change at a time.** Every experiment gets a row in `EXPERIMENTS.md` with
  the command, the seed and the result — the cache makes comparison cheap.
* **Update the docs when the numbers change.** `runs.jsonl` is the source of
  truth; `COSTS.md` and `README.md` quote it.

## 7. Where the content decisions live

* Story, prompts, timings, reasons → `storyboard.json`
* Audience, intent → `DESIGN.md` (top)
* Model choice and prices → `config/pipeline.json`
* Style, wardrobe, negative prompt → `film.style_block`, `film.negative_prompt`
  and the per-shot prompt (wardrobe must be named explicitly — a reference image
  preserves the face, not the clothes; `EXPERIMENTS.md` E3)

## 8. One-paragraph summary if you only read one thing

`storyboard.json` is validated, then keyframes (FLUX.2 klein, reference-conditioned,
letterbox-repaired), shots (Wan clip if present, otherwise Ken Burns), music
(ACE-Step cue if present, otherwise a placeholder pad), narration (Gemini TTS, one
WAV per shot, 7 s spacing, silence fallback) and assembly (ffmpeg: concat, place
narration, duck the score, burn `.ass` subtitles, −14 LUFS, end card, both
aspects) run in that order, each logging to `runs.jsonl` and caching by content
hash. It already renders a complete 70-second draft. It needs a story, a voice
track, a score and the two user tests before it is a submission.
