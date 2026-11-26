# Handoff

Written 26 November 2026, 10:05 EAT. Read this before changing anything.

The pipeline runs end to end and has produced a 70-second draft in both aspect
ratios. The **content is a placeholder**. The highest-value work left is
documentation, narration and the real story — not more code.

## 1. What is true right now

| Claim | Evidence |
|---|---|
| `python run.py film` runs all six stages and exports both aspects | `outputs/media/film/placeholder-heritage-short-9x16.mp4`, `-16x9.mp4`, both 70.0 s, 540×960 / 960×540 |
| The storyboard is validated before every stage | `schema/storyboard.schema.json`, `pipeline/contract.py`; `python run.py validate` |
| Caching regenerates only what changed | 17/17 keyframe and 16/16 segment cache hits on the second run; 69 s wall time |
| Retries, backoff and fallbacks work | 25 logged TTS errors, run still completed; `FAILURES.md` F4 |
| Every model call is logged | `runs.jsonl`, 115 rows; `python run.py summary` |
| Reference conditioning preserves identity | `outputs/media/refs/grandmother.png` vs `keyframes/*/s03.png`, `s07.png` |
| Workers AI honours `width`/`height` | `EXPERIMENTS.md` E2 |
| No secret is committed | `.env` gitignored; `.env.example` empty; `doctor` masks keys |
| ffmpeg needs no global install | `imageio-ffmpeg` 7.1 |

Verified live today: Cloudflare image ≈ 10.4 s median with a reference image,
Gemini text ≈ 1.0 s, Gemini TTS ≈ 3.6 s per line.

## 2. What is not true, and must not be claimed

* **The film is not finished.** Title, logline, audience, narration and prompts
  all contain `[PLACEHOLDER]`. 15 fields, by design.
* **No user tests have happened.** `DESIGN.md` specifies the radio cut and the
  near-final test, with questions. Neither was run. Do not write them up as if
  they were.
* **No moving shots.** 0 Wan clips. All 16 segments are Ken Burns moves over
  stills. The GPU stage produced job manifests only.
* **No original score.** One placeholder pad. ACE-Step has not been run.
* **Half the narration is silent.** 4 of 8 lines have real audio; the rest are
  silence of the estimated length. The draft film is therefore *not* a valid
  submission.
* **No Kaggle notebook exists.** `pipeline/stages/shots.py` writes
  `outputs/state/kaggle/video_jobs.json` and `music_jobs.json`; `kaggle/README.md`
  specifies what the notebook must do.
* **ffmpeg duration is not measured.** `latency_ms: 0` on local stages. `COSTS.md`
  says so.

## 3. The one fact that will save you an hour

**Gemini TTS free tier is 10 requests per day per model, not per minute.**

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 10
model: gemini-2.5-flash-tts
retryDelay: 3457s
```

An earlier note in this project said "10 per minute" — that was wrong and it cost
a day's narration. Consequences:

* Do not retry a TTS 429. It will not clear inside your session.
* **Each model id has its own daily bucket.** Available today:
  `gemini-2.5-flash-preview-tts`, `gemini-2.5-pro-preview-tts`,
  `gemini-3.1-flash-tts-preview`, `gemini-3.8-flash-tts`,
  `gemini-3.8-flash-lite-tts`. Try `gemini-3.8-flash-tts` first — it is also the
  model the brief recommends.
* Write and review all narration text **before** spending a single call.
* Set `GEMINI_TTS_MODEL=gemini-3.8-flash-tts` in `.env`, then:
  `python run.py stage narration`.

## 4. Ranked next steps

### Hour 1 — unblock narration (no code)

1. `GEMINI_TTS_MODEL=gemini-3.8-flash-tts` in `.env`.
2. `python run.py stage narration` → expect 8 real lines, ~7 s apart.
3. Listen to all eight. If a line is wrong, fix the text in `storyboard.json`
   and re-run only that line: `python run.py stage narration --only s04`.
4. `python run.py film` → the draft now has a complete voice track.

### Hours 2–3 — the real story (this is the actual assignment)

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
