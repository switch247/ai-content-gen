# The Heritage Short — a film pipeline in one repository

A 60–90 second short film, generated from a single JSON file, with narration in
Amharic, English subtitles, an original score, and an AI end card — exported in
9:16 and 16:9.

`storyboard.json` is the contract. Every stage reads it, writes its output, logs
every model call to `runs.jsonl`, and skips work whose inputs have not changed.

```bash
python run.py film
```

That one command is the whole pipeline. No `make`, no Node, no global ffmpeg.

---

## Status (honest, 26 November 2026)

The pipeline is **working end to end**. The *content* is a placeholder: the story
has not been chosen yet, so the film you can render today is a 70-second proof,
not a submission.

| Piece | State |
|---|---|
| `storyboard.json` | 8 shots, Amharic narration + English subs, schema-valid, **content marked `[PLACEHOLDER]`** |
| `schema/storyboard.schema.json` | validates the storyboard before every stage |
| `pipeline/` | all six stages: `script`, `keyframes`, `shots`, `music`, `narration`, `assemble` |
| Caching | content-addressed; a second run regenerated 0 images and 0 shot segments |
| `runs.jsonl` | real logged calls from a smoke test and three full runs |
| Keyframes | **17 real images** (1 character sheet + 8 shots × 2 aspects), median 10.4 s |
| Moving shots | **0 Wan clips, 16 Ken Burns fallbacks** — the GPU stage has not been run |
| Music | **placeholder pad only** — ACE-Step has not been run |
| Narration | **4 of 8 lines real Gemini TTS**, 4 fell back to silence on a quota error |
| Export | `outputs/media/film/placeholder-heritage-short-9x16.mp4` and `-16x9.mp4`, 70.0 s, subtitles burned, score ducked, −14 LUFS |

Read `HANDOFF.md` before touching anything: it lists what is verified, what is
still a placeholder, and the ranked next steps.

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
    audio/music/theme.wav                 chosen score
    cards/9x16/endcard.png                end card, drawn in code
    film/<slug>-9x16.mp4                  the deliverable
    film/<slug>-16x9.mp4
    film/<slug>-9x16.srt                  sidecar subtitles
    smoke/                                provider smoke-test artefacts
  state/                                  small JSON: indexes, timelines, Kaggle job manifests
  .cache/                                 content-addressed stage cache (not committed)
runs.jsonl                                one line per model call or cache hit
```

Generated media is gitignored because it can be rebuilt from `storyboard.json`.
The JSON in `outputs/state/` and `runs.jsonl` are committed: they are the
evidence for `COSTS.md` and `EXPERIMENTS.md`.

---

## Setup

Requirements: **Python 3.10+**. ffmpeg is not required globally — the
`imageio-ffmpeg` package provides a binary.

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

### The Cloudflare "user id" is the account id

Workers AI has no separate user id. The value you need is the **account id**:
the 32-character hex string in the dashboard URL, or `Account ID` on the
Workers AI page, or from `npx wrangler whoami`. Copy it into
`CLOUDFLARE_ACCOUNT_ID`. The API token must have *Workers AI → Read* at minimum.

---

## Commands

| Command | What it does |
|---|---|
| `python run.py film` | keyframes → shots → music → narration → assemble, both aspects |
| `python run.py film --aspects 9:16` | one aspect only |
| `python run.py film --final` | 1080p / 1920×1080 instead of draft sizes |
| `python run.py film --strict` | fail instead of falling back to stills/silence |
| `python run.py shot s03` | regenerate one shot (both aspects) and rebuild the film — the walkthrough command |
| `python run.py stage narration` | run one stage |
| `python run.py stage narration --only s01,s02` | run one stage for some shots |
| `python run.py validate` | schema, timings, narration fit, placeholder count |
| `python run.py summary` | measured calls, cache hits, latency, cost from `runs.jsonl` |
| `python run.py clean --cache` | drop the cache only (never `--all` while a draft is the only copy) |

Every command accepts `--final`, `--strict`, `--force` (ignore cache), `--only`.

---

## What a run costs

Everything here is inside a free tier, so **charged cost is $0.00**. The
list-price equivalent of the work logged so far is **$0.056**, almost all of it
the 17 keyframes. A full final render with real music and Wan clips is estimated
at under $1 list price and 1–3 GPU hours. Measured latency, quota facts and the
arithmetic are in `COSTS.md`; regenerate the tables with:

```bash
python tools/logstats.py
```

The binding constraint is **GPU time and queueing**, not money.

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
  runlog.py                   runs.jsonl writer + summary
  retry.py                    backoff that respects retryDelay
  proc.py                     ffmpeg helpers (Ken Burns, fit, concat)
  subtitles.py                .srt + .ass generation
  endcard.py                  end card drawn with Pillow
  imageops.py                 deterministic repair of letterboxed model output
  providers/
    cloudflare.py             FLUX.2 klein (multipart, reference images)
    gemini.py                 text + TTS (PCM wrapped to WAV)
    placeholder.py            silence / soft pad so a clone always renders
  stages/
    script.py keyframes.py shots.py music.py narration.py assemble.py
tools/logstats.py             the COSTS.md tables, from runs.jsonl
kaggle/README.md              the contract for the missing GPU notebook
docs: ARCHITECTURE.md DESIGN.md EXPERIMENTS.md FAILURES.md COSTS.md ETHICS.md HANDOFF.md
```

---

## How it works in one paragraph

`storyboard.json` is validated against the schema, then the shots are laid on a
timeline. **keyframes** generates the character sheet once and every shot still
against it (`input_image_1`), repairing letterboxed outputs in code.
**shots** uses a Wan clip if one exists for that shot and aspect, otherwise
turns the approved still into a Ken Burns shot — the choice is recorded per shot.
**music** uses a generated cue if present, otherwise a labelled placeholder pad.
**narration** makes one WAV per shot so re-takes are cheap. **assemble** conforms
each segment to the target aspect, concatenates, places the narration at each
shot start, ducks the score with `sidechaincompress`, burns subtitles, normalises
to −14 LUFS, appends the end card, and exports both aspect ratios.

---

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| `CLOUDFLARE_ACCOUNT_ID ... 404` | wrong id or token scope | use the hex id from the dashboard URL; token needs Workers AI permission |
| `required properties at '/' are 'multipart'` | Workers AI image endpoint is not JSON | already handled: `providers/cloudflare.py` posts multipart |
| `429 ... Generate content requests per day limit exceeded` | Gemini TTS free tier is **10 requests per day per model** | stop retrying; switch `GEMINI_TTS_MODEL` (each model has its own bucket) or wait for the reset shown in `retryDelay` |
| `finishReason: OTHER` with no audio | burst of TTS calls | spacing is 7 s in `config/pipeline.json` |
| `ffmpeg not found` | no system ffmpeg | `pip install imageio-ffmpeg`, or set `FFMPEG` in `.env` |
| white bars in a vertical frame | FLUX composed widescreen inside a vertical canvas | automatic: `imageops.repair` crops flat bands and logs `letterbox_removed` |
| narration runs past its shot | line too long for the slot | `python run.py validate` warns; shorten the line or lengthen the shot |

---

## Ethics and licences

Characters must be synthetic, or a consent record must exist in `ETHICS.md`
before anything of a real person is generated. Licences of every model and
output, the labelling plan, and the data-handling notes are in `ETHICS.md`.
The end card is part of the film and is generated by the pipeline, not by a
model.

## Documentation index

| File | What is in it |
|---|---|
| `ARCHITECTURE.md` | stage contracts, cache keys, retry and fallback policy, the ffmpeg graph |
| `DESIGN.md` | audience, intent, the shot list's reasons, the two user tests and their state |
| `EXPERIMENTS.md` | 6 experiments actually run, 4 planned, with evidence |
| `FAILURES.md` | the eight real blockers and what fixed them |
| `COSTS.md` | measured latency, GPU minutes, list-price equivalent, quota facts |
| `ETHICS.md` | consent, licences, labelling, private data |
| `HANDOFF.md` | current state, blockers, ranked next steps for the next agent |
