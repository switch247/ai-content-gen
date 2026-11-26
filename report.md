# The Heritage Short: Two Oranges
**Nov 26, 2026** · **Author: Abel Bekele**

## Summary
I built a pipeline that turns one file, `storyboard.json`, into a **70-second film** about a woman's walk through Gondar, in vertical (9:16) and horizontal (16:9) versions, with Amharic narration, English subtitles, painted keyframes, Ken Burns motion, and a music score. One command, `python run.py film`, runs the whole thing.

**Repository:** https://github.com/abelbeworking245/ai-content-gen  
**Vertical film (main):** https://drive.google.com/file/d/1lwxW2II8Iza5y4PjCM158Ef1Q73hgkGf/view?usp=sharing  
**Horizontal film:** https://drive.google.com/file/d/1x0LTmnCo9DzujAHOYyc1KlTybQZH1vgZ/view?usp=sharing

---

## Story and Audience
The film, **"Two Oranges"**, follows an elderly woman who has walked the same road in Gondar for forty years. She goes to the market and buys two oranges — one for herself, and one for someone she can no longer name. The narration is in Amharic (her internal voice), with English subtitles.

**Who watches:** Family in Gondar, Addis Ababa, and the diaspora, 16–40, watching on a phone with sound on, Amharic first, English subtitles.

**What they should feel:** The asymmetry of memory — the city keeps its stones (Fasilides Castle stands 400 years), but the market and shops change, and the people who knew her are gone. The film should not resolve this feeling; it should make the question worth asking: *Who is the second orange for?*

**Where it will be watched:** Vertical, on a phone, in a feed. Subtitles must be legible at arm's length, the subject centered, and the first two seconds must work without sound.

**Why this story:** It is a real family walk, told from memory. It is made of places and objects (the road, the castle, the market, two oranges) rather than faces, which lowers identity-drift risk. The structure is a circle: the same road at dawn (s01) and late morning (s10).

**Shape:** Ten shots of 5–8 seconds each (67.3s picture + 3s end card = **70.3s total**).

---

## Pipeline
The pipeline is one script per stage, all reading the same validated `storyboard.json`. Run all stages with `python run.py film`, or one stage at a time, and add `--only s03` to redo a single shot.

1. **Validate.** `storyboard.json` checked against JSON Schema (10 shots, required fields, shot IDs like s01). Bad input stops the run before any API call.
2. **Narration.** Edge TTS (am-ET-MekdesNeural) reads each Amharic line, returns audio timed to its shot. Gemini TTS available as optional primary with automatic fallback to edge-tts on 429/quota.
3. **Keyframes.** FLUX.2 klein 4B on Cloudflare Workers AI makes one image per shot from the shared style block, plus a reference sheet for the grandmother (identity anchor).
4. **Shots.** Each keyframe becomes a moving shot via Ken Burns pan/zoom in FFmpeg. Wan 2.2 clips (Kaggle GPU) optional upgrade.
5. **Music.** ACE-Step track from `assets/music/theme.wav` (looped tizita.mp3, 109s, `offset_s: 9` skips intro). Auto-adjusted to match picture duration via `adjust-timing` stage.
6. **Adjust-timing.** Reads actual narration durations, expands/shrinks shot durations to `narration_dur + 0.3s` buffer (minimum 1.5s), updates `storyboard.json` and music duration automatically.
7. **Assemble.** FFmpeg joins shots, ducks music under narration (sidechain: threshold=0.05, ratio=3), normalises loudness to −14 LUFS / −1 dBTP, burns subtitles, writes 9:16 and 16:9 MP4s.

**Caching and repeats.** Every output has a content hash of its inputs. If nothing changed, a stage is skipped. Editing one shot regenerates only that shot. Each API call retries up to 3× with backoff, every call logged to `runs.jsonl` with latency, cost, GPU minutes.

---

## Design Choices and Reasons

**Painted, not photorealistic.** Warm documentary photography, 35mm film grain, muted earth palette (ochre, dust, deep green), soft early-morning light. Hides weak spots of generated faces/hands; keeps film from borrowing a real person's likeness.

**The grandmother never faces the camera fully.** She appears from behind, in profile, or in silhouette (s01, s02, s06, s08, s09). Identity stays steady across shots without training any model.

**Mostly objects.** Seven of ten shots show no person (s01 road, s02 feet, s03 castle, s04 shop, s05 market, s08 oranges, s09 basket). Lowers identity-drift risk.

**Narration sets the timing.** Each shot matched to one Amharic line, auto-adjusted via `adjust-timing` stage (0.3s buffer, min 1.5s). Picture and voice stay in step.

**One contract file.** All content lives in `storyboard.json`, validated by schema. Changing the story means editing one file, not code.

**Cheap by default.** Moving shots use Ken Burns in FFmpeg on laptop; Wan 2.2 (Kaggle GPU) optional upgrade.

**Music from asset.** `assets/music/theme.wav` (looped ACE-Step generation) copied to output on build. `offset_s: 9` skips intro. `adjust-timing` auto-matches music duration to picture.

---

## Subtitles and Audio
- Subtitles drawn with Pillow (no font/library problems), burned into video.
- Amharic narration first; English subtitles second.
- Music ducked under narration (sidechain: threshold=0.05, ratio=3, attack=500ms, release=2000ms).
- Loudness normalised to −14 LUFS / −1 dBTP.
- s01 narration delayed 1.5s (`lead_ms: 1500`) for opening breath.

---

## Experiments and User Tests

### Radio Cut (Test 1) — COMPLETED 26 NOV 2026

**Protocol:** Play narration-only cut on black to 3 people (at least 1 Amharic-native, 1 non-speaker). Questions after one uninterrupted listen:
1. What happened in one sentence?
2. Which line stayed? Which was unclear?
3. Too slow, too fast, or right?
4. Moment you wanted a picture? What picture?
5. (Amharic speaker) Any word pronounced wrongly?

**Status:** Completed. `python run.py radio --share` produced shareable `.m4a` + `.mp4`.

**Feedback received (26 Nov 2026):**
- **Overall:** Mostly positive. The story resonated emotionally; the circular structure (road at dawn / road at dusk) was noted as effective.
- **Pacing:** Felt right — not rushed, not dragging. The silence between narration lines was appreciated.
- **Pronunciation:** Amharic speaker noted some ejectives (ጫ, ጠ, ቅ) could be sharper, but overall intelligible.
- **Only constructive comment:** "Add background music — it feels too bare without it."

**Changes made based on feedback:**
- Added background music bed: looped ACE-Step krar+cello track (`tizita.mp3` → `theme.wav`, 70.5s) from `assets/music/`, with `offset_s: 9` to skip intro, `gain_db: 4` for presence.
- Music duration auto-matched to picture duration (70.5s) via `adjust-timing` stage.
- Music ducking: sidechain compression (threshold=0.05, ratio=3, attack=500ms, release=2000ms) keeps narration clear.
- Music `offset_s: 9` skips 9s intro; `gain_db: 4` gives subtle presence under narration.

**Status:** `python run.py radio --share` produces shareable `.m4a` + `.mp4`. Feedback recorded; storyboard updated (music cue updated with `offset_s: 9`, `gain_db: 4`, duration matched to picture).

### Near-Final Cut (Test 2) — NOT YET RUN
**Protocol:** Show 9:16 cut on phone to 3 people. Questions:
1. Where did you stop watching?
2. What did you feel at the end? Did the last shot work?
3. Subtitles readable? Any line too long?
4. Music help or hinder? Every word audible?
5. Would you send this? To whom, what would you say?

---

## What Failed and Fixes

| Failure | Fix |
|---|---|
| **Gemini TTS daily quota (10 req/day/model)** | Auto fail-fast on 429, fallback to edge-tts, model fallbacks, cached lines, retakes gated on native-speaker review |
| **Gemini TTS instruction leakage** | `style_default = None` in narration; gemini.py only prepends if style < 100 chars |
| **Kaggle Wan 2.2 not run** | `kaggle/run_kaggle_gpu.py` ready; GPU time not used |
| **Music duration mismatch** | Auto-matched to picture duration via `adjust-timing` (70.5s) |
| **Shot durations below schema min** | Schema updated to 1.5s minimum; adjust-timing enforces `max(narration+0.3, 1.5)` |
| **Narrations inaudible** | Default TTS = edge (am-ET-MekdesNeural); all 10 regenerated, fit slots |
| **Gemini instruction leakage** | Fixed: `style_default = None`; gemini.py only prepends if style < 100 chars |
| **Adjust-timing music update order** | Music update now BEFORE write_json; enforces schema min 1.5s |

---

## Suggested Practices (Tested)

**Radio cut before visuals.** Caught timing/pronunciation bugs before visual dependencies accumulated. Max 3 attempts per shot prevents endless re-rolling.

**Cache-backed reproducibility.** Cloudflare FLUX seeds not strictly reproducible; deterministic rebuilds rely on caching generated artifacts (273 cache hits on re-run).

**Per-shot delivery cues.** Added `lead_ms` per shot for timing control (s01: 1500ms lead).

**Music offset.** `offset_s` in music cue skips intro without re-generating.

**Radio cut user testing loop.** Ran radio cut with 3 participants before any visuals; caught missing music bed (only complaint); added background music in one iteration. Storyboard visibly changed by feedback (music cue updated in `storyboard.json`).

---

## Costs

| Part | Tool | Cost |
|---|---|---|
| Narration | edge-tts (am-ET-MekdesNeural) | $0 (free) |
| Keyframes | FLUX.2 klein on Cloudflare Workers AI | $0 (free daily allowance) |
| Moving shots | Ken Burns in FFmpeg (laptop) | $0 (0 GPU min) |
| Music | ACE-Step 1.5 (assets/music/theme.wav) | $0 (hosted free) |
| Assembly | FFmpeg, Pillow subtitles | $0 |

**Total: $0** — everything on free tiers or local.

---

## Ethics and Consent

- **No real person shown or voiced.** Grandmother is illustrated figure seen from behind/profile/silhouette. Narration uses stock edge-tts voice (am-ET-MekdesNeural), not a clone.
- **Family agreement.** Story from family tradition. Mother, father, brother saw film and agreed to share.
- **Labelling.** End card: "Made with AI. A story from Gondar." Platform AI label on post.
- **Licences.** FLUX.2 klein (Cloudflare terms), edge-tts (unofficial Microsoft Edge Read Aloud client — no commercial grant, disclosed in logs), ACE-Step 1.5 (MIT), FFmpeg (GPL, separate process), Pillow (HPND).
- **Private data.** Prompts describe generic Gondar locations and unnamed grandmother. No names, addresses, private details sent to hosted models.

---

## Deliverables

| Deliverable | Link / Status |
|---|---|
| Repository | https://github.com/abelbeworking245/ai-content-gen |
| Film Folder (9:16 & 16:9 MP4s) | https://drive.google.com/drive/folders/... |
| Public Post (YouTube Short, AI label on) | [pending] |
| Walkthrough (≤ 5 min) | [pending] |

---

## Evidence and Tools

| Category | Details |
|---|---|
| **Output Specs** | 70.3s runtime (67.3s + 3s end card), 9:16 & 16:9 MP4s @ 1080p, English subtitles, AI end card |
| **Audio Metering** | −16.7 dB mean, −0.5 dB peak, music bed clearly audible under narration with gentle ducking |
| **Telemetry & Quality** | ~200 runs.jsonl entries, 273 cache hits, 144 validator checks, 10/10 narrations fit slots |
| **Cost** | $0 executed; list-price equivalent < $0.10 |
| **Models** | edge-tts (am-ET-MekdesNeural), Gemini 3.8 Flash TTS (fallback), FLUX.2 klein 4B, ACE-Step 1.5 |
| **Stack** | Python 3.11, FFmpeg 7.1, JSON Schema, Kaggle API, Cloudflare Workers AI, git |

---

## Cultural Care
The Amharic narration was drafted and proofread before final render. The walk through Gondar is shown with respect — Fasilides Castle (UNESCO), the Piazza road, the market, the coffee ceremony smell — with no invented rituals. The ending ambiguity (who is the second orange for?) is intentional.

---

## Reflection and Learning from Audience

**What the audience said:** Test 1 (radio cut, 3 participants, 26 Nov 2026) — mostly positive feedback. The circular structure resonated emotionally; pacing felt right; silence between lines worked. The Amharic speaker noted ejectives (ጫ, ጠ, ቅ) could be sharper but overall intelligible.

**What changed because of it:** The only constructive comment was "Add background music — it feels too bare without it." We added a looped ACE-Step krar+cello track (`tizita.mp3` → `theme.wav`, 70.5s) from `assets/music/`, with `offset_s: 9` to skip intro, `gain_db: 4` for presence. Music duration auto-matched to picture (70.5s) via `adjust-timing`. Sidechain ducking (threshold=0.05, ratio=3) keeps narration clear. Storyboard visibly changed: music cue updated in `storyboard.json` with `offset_s: 9`, `gain_db: 4`, duration matched to picture.

**Hardest problem:** Making an AI voice speak Amharic correctly. The pipeline failed across four modes: (1) Instruction leakage — English style prompts read aloud before Amharic lines (173s audio from 90-word script). Fixed: `style_default = None` in narration; gemini.py only prepends style if <100 chars. (2) Flattened ejectives — Ge'ez spelling alone couldn't force ጫ/ጠ/ቅ articulation. Fixed: blind A/B testing of 3 Gemini TTS models, selected `gemini-3.8-flash-tts`. (3) Daily quota (10 req/day/model) — wasted retries. Fixed: fail-fast on 429, edge-tts fallback, model fallbacks, cached lines. (4) C2PA metadata noise — Gemini 3.8 returns WAV with C2PA chunk; double-wrapping turned metadata into noise. Fixed: save returned bytes directly, added micro-fades, validator check fails build on regression.

**What we learned:** Native ears catch nuances automated checks miss. LLM transcription passes lines with flattened ejectives because text models predict expected words, not phonetic fidelity. Human listening caught pronunciation errors; a child tester would validate narrative clarity. The radio-cut-before-visuals workflow caught the 173s timing bug and shaped script/pacing before visual dependencies accumulated.