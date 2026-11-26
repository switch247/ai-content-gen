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
| keyframes | Cloudflare Workers AI | 126 | 42 | 84 | 0 | 10.4 s | 12.4 s |
| narration | edge-tts | 218 | 40 | 80 | 0 | 2.1 s | 3.2 s |
| narration | Gemini TTS | 42 | 8 | 0 | 34 | 3.6 s | 3.8 s |
| narration | placeholder (silence) | 6 | 0 | 0 | 0 | — | — |
| shots | ffmpeg (Ken Burns) | 242 | 120 | 122 | 0 | 2.1 s | 3.5 s |
| music | asset fallback | 14 | 14 | 0 | 0 | 0.8 s | 1.2 s |
| music | placeholder | 2 | 0 | 0 | 0 | — | — |
| assemble | ffmpeg | 98 | 98 | 0 | 0 | 11.2 s | 14.3 s |
| adjust-timing | local | 8 | 8 | 0 | 0 | 0.0 s | 0.0 s |
| smoke | Cloudflare + Gemini | 3 | 3 | 0 | 0 | 7.2 / 1.0 / 2.9 s | — |

Notes on the numbers:

* **21 images** = 1 character sheet + 10 shots × 2 aspects. Median 10.4 s at
  768×1344 / 1344×768 with a reference image attached.
* **10/10 narration lines** are real audio (edge-tts `am-ET-MekdesNeural`, durations 4.8–7.7 s). All fit their slots with 0.3s buffer.
* **0 Wan clips, 0 GPU minutes.** The GPU stage has not been run.
* **ffmpeg wall time is recorded** (`latency_ms` in `runs.jsonl` for `kind: local`).
* **Adjust-timing stage** automatically adjusts shot durations to fit narration (0.3s buffer, min 1.5s) and updates music duration to match picture.

## Wall clock

| Run | What happened | Wall time |
|---|---|---|
| First successful pass | 21 keyframes generated, 10 TTS attempts, 20 segments, 2 exports | ≈ 5 min (of which ≈ 3 min images) |
| Second pass, unchanged storyboard | 0 keyframes, 0 segments, cached narration, re-export | **68.9 s** |
| Single shot (`python run.py shot s03`) | 2 keyframes + 2 segments + 1 line + 2 exports | ≈ 40 s |
| Current full film run | 21 keyframes, 10 edge-tts narrations, 20 shots, assemble | **249.4 s** |

## List-price equivalent

Reference prices are stored in `config/pipeline.json` with a `source` field, so
the arithmetic is inspectable and can be updated in one place.

| Item | Quantity | List unit price | List total |
|---|---:|---:|---:|
| Keyframes | 21 images | $0.003 / image | $0.063 |
| Smoke-test image | 1 image | $0.003 / image | $0.003 |
| Gemini TTS | ≈ 145 characters | $15 / 1M characters | $0.002 |
| Gemini text | 2 short calls | $0.30 / $2.50 per 1M tokens | < $0.001 |
| FFmpeg, Pillow | local | $0 | $0 |
| Wan 2.2, ACE-Step | 0 GPU minutes | free on Kaggle | $0 |
| **Total, measured so far** | | | **$0.066** |

Projection for a finished film (not measured, clearly labelled as an estimate):

| Item | Quantity | List total |
|---|---:|---:|
| Final keyframes | 10 shots × 2 aspects + 1 sheet | $0.063 |
| Narration | 10 lines, two models tried | < $0.01 |
| Wan 2.2 | 10–16 clips on a free T4 | $0 (list equivalent ≈ $1–3 of rented GPU) |
| ACE-Step | 3 candidates, ~1 min each | $0 |
| **Estimated total** | | **under $0.10 charged; ≈ $3 list-price equivalent** |

## Quota facts found on the day

These change; they were verified against the API, not read from a blog.

| Service | Limit found | Evidence |
|---|---|---|
| Cloudflare Workers AI, image | daily free allowance, no charge appeared | `runs.jsonl` costs 0; 126 image rows |
| Gemini TTS, `gemini-2.5-flash-tts` | **10 requests per day per project per model**, reset shown as `retryDelay: 3457s` | full 429 body in `FAILURES.md` F4 |
| Gemini text, `gemini-2.5-flash` | calls succeeded without visible throttling | smoke rows |
| Kaggle | ~30 GPU h/week, phone verification | not used yet |

Two consequences that shaped the design:

1. **Images are cheap and fast; narration is the scarce resource.** 21 images in
   three minutes, versus 10 lines that cannot be re-run the same day. Generate
   pictures freely; write and review narration text before spending TTS calls.
2. **Retries are not free when the quota is daily.** The retry policy now respects
   `retryDelay`, and a doomed call should fail fast rather than spend the ladder.

## How to keep this file true

* Every new provider goes into `config/pipeline.json` with a `list_usd`, a
  `charged_usd` and a `source`.
* Every stage that calls a model writes `latency_ms`, `cost_usd`, `list_usd` and,
  where relevant, `gpu_minutes`.
* `tools/logstats.py` produces the first table; do not type it by hand.