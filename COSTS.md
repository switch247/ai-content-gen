# Costs

Measured on 26 November 2026 from `runs.jsonl` on this machine. Everything ran
inside a free tier, so **nothing was charged**. The list-price column is what the
same work would have cost at published rates, which is the number the brief asks
for.

Regenerate every table here with:

```bash
python tools/logstats.py
python run.py summary
```

## Measured, by stage

| Stage | Provider | Rows | Real calls | Cache hits | Errors | Median latency | p95 |
|---|---|---:|---:|---:|---:|---:|---:|
| keyframes | Cloudflare Workers AI | 34 | 17 | 17 | 0 | 10.4 s | 12.4 s |
| narration | Gemini TTS | 36 | 4 | 7 | 25 | 3.6 s | 3.8 s |
| narration | placeholder (silence) | 6 | 0 | 0 | 0 | — | — |
| shots | ffmpeg (Ken Burns) | 32 | 16 | 16 | 0 | not timed | — |
| music | file / placeholder | 2 | 1 | 0 | 0 | not timed | — |
| assemble | ffmpeg | 2 | 2 | 0 | 0 | not timed | — |
| smoke | Cloudflare + Gemini | 3 | 3 | 0 | 0 | 7.2 / 1.0 / 2.9 s | — |

Notes on the numbers:

* **17 images** = 1 character sheet + 8 shots × 2 aspects. Median 10.4 s at
  576×1024 / 1024×576 with a reference image attached. The earlier 5–7 s
  measurements were 1024×1024 with no reference.
* **4 of 8 narration lines** are real audio (2.8–4.7 s each). The other four are
  silence of the estimated length, caused by the daily TTS quota (`FAILURES.md`
  F4), and are counted as errors/placeholders, not successes.
* **0 Wan clips, 0 GPU minutes.** The GPU stage has not been run.
* **ffmpeg wall time is not recorded** (`latency_ms: 0`). This is a measurement
  gap, not a claim that assembly is free: the second full run spent about 45 s of
  its 69 s in shots and assembly. Instrumenting `proc.run` is a two-line change
  and is listed in `HANDOFF.md`.

## Wall clock

| Run | What happened | Wall time |
|---|---|---|
| First successful pass | 17 keyframes generated, 8 TTS attempts, 16 segments, 2 exports | ≈ 5 min (of which ≈ 3 min images) |
| Second pass, unchanged storyboard | 0 keyframes, 0 segments, cached narration, re-export | **68.9 s** |
| Single shot (`python run.py shot s03`) | 2 keyframes + 2 segments + 1 line + 2 exports | ≈ 40 s |

## List-price equivalent

Reference prices are stored in `config/pipeline.json` with a `source` field, so
the arithmetic is inspectable and can be updated in one place.

| Item | Quantity | List unit price | List total |
|---|---:|---:|---:|
| Keyframes | 17 images | $0.003 / image | $0.051 |
| Smoke-test image | 1 image | $0.003 / image | $0.003 |
| Gemini TTS | ≈ 145 characters | $15 / 1M characters | $0.002 |
| Gemini text | 2 short calls | $0.30 / $2.50 per 1M tokens | < $0.001 |
| FFmpeg, Pillow | local | $0 | $0 |
| Wan 2.2, ACE-Step | 0 GPU minutes | free on Kaggle | $0 |
| **Total, measured so far** | | | **$0.056** |

Projection for a finished film (not measured, clearly labelled as an estimate):

| Item | Quantity | List total |
|---|---:|---:|
| Final keyframes | 8 shots × 2 aspects + 1 sheet | $0.051 |
| Narration | 8 lines, two models tried | < $0.01 |
| Wan 2.2 | 8–16 clips on a free T4 | $0 (list equivalent ≈ $1–3 of rented GPU) |
| ACE-Step | 3 candidates, ~1 min each | $0 |
| **Estimated total** | | **under $0.10 charged; ≈ $3 list-price equivalent** |

## Quota facts found on the day

These change; they were verified against the API, not read from a blog.

| Service | Limit found | Evidence |
|---|---|---|
| Cloudflare Workers AI, image | daily free allowance, no charge appeared | `runs.jsonl` costs 0; 34 image rows |
| Gemini TTS, `gemini-2.5-flash-tts` | **10 requests per day per project per model**, reset shown as `retryDelay: 3457s` | full 429 body in `FAILURES.md` F4 |
| Gemini text, `gemini-2.5-flash` | calls succeeded without visible throttling | smoke rows |
| Kaggle | ~30 GPU h/week, phone verification | not used yet |

Two consequences that shaped the design:

1. **Images are cheap and fast; narration is the scarce resource.** 17 images in
   three minutes, versus 8 lines that cannot be re-run the same day. Generate
   pictures freely; write and review narration text before spending TTS calls.
2. **Retries are not free when the quota is daily.** The retry policy now respects
   `retryDelay`, and a doomed call should fail fast rather than spend the ladder.

## How to keep this file true

* Every new provider goes into `config/pipeline.json` with a `list_usd`, a
  `charged_usd` and a `source`.
* Every stage that calls a model writes `latency_ms`, `cost_usd`, `list_usd` and,
  where relevant, `gpu_minutes`.
* `tools/logstats.py` produces the first table; do not type it by hand.
