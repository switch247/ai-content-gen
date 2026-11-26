# Experiments

Hypothesis → change → result. Six were run for real; four are specified but not
run, and are marked **PLANNED** so nobody mistakes them for evidence.

Every number below comes from `runs.jsonl` or from a file in `outputs/`.
`python tools/logstats.py` regenerates the summary tables.

---

## E1 — Workers AI needs multipart, not JSON

**Hypothesis.** The Workers AI image endpoint accepts a JSON body like most of
Cloudflare's text models, so `{"prompt": ...}` is enough.

**Change.** Posted JSON to
`/accounts/<id>/ai/run/@cf/black-forest-labs/flux-2-klein-4b`.

**Result.** `400 Bad input: required properties at '/' are 'multipart'`. Switched
to `multipart/form-data` with `prompt`, `width`, `height`, and the same call
returned a 1024×1024 JPEG in 6.7 s.

**Evidence.** `runs.jsonl` smoke rows; the working implementation is
`pipeline/providers/cloudflare.py`.

**Lesson.** "It is a REST API" does not mean "it takes JSON". Read the model's
own schema (`/ai/models/schema?model=...`) before writing the adapter.

---

## E2 — Per-aspect keyframes are affordable

**Hypothesis.** The service will ignore `width`/`height` and return a fixed
1024×1024 image, forcing a crop to reach 9:16 and 16:9.

**Change.** Same prompt and seed at three sizes: default, 768×1344, 720×1280.

**Result.** All three honoured exactly: 1024×1024, 768×1344, 720×1280. File sizes
varied (428 KB, 450 KB, 269 KB) and latency stayed 5.3–6.7 s.

**Consequence.** The pipeline generates keyframes natively in both aspects
(576×1024 and 1024×576 in draft, 768×1344 and 1344×768 final) instead of
cropping one master.

**Evidence.** `outputs/media/keyframes/9x16/*.png` (576×1024) and
`.../16x9/*.png` (1024×576); `runs.jsonl` `keyframes` rows carry the requested
width and height in `params`.

---

## E3 — A reference image holds identity across a scene change

**Hypothesis.** Re-describing the character in every prompt will drift; passing
the character sheet as `input_image_1` will hold the face.

**Change.** Generated a studio portrait, then re-rendered the same person in a
market street, passing the portrait as `input_image_1` with a prompt that never
describes her face.

**Result.** The face, age, hairline and expression survived a complete change of
scene, light and wardrobe. The mustard shawl did **not** survive — the model
replaced it with a floral dress — so wardrobe must be named explicitly in the
shot prompt when it matters.

**Consequence.** One sheet per character in `media/refs/`, passed to every shot
that lists that character. The style block and the wardrobe description are
repeated in shot prompts.

**Evidence.** `outputs/media/refs/grandmother.png` versus
`outputs/media/keyframes/9x16/s03.png` and `s07.png` — same person, both aspects.

**Limitation.** This was checked by eye, not measured. A face-embedding distance
would make it an actual measurement; that is a stretch goal, not a claim.

---

## E4 — Letterboxed model output is cheaper to repair than to re-roll

**Hypothesis.** If the prompt asks for a vertical frame, the model will fill it.

**Change.** Nothing at first: shot 7 at 9:16 was generated with the standard
prompt plus "vertical portrait framing".

**Result.** The model composed a 16:9 scene and filled the top and bottom of the
576×1024 canvas with white. Two more attempts were not made — a repair was
cheaper and deterministic.

**Consequence.** `pipeline/imageops.py` finds rows and columns that are both
flat (σ < 5) and extreme (mean > 235 or < 18), crops them if at least 25 % of the
frame survives, and reports `letterbox_removed: true` in the run log. The prompt
also gained "full-bleed vertical photograph, no borders, no white bars" for 9:16.

**Evidence.** `outputs/media/keyframes/9x16/s07.png` is now cropped;
`runs.jsonl` keyframes rows carry a `repair` object with `source_size` and
`result_size`.

**Trade-off.** The repair is a heuristic. It would fail on a genuinely white
background; the 25 % floor is what stops it from eating the picture. A better
answer is a model with reliable aspect control, or generating at 16:9 and
outpainting to vertical.

---

## E5 — TTS failures are quota, not content

**Hypothesis.** Amharic text is what made Gemini TTS return `finishReason: OTHER`.

**Change.** Replayed the failing line three ways: plain Amharic, styled Amharic,
and English.

**Result.** All three succeeded, so the text was innocent. The same line failed
again minutes later with `429`, and the full error body is explicit:

```
metric: generativelanguage.googleapis.com/generate_content_free_tier_requests
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 10
model: gemini-2.5-flash-tts
retryDelay: 3457s
```

So the free tier is **10 requests per day per model**, not per minute, and the
three automatic retries on each failing line burned the day's allowance.

**Consequence.** Three code changes:

1. `retry.py` reads `retry_after` from the provider error and waits that long
   (capped at 90 s) instead of hammering.
2. `narration.py` leaves 7 s between TTS calls (`render.tts_spacing_s`).
3. A failed line falls back to silence and logs `status: "placeholder"` instead
   of killing the run; `--strict` restores the hard failure.

**Evidence.** 25 narration error rows in `runs.jsonl`, each with the attempt
number; 4 lines with real audio (`state/narration/index.json`, durations 2.8–4.7 s
versus the 2.3–2.7 s of the silent estimates).

**Not yet tried:** `gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts` are
separate model ids with, presumably, separate daily buckets. That is the fastest
unblock and the first item in `HANDOFF.md`.

---

## E6 — Content-addressed caching removes almost all of a re-run

**Hypothesis.** Hashing model id, prompt, seed, size and reference-image bytes
will let a second run skip every unchanged unit.

**Change.** Ran the full pipeline twice without touching `storyboard.json`.

**Result.** Second run: **0 of 17 keyframes** and **0 of 16 shot segments**
regenerated; 17 and 16 cache hits respectively. Wall time 69 s, almost all of it
assembly. The first pass cost about 3 minutes of image generation (17 × 10.4 s
median).

**Evidence.** `runs.jsonl` rows with `"cached": true`; `python run.py summary`
shows 17 cached in `keyframes` and 16 in `shots`.

**Lesson.** Cache the *bytes you depend on*, not the path — hashing the character
sheet is what makes "change the face, regenerate every shot that uses her"
automatic.

---

## E7 — Ken Burns versus Wan 2.2 for the same shot (PLANNED)

**Hypothesis.** For slow, contemplative shots a Ken Burns move is
indistinguishable from image-to-video at phone size, and costs nothing.

**Change.** Take s01 and s03, render both ways at 540×960, put them in a blind
A/B, and ask five people which feels "more like film".

**Measure.** Preference, plus GPU minutes per accepted clip and the number of
attempts before a clip is usable.

**Why it matters.** It decides the GPU budget: 16 clips is several hours of T4.

---

## E8 — Two native keyframe sets versus one square master (PLANNED)

**Hypothesis.** Generating keyframes natively per aspect (current design) gives
better composition than cropping a square master, at twice the image cost.

**Change.** Generate the same eight shots both ways. Compare (a) subject size in
frame, (b) how often the 16:9 crop loses the subject, (c) image spend.

**Measure.** Three raters, blind, plus a count of re-generations needed per shot.

---

## E9 — Gemini 2.5 Flash TTS versus 3.8 Flash TTS on Amharic (PLANNED)

**Hypothesis.** The newer TTS family pronounces Amharic names and places better,
and has its own free daily quota.

**Change.** Same eight lines through both models, same voice where the name
exists.

**Measure.** A native speaker rates pronunciation 1–5 per line, blind; plus
latency, characters per second, and whether either model drops a line.

**Why it matters.** This is the single highest-value experiment for the film
itself: narration quality is most of the experience.

---

## E10 — Three ACE-Step candidates, chosen blind (PLANNED)

**Hypothesis.** A sparse krar-and-cello cue at ~62 BPM will sit under narration
better than a fuller arrangement, and three candidates are enough to find one.

**Change.** Generate three candidates from the same cue caption with different
seeds, normalise to the same loudness, and listen at low volume under the real
narration.

**Measure.** Which one is audible as "music" without masking a single word; write
down the reason for the choice, not just the winner.

**Evidence to keep.** The three WAVs, the chosen seed, and the sentence explaining
the choice belong in this file and in `runs.jsonl`.
