# Architecture

The repository is a small studio: one contract, seven stages, one log. Each stage
can be run alone, and each unit of work is cached by the hash of everything that
can change it.

```
                    storyboard.json  (validated against schema/)
                           |
    script ------> (draft only, never overwrites the contract)
                           |
    keyframes --> refs/*.png, keyframes/<aspect>/<shot>.png
                           |
    shots ------> shots/<aspect>/<shot>.mp4        (Wan clip if present, else Ken Burns)
                           |
    music ------> audio/music/<cue>.wav            (ACE-Step output if present, else asset fallback, else placeholder)
                           |
    narration --> audio/narration/<shot>.wav       (one file per shot, Gemini TTS + edge fallback)
                           |
    adjust-timing --> storyboard.adjusted.json     (auto-adjust shot durations to fit narration)
                           |
    assemble ---> film/<slug>-9x16.mp4, film/<slug>-16x9.mp4, .srt
                           |
                       runs.jsonl                  (one line per model call, cache hit, or ffmpeg encode)
```

## 1. The contract

`storyboard.json` is the only state shared between stages. No stage writes back
into it. Its shape is fixed by `schema/storyboard.schema.json` and enforced by
`pipeline/contract.py` before any stage runs.

What the contract carries, and why:

| Field | Used by | Reason |
|---|---|---|
| `film.style_block`, `negative_prompt` | keyframes | the fixed look, appended to every prompt so the style cannot drift |
| `film.voice`, `voice_style`, `voice_edge` | narration | one voice for the whole film, with per-line/provider override |
| `film.end_card` | assemble | the AI label is a deliverable, not a post-production afterthought |
| `characters[].sheet_prompt` | keyframes | one identity anchor per character, generated once |
| `shots[].keyframe.characters` | keyframes | which sheet images are passed as `input_image_1..n` |
| `shots[].duration_s` | shots, assemble, adjust-timing | the slot length every segment is conformed to; auto-adjusted |
| `shots[].narration.text/subtitle` | narration, assemble, adjust-timing | one WAV per shot, subtitles built from the same text; timing measured |
| `shots[].motion.prompt` | shots | motion and camera only; the keyframe already holds the subject |
| `shots[].fallback` | shots | the per-shot Ken Burns parameters |
| `shots[].reason` | humans, `outputs/state/assemble/timeline-*.json` | why the shot exists |
| `music.cues[]` | music, assemble | caption, duration, gain, `offset_s`, start and end of each cue |

Semantic checks that the schema cannot express live in `contract.check_semantics`:
unique ids, character references that resolve, primary aspect declared,
picture length in the 60–90 s window, music coverage, narration characters per
second against shot length. Warnings do not stop a draft; a schema error does.

`python run.py validate` prints the timeline and every warning.

## 2. Stage contracts

| Stage | Reads | Writes | Model |
|---|---|---|---|
| `script` | `brief.md` | `storyboard.draft.json` | Gemini text |
| `keyframes` | character sheets, shots, style block | `media/refs/*.png`, `media/keyframes/<a>/<shot>.png` | FLUX.2 klein via Workers AI |
| `shots` | keyframes, any existing Wan clip | `media/shots/<a>/<shot>.mp4`, `state/kaggle/video_jobs.json` | Wan 2.2 (on Kaggle) or ffmpeg |
| `music` | music cues | `media/audio/music/<cue>.wav`, `state/kaggle/music_jobs.json` | ACE-Step (on Kaggle) or asset fallback / placeholder |
| `narration` | narration lines | `media/audio/narration/<shot>.wav` | Gemini TTS (default) → edge-tts fallback on 429 |
| `adjust-timing` | narration index, storyboard | `storyboard.adjusted.json` (review), adjusted durations in memory | pipeline logic (0.3s buffer) |
| `assemble` | segments, WAVs, cues, subtitles | `media/film/*.mp4`, `.srt`, `state/assemble/*` | ffmpeg only |

Stages never call each other. The CLI (`pipeline/cli.py`) is the only place that
knows the order.

**New stage: `adjust-timing`** (runs after `narration`, before `shots`)
- Reads `outputs/state/narration/index.json` for actual narration durations
- Compares each shot's `duration_s` vs actual narration length
- If narration overflows or underfills, sets `duration_s` to `narration_dur + 0.3s` buffer (minimum 1.5s)
- Updates music cue `duration_s` and `end_s` to match picture duration
- Writes `storyboard.adjusted.json` for review
- Uses adjusted durations for the rest of the pipeline run

## 3. Caching

`pipeline/cache.py` is content-addressed:

```
key = sha256({model id, prompt, seed, size, reference-image hashes, prompt version})[:20]
dir = outputs/.cache/<stage>/<unit>/<key>/
```

* **No timestamp, no run id** in the key, so the same storyboard always resolves
  to the same key.
* **Reference images are hashed by bytes**, not by path: editing the character
  sheet invalidates every shot that used it, which is the behaviour you want.
* **`PROMPT_VERSION`** is bumped when the prompt template changes, so a prompt
  change is a deliberate cache invalidation.
* **Publish on hit.** A cache hit still writes the file back to its canonical
  path under `outputs/media/`, so the outputs directory is always inspectable
  without reading the cache.
* **Hits are logged** with `"cached": true` and `latency_ms: 0`, so the saving is
  visible in `runs.jsonl` rather than implied.

Measured effect: a second full run regenerated **0 of 21 keyframes** and
**0 of 20 shot segments**, and finished in ~60 s. The first pass took roughly
5 minutes. `python run.py shot s03` changes one prompt and regenerates one
keyframe, one segment and one narration line.

## 4. Failure handling

`pipeline/retry.py` retries with exponential backoff and jitter, up to N
attempts. It reads `retry_after` from provider errors, so a Gemini `RetryInfo`
delay is respected instead of hammered. Every failed attempt is a line in
`runs.jsonl` with `status: "error"` and the attempt number.

The fallback ladder, in order:

| Failure | Fallback | Visible where |
|---|---|---|
| Image call fails 3× | run aborts — a shot with no keyframe has nothing to fall back to | `runs.jsonl` errors, non-zero exit |
| Wan clip missing or GPU quota gone | Ken Burns from the approved keyframe | `state/shots/index.json` `"source": "kenburns"` |
| Music cue missing | `assets/music/<cue>.wav` → placeholder pad, logged `status: "placeholder"` | `runs.jsonl` |
| TTS fails or quota exhausted | Gemini → edge-tts → silence of estimated line length | `runs.jsonl` + `state/narration/index.json` |
| Letterboxed image returned | deterministic crop in `imageops.repair` | `runs.jsonl` `letterbox_removed: true` |

`--strict` turns every fallback into a hard failure, which is how the final
render should be produced: a film with silent lines must not be mistaken for a
finished one.

## 5. Assembly

`pipeline/stages/assemble.py` builds a per-aspect timeline, conforms segments,
then runs a single ffmpeg command with one filter graph:

```
[0:v] subtitles=<slug>-<aspect>.ass, setsar=1, fade=t=out:st=<end-0.8>:d=0.8  -> [v]

[narration_i:a] aresample=48000, stereo, adelay=<shot_start+lead_ms>  -> voice_i
                                                                      |
                                                            amix (normalize=0) -> [vox]
                                                                      |
                                                          asplit=2 -> [vA] [vB]

[music:a] aresample=48000, stereo, atrim, volume=<cue gain>,
          fades, adelay=<cue start>                                -> [mus]

[mus][vB] sidechaincompress=threshold=0.05:ratio=3:attack=500:release=2000 -> [ducked]
[vA][ducked] amix=inputs=2:normalize=0, loudnorm=I=-14:TP=-1:LRA=11, alimiter -> [aout]

-map [v] -map [aout] -c:v libx264 -c:a aac -movflags +faststart
```

**Music `offset_s`**: The `offset_s` field in a music cue skips the first N seconds
of the audio file before mixing (e.g., `offset_s: 9` skips a 9-second intro).
Implemented via `atrim=start=N` in the ffmpeg filter chain.

**Per-shot narration delay**: The `lead_ms` field in a shot's narration object
delays that shot's narration start (e.g., `lead_ms: 1500` adds 1.5s of silence
before the narration begins). Default is `film.narration_lead_ms` (150ms).

Why this shape:

* **One encode for picture, one for sound.** Segments are already conformed, so
  the final pass only concatenates, burns and mixes.
* **Narration is placed by absolute time**, not concatenated, so a re-take does
  not shift the cut.
* **The score is sidechain-compressed by the voice**, which is the standard
  ducking recipe; the music is already 20 dB down before the compressor.
* **Subtitles are burned from an `.ass` file built in code**, with line length,
  font size and bottom margin computed from the frame size — no text inside
  generated images.
* **The end card is a Pillow image**, rendered at the target size, so both
  aspects get legible type without asking a model to spell.

Known approximations, recorded rather than hidden:

* `loudnorm` is single-pass. Two-pass is more accurate; it is a planned change,
  not a claim.
* ffmpeg wall time is recorded in `runs.jsonl` (`latency_ms` for `kind: local`).
* The 16:9 cut is built from separately generated 16:9 keyframes and Ken Burns
  moves. When Wan clips exist they are rendered for the primary aspect only, so
  the secondary aspect stays on stills until a second GPU pass is paid for.

## 6. Two aspects, one storyboard

`film.primary_aspect` decides which aspect gets the expensive moving shots.
Keyframes are generated natively in both aspects (measured: Workers AI honours
`width`/`height`), and every prompt asks for centred framing with headroom,
so one still works in the other crop.

The alternative — generate one square master and crop — was rejected for now
because it either upscales the vertical from 810 px wide or throws away the
composition. That trade-off is E8 in `EXPERIMENTS.md`, still to be measured.

## 7. Secrets and determinism

* `.env` is gitignored; `.env.example` is committed with empty values.
* No module prints a key. `doctor` prints `config.mask()` output only.
* FFmpeg stages are deterministic: same inputs, same output, so a cached render
  can be trusted and a re-run can be compared.
* Model stages are only reproducible when the provider honours the seed. Seeds
  are sent and logged, but Workers AI does not guarantee seed-stable output; the
  cache, not the seed, is what makes re-runs cheap.

## 7. Extending it

* **New provider**: implement a function with the same signature as
  `cloudflare.generate_image` or `gemini.synthesize`, return `(bytes, meta)`
  where `meta` has `latency_ms`, then branch in the stage. Logging and caching
  come for free.
* **New stage**: add a module in `pipeline/stages/`, give it `run(cfg, sb, log, ...)`,
  write an index under `outputs/state/<stage>/`, add it to `STAGE_ORDER`.
* **New language**: change `film.narration_language` and the narration text.
  Nothing in the code is language-specific except the TTS voice support — see
  `FAILURES.md` F4 for what breaks first.