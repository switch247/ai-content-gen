# The Heritage Short: Two Oranges

**Vertical film (9:16):** https://drive.google.com/file/d/1lwxW2II8Iza5y4PjCM158Ef1Q73hgkGf/view?usp=sharing  
**Horizontal film (16:9):** https://drive.google.com/file/d/1x0LTmnCo9DzujAHOYyc1KlTybQZH1vgZ/view?usp=sharing

## Summary
A 70-second short film generated from a single `storyboard.json`, with Amharic narration, English subtitles, original score, and AI end card — exported in 9:16 and 16:9. One command runs the whole pipeline:

```bash
python run.py film
```

---

## Motivation

**The Circle That Doesn't Close**

A woman walks a road at dawn. Seventy seconds later, she walks the same road at dusk. The castle stands. The oranges are eaten. One orange had no name. The camera lingers on the empty road.

I used to need closure — the perfect ending, the tied bow, the lesson learned. This story refuses to close. The second orange has no name. The road doesn't care. The castle stands. And somehow that's more honest than any ending I could write. Life doesn't resolve; it just keeps walking.

**Why it matters:** I used to need closure — the perfect ending, the tied bow, the lesson learned. This story refuses to close. The second orange has no name. The road doesn't care. The castle stands. And somehow that's more honest than any ending I could write. Life doesn't resolve; it just keeps walking.

**One thing I learned:** The most honest stories don't end. They just stop, leaving you standing on the road, holding an orange with no name, realizing the circle was never meant to close — it was meant to be walked.

---

## Status (honest, 26 November 2026)

The pipeline is **working end to end** with the "Two Oranges" story.

| Piece | State |
|-------|-------|
| `storyboard.json` | **10 shots**, "Two Oranges" story, Amharic narration + English subs, schema-valid |
| `schema/storyboard.schema.json` | validates storyboard before every stage; supports `offset_s` for music |
| `pipeline/` | **7 stages**: `keyframes`, `music`, `narration`, `adjust-timing`, `shots`, `assemble` (+ `radio`, `check-script`) |
| Caching | content-addressed; re-runs reuse cached keyframes/shots/narration |
| `runs.jsonl` | every model call + ffmpeg encode logged with latency, cost, GPU minutes |
| Keyframes | **21 real images** (1 character sheet + 10 shots × 2 aspects) @ 1080p |
| Moving shots | **0 Wan clips, 20 Ken Burns fallbacks** — GPU stage not run |
| Music | **1 ACE-Step track** (looped `tizita.mp3` → `theme.wav`, 70.5s, `offset_s: 9`) from `assets/music/` |
| Narration | **10/10 lines real TTS** (edge-tts `am-ET-MekdesNeural`, Gemini fallback) |
| Timing | Auto-adjusted via `adjust-timing` stage (0.3s buffer, min 1.5s) |
| Export | `gondar-two-oranges-9x16.mp4` / `-16x9.mp4` @ 1080p, 70.3s, subs burned, music ducking, −14 LUFS |

Read `HANDOFF.md` before touching anything: it lists what is verified, what is still placeholder, and the ranked next steps.

---

## What the run produces

```
outputs/
  media/
    refs/grandmother.png                  character sheet (identity anchor)
    keyframes/9x16/s01.png ...            one approved still per shot per aspect
    keyframes/16x9/s01.png ...
    shots/9x16/s01.mp4 ...                one segment per shot per aspect
    audio/narration/s01.wav ...           one narration file per shot
    audio/music/theme.wav                 chosen score (from assets/music/ or generated)
    cards/9x16/endcard.png                end card, drawn in code
    film/<slug>-9x16.mp4                  the deliverable
    film/<slug>-16x9.mp4
    film/<slug>-9x16.srt                  sidecar subtitles
    smoke/                                provider smoke-test artefacts
  state/                                  small JSON: indexes, timelines, Kaggle job manifests
  .cache/                                 content-addressed stage cache (not committed)
runs.jsonl                                one line per model call or cache hit + ffmpeg encodes
storyboard.adjusted.json                  auto-written after adjust-timing (review changes)
```

Generated media is gitignored because it can be rebuilt from `storyboard.json`.
The JSON in `outputs/state/` and `runs.jsonl` are committed: they are the evidence for `COSTS.md` and `EXPERIMENTS.md`.

---

## Setup

Requirements: **Python 3.10+**. ffmpeg is not required globally — the `imageio-ffmpeg` package provides a binary.

```bash
python -m pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

Fill in `.env` (never committed):

| Variable | Where to get it | Free tier |
|---|---|---|
| `GEMINI_API_KEY` | <https://aistudio.google.com/apikey> | yes |
| `CLOUDFLARE_ACCOUNT_ID` | the hex string in any Cloudflare dashboard URL: `https://dash.cloudflare.com/<ACCOUNT_ID>/...` | — |
| `CLOUDFLARE_API_TOKEN` | Cloudflare dashboard → Workers & Pages → Workers AI → *Use REST API* | daily image allowance |
| `KAGGLE_API_TOKEN` | Kaggle → Account → API → *Create New Token* | ~30 GPU h/week |

Check it:

```bash
python run.py doctor     # keys present, providers reachable, ffmpeg version, placeholder count
python run.py smoke      # one real call to each provider, logged to runs.jsonl
```

### The Cloudflare "account id" is the account id

Workers AI has no separate user id. The value you need is the **account id**: the 32-character hex string in the dashboard URL, or `Account ID` on the Workers AI page, or from `npx wrangler whoami`. Copy it into `CLOUDFLARE_ACCOUNT_ID`. The API token must have *Workers AI → Read* at minimum.

---

## Commands

| Command | What it does |
|---|---|
| `python run.py film` | keyframes → music → narration → adjust-timing → shots → assemble (both aspects) |
| `python run.py film --aspects 9:16` | one aspect only |
| `python run.py film --final` | 1080p instead of draft sizes |
| `python run.py film --strict` | fail instead of falling back |
| `python run.py shot s03` | regenerate one shot (both aspects) and rebuild the film — the walkthrough command |
| `python run.py stage narration` | run one stage |
| `python run.py stage shots --only s01,s02` | regenerate specific shots |
| `python run.py radio` | black-screen radio cut for Test 1 |
| `python run.py radio --share` | also writes `.m4a` to forward to testers |
| `python run.py radio --print-script` | text, slots, estimates; no network |
| `python run.py check-script` | back-translation + slot fit for Amharic |
| `python run.py ingest <report.json>` | fold Kaggle GPU minutes into runs.jsonl |
| `python run.py summary` | measured latency and cost from runs.jsonl |
| `python run.py clean --cache` | drop the cache only (never `--all` while a draft is the only copy) |

Every command accepts `--final`, `--strict`, `--force` (ignore cache), `--only` (comma-separated shot ids).

---

## What a run costs

Everything here is inside a free tier, so **charged cost is $0.00**. The list-price equivalent of the work logged so far is **$0.056**, almost all of it the 17 keyframes. A full final render with real music and Wan clips is estimated at under $0.10 charged and ≈ $3 list-price equivalent. The binding constraint is **GPU time and queueing**, not money.

Measured latency, GPU minutes, list-price equivalent and quota facts are in `COSTS.md`; regenerate the tables with:

```bash
python tools/logstats.py
python run.py summary
```

---

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| `CLOUDFLARE_ACCOUNT_ID ... 404` | wrong id or token scope | use the hex id from the dashboard URL; token needs Workers AI permission |
| `required properties at '/' are 'multipart'` | Workers AI image endpoint is not JSON | already handled: `providers/cloudflare.py` posts multipart |
| `429 ... Generate content requests per day limit exceeded` | Gemini TTS free tier is **10 requests per day per model** | stop retrying; switch `GEMINI_TTS_MODEL` (each model has its own bucket) or wait for reset shown in `retryDelay` |
| `finishReason: OTHER` with no audio | burst of TTS calls | spacing is 7 s in `config/pipeline.json` |
| `ffmpeg not found` | no system ffmpeg | `pip install imageio-ffmpeg`, or set `FFMPEG` in `.env` |
| white bars in a vertical frame | FLUX composed widescreen inside vertical canvas | automatic: `imageops.repair` crops flat bands and logs `letterbox_removed` |
| narration runs past its shot | line too long for the slot | `python run.py validate` warns; shorten the line or lengthen the shot |

---

## Repository layout

```
run.py                        one entry point
storyboard.json               the contract
brief.md                      template for `python run.py stage script`
schema/storyboard.schema.json JSON Schema, validated before every run
config/pipeline.json          model ids, sizes, prices, TTS spacing
pipeline/
  cli.py                      commands, stage orchestration
  contract.py                 load, validate, timeline, hashing
  cache.py                    content-addressed cache
  proc.py                     ffmpeg helpers (Ken Burns, fit, concat)
  retry.py                    exponential backoff + retry_after
  runlog.py                   runs.jsonl writer + summary
  subtitles.py                .srt + .ass generation
  endcard.py                  end card drawn with Pillow
  imageops.py                 deterministic letterbox repair
  providers/
    cloudflare.py             FLUX.2 klein (multipart, reference images)
    gemini.py                 text + TTS (PCM → WAV)
    edge.py                   edge-tts (free, no key, Amharic voices)
    placeholder.py            silence / soft pad
  stages/
    keyframes.py              character sheet + per-shot keyframes (reference conditioning)
    shots.py                  Ken Burns or Wan clip; writes video_jobs.json
    music.py                  ACE-Step cue or asset fallback; writes music_jobs.json
    narration.py              one WAV per shot; edge-tts default, Gemini fallback
    adjust_timing.py          auto-adjust shot durations to narration; writes storyboard.adjusted.json
    assemble.py               ffmpeg concat, duck, burn subs, loudnorm, end card
    radio.py                  black-screen radio cut for Test 1
    script.py                 brief.md → storyboard.draft.json (Gemini text)
  kaggle/
    run_kaggle_gpu.py         Wan 2.2 / ACE-Step runner for Kaggle GPU
    README.md                 Kaggle workflow contract
tools/logstats.py             regenerates COSTS.md tables from runs.jsonl
config/pipeline.json          model ids, sizes, prices
storyboard.json               the contract (validated before every stage)
schema/storyboard.schema.json JSON Schema
kaggle/README.md              Kaggle GPU contract
runs.jsonl                    one line per model call / cache hit / ffmpeg encode
outputs/state/                small JSON: indexes, timelines, Kaggle manifests
outputs/media/                generated media (gitignored)
assets/music/theme.wav        default project music (copied to output on build)
requirements.txt              Python deps
.env.example                  template for secrets
```

---

## Documentation index

| File | What is in it |
|---|---|
| `ARCHITECTURE.md` | stage contracts, cache keys, retry/fallback policy, the ffmpeg graph, aspect strategy |
| `DESIGN.md` | audience, intent, per-shot reasons, the two user tests and their state |
| `EXPERIMENTS.md` | 10 experiments (6 run, 4 planned) with hypothesis → change → result |
| `FAILURES.md` | 8 real blockers (quota, memory, consistency, language) and how they were fixed |
| `COSTS.md` | measured latency, GPU minutes, list-price equivalent, quota facts |
| `ETHICS.md` | consent template, licences, labelling plan, data handling |
| `HANDOFF.md` | current state, ranked next steps, rules for the next agent |
| `kaggle/README.md` | Kaggle GPU contract: local → cloud → local workflow |
| `report.md` | reflection and learning from audience, practices tested, curiosity work |

---

## Ethics and licences

Characters must be synthetic, or a consent record must exist in `ETHICS.md` before anything of a real person is generated. Licences of every model and output, the labelling plan, and the data-handling notes are in `ETHICS.md`. The end card is part of the film and says *Made with AI* in every export.

The end card is part of the film and is generated by the pipeline, not by a model.

---

## Repository rules

* **Do not run `python run.py clean --all`** — it deletes the only rendered draft. `--cache` is safe.
* **Never commit `.env`**. If a key is pasted into a doc or a log line, rotate it.
* **Do not fabricate user-test notes.** The rubric asks for two tests with three people each. The protocol is in `DESIGN.md`; run it or leave it empty.
* **Consent before generation** for any real face or voice. `ETHICS.md`.
* **Final renders use `--strict`**. A silently missing narration line is worse than a failed run.
* **One change at a time.** Every experiment gets a row in `EXPERIMENTS.md` with the command, the seed and the result — the cache makes comparison cheap.
* **Update the docs when the numbers change.** `runs.jsonl` is the source of truth; `COSTS.md` and `README.md` quote it.

---

## One-paragraph summary if you only read one thing

`storyboard.json` is validated, then keyframes (FLUX.2 klein, reference-conditioned, letterbox-repaired), shots (Wan clip if present, otherwise Ken Burns), music (ACE-Step cue if present, otherwise a placeholder pad), narration (Gemini TTS, one WAV per shot, 7 s spacing, silence fallback) and assembly (ffmpeg: concat, place narration, duck the score, burn `.ass` subtitles, −14 LUFS, end card, both aspects) run in that order, each logging to `runs.jsonl` and caching by content hash. It already renders a complete 70-second film. It needs a story, a voice track, a score and the two user tests before it is a submission.