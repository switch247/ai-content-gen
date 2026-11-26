# Failures

Every entry is something that actually stopped the work. Symptom → cause → fix →
evidence → what I would do differently.

---

## F1 — The image endpoint rejected JSON

**Symptom.** `400 Bad Request`, body: `AiError: Bad input: Error: required
properties at '/' are 'multipart'`.

**Cause.** Cloudflare's Workers AI image models take `multipart/form-data`; the
text models take JSON. I generalised from the wrong half of the API.

**Fix.** `pipeline/providers/cloudflare.py` builds a multipart body with `prompt`,
`width`, `height`, `seed`, and `input_image_1..n` as file parts.

**Evidence.** `runs.jsonl` smoke row (7.2 s, 180 KB JPEG) after the change.

---

## F2 — Windows refuses `:` in a path

**Symptom.** `OSError: [WinError 123] The filename, directory name, or volume
label syntax is incorrect` while writing
`outputs/.cache/keyframes/sheet:grandmother/...`.

**Cause.** Cache units were named `<shot>:<aspect>` and `sheet:<id>`, which are
legal JSON keys but illegal Windows path segments.

**Fix.** `Cache.store` sanitises the unit to `[A-Za-z0-9._-]`, keeping the
readable name in the index rather than in the directory name.

**Lesson.** A content-addressed cache must have a filesystem-safe projection of
its logical key. This is the kind of bug that only appears on one OS, which is
exactly why the pipeline is run on Windows here.

---

## F3 — Cache lookup by the wrong filename

**Symptom.** `KeyError: 'image'` on the *second* run, at the character-sheet
lookup.

**Cause.** The sheet was stored as `image.png` but read back as `image`. The
first run never hit that branch, so the unit tests that mattered were the ones
that ran it twice.

**Fix.** One name per artefact across store and lookup.

**Lesson.** Cache-hit paths are code too. Every stage now gets exercised twice on
purpose (`EXPERIMENTS.md` E6).

---

## F4 — Gemini TTS: a 10-requests-per-day wall

**Symptom.** Four narration lines worked. The fifth returned
`finishReason: OTHER` with no audio, three retries failed, and on the next run
every remaining line returned `429`.

**Cause.** The free tier for `gemini-2.5-flash-tts` is **10 content requests per
day per project per model**. The error body says so explicitly:

```
quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier
quotaValue: 10
retryDelay: 3457s
```

My retries and re-runs spent that allowance on the same eight lines.

**Fix.**

* `retry.py` honours `retry_after` from the error (capped at 90 s).
* 7 s between TTS calls (`render.tts_spacing_s`) so a burst cannot trip a
  per-minute limit either.
* A permanently failed line becomes silence, is logged as `status:
  "placeholder"`, and `--strict` turns that back into a hard error.

**Evidence.** 25 `status: "error"` rows for `narration` in `runs.jsonl`; only 4
lines have real audio in `state/narration/index.json`.

**Still open.** The retry ladder can wait 90 s per attempt, so a doomed run can
hang for minutes. Rule to add: if `retry_after > 120`, fail immediately and fall
back — an unmet quota will not recover inside a run. Also untested: each model id
has its own bucket, so `gemini-3.8-flash-tts` should be tried before waiting a
day.

---

## F5 — A "vertical" keyframe that was really widescreen on white

**Symptom.** Shot 7 in 9:16 played as a 16:9 picture with white bars top and
bottom, visible in the finished film at 00:55.

**Cause.** FLUX.2 klein composed a widescreen scene inside the vertical canvas
and filled the remainder with flat white. The API returned 576×1024 as asked; the
*content* was letterboxed.

**Fix.** `pipeline/imageops.py` detects rows and columns that are flat and
extreme, crops them if the remaining area is at least 25 % of the frame, and the
run log records `letterbox_removed: true` with the before/after sizes. The 9:16
prompt now asks for "full-bleed vertical photograph, no borders, no white bars".

**Lesson.** "Correct dimensions" is not "correct composition". Check a frame from
the finished file, not the file's metadata.

---

## F6 — The schema rejected its own editorial comment

**Symptom.** `Additional properties are not allowed ('_comment' was unexpected)`.

**Cause.** `additionalProperties: false` at the root, plus a `_comment` key added
for humans.

**Fix.** `_comment` is declared in the schema, and `contract.missing_placeholder`
ignores keys beginning with `_` so the note does not count as unfinished content.

**Lesson.** `additionalProperties: false` is worth the friction — it caught a
stray field on the first run — but human notes need an explicit slot.

---

## F7 — No ffmpeg on the machine

**Symptom.** `ffmpeg: The term 'ffmpeg' is not recognized`.

**Cause.** ffmpeg is not on `PATH` on this Windows install, and a requirement
that the user install a binary by hand undermines "clone and run one command".

**Fix.** `pipeline/proc.py` asks `imageio-ffmpeg` for a bundled binary (7.1) and
only falls back to `ffmpeg` on `PATH` or `$FFMPEG`. `pip install -r
requirements.txt` is now the only setup step for video.

**Trade-off.** The bundled build is GPL; that matters if the *pipeline* is
distributed as a binary, not for the film. Noted in `ETHICS.md`.

---

## F8 — `make film` does not exist on Windows

**Symptom.** The brief suggests `make film`; there is no `make` here, and a
Makefile would be a second, untested path.

**Fix.** `run.py` is the single entry point (`python run.py film`), identical on
Windows, macOS and Linux. The README documents one command and nothing else.

**Lesson.** Reproducibility is a property of the documented command, not of a
build tool.

---

## F9 — Two shell dead ends while probing providers

**Symptom.** A PowerShell `ls -la` typo, and a heredoc that the shell scanner
refused to analyse.

**Cause.** Mixing POSIX habits into PowerShell, and running long Python programs
through a pipe into the interpreter.

**Fix.** Use `Get-ChildItem`; put analysis scripts in `tools/` and run them as
files. `tools/logstats.py` exists because of this.

**Lesson.** The exploration commands are throwaway; anything worth repeating
belongs in a file that is run the same way every time.
