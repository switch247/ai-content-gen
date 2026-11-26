# Ethics, consent and licences

The film will be about a real family, so this file is written before the content
exists, not after. **The current draft uses no real person:** the character is
generated, the narration is synthetic, and the story is a placeholder.

## Who appears, and what was agreed

| Subject | What appears | Status |
|---|---|---|
| "grandmother" (placeholder character) | generated face, generated voice | **synthetic** — not modelled on a named person |
| Narrator | edge-tts voice `am-ET-MekdesNeural` | **synthetic** |
| Story | placeholder text, no real family details | **not a real story yet** |

No voice cloning was used. No photograph of a real person was uploaded to any
provider. Nothing in this repository is a real person's likeness.

## Consent record — template, to be filled before any real person is used

If the finished film uses a relative's story, face or voice, this block must be
completed **before** the first generation that contains them. One block per
person.

```
Person:                     (name or role, as they wish to be identified)
Contact:                    (how to reach them)
Date and place of consent:  (YYYY-MM-DD, in person / call / written message)
What they were shown:       (the storyboard? the narration script? both?)
What they agreed to:        (their story; their likeness; their voice — tick each)
Words they approved:        (attach or quote the exact narration lines)
Where it will be published: (YouTube / TikTok / class submission / family group)
How long it may stay up:    (or: indefinitely)
How they can withdraw it:   (contact + what will be removed, and by when)
Who else can see the raw files: (this machine + the repository owner)
Signature or recorded verbal yes: (quote it, with date)
```

Rules I will hold to:

1. **Consent before generation**, not before publication. A generated likeness
   is the harm, not the upload.
2. **Their words, in their mouth.** Narration placed in a real person's voice must
   be text they have read and approved. Re-wording after consent is a new consent.
3. **Withdrawal is honoured** by unpublishing the film and deleting the generated
   assets and the storyboard text, even after publication.
4. **A "no" is not a negotiation.** If they are uncomfortable with the voice, use
   a synthetic voice for their words.
5. **Children and elders** get the same record, plus a family member present if
   that is the family's custom.

## Where the data goes

| Provider | What is sent | Training use / retention |
|---|---|---|
| Cloudflare Workers AI (FLUX.2 klein) | prompts only; reference images when used | subject to Cloudflare's Workers AI and BFL terms; treat prompts as non-private |
| Google Gemini API (text, TTS) | prompts and narration text | the free tier may use content to improve products; **do not send private family details** |
| Kaggle (Wan 2.2, ACE-Step) | prompts, keyframes, lyrics if any | notebook is private by default; check before making it public |
| This repository | the storyboard, prompts, logs | **public** — the storyboard is the contract, so it will contain the story |

Because the repository is public, the storyboard is public. If a detail is too
private for that, it does not belong in the film either: the pipeline has no
"private field" mechanism, and pretending otherwise would be worse than
choosing what to tell.

## Licences of the tools

| Component | Licence / terms | What it means for this film |
|---|---|---|
| FLUX.2 klein 4B (weights) | Apache 2.0 per Black Forest Labs; hosted endpoint subject to Cloudflare + BFL terms | generated images usable; keep the model name in the end card |
| FLUX.1 schnell | Apache 2.0 | alternative, unused |
| Gemini API (text, TTS) | Google APIs Terms of Service; free-tier data-use terms apply | synthetic voice output; do not imply a real person said it |
| Wan 2.2 | Apache 2.0 | clips usable commercially |
| ACE-Step 1.5 | MIT; trained on licensed/royalty-free/synthetic audio; outputs usable commercially | score usable; keep the model name in the credits |
| FFmpeg | LGPL/GPL depending on build; `imageio-ffmpeg` bundles a GPL build | fine for rendering a film; matters if the *pipeline* is redistributed as a binary |
| Pillow | HPND | end card rendering |
| Fonts | Arial/Segoe UI are system fonts, referenced not redistributed; DejaVu is under the Bitstream Vera licence | no font files are committed |
| Python packages | `jsonschema` (MIT), `requests` (Apache 2.0), `python-dotenv` (BSD), `imageio-ffmpeg` (BSD wrapper) | no copyleft obligation for the film |

**A fallback to be careful with.** If TTS quota forces a fallback to `edge-tts`,
that is an unofficial client for Microsoft's Edge read-aloud service: there is no
licence granting commercial use of its output, and its terms may change without
notice. It is acceptable for a draft, must be logged as `provider: "edge"` in
`runs.jsonl`, and should be disclosed in `COSTS.md` and in this table before a
final film uses it. Preferred order for the final cut: Gemini 3.8 Flash TTS, then
an open-weight Amharic model, then edge-tts.

## Labelling

1. **In the film.** The end card is generated by `pipeline/endcard.py` and says
   *Made with AI* in every export. It is part of the 60–90 s and cannot be
   cropped off without losing the last three seconds.
2. **On the platform.** The AI-content disclosure is switched on when posting
   (YouTube "altered or synthetic content", TikTok "AI-generated", Meta AI label).
3. **In the account.** The post says which models made what: images, voice, music,
   edit.
4. **In the file.** Keep provenance metadata if the provider adds it (Gemini
   images may carry SynthID; Workers AI output appears to carry none). The
   repository is the durable record: `runs.jsonl` names every model, seed and
   parameter.

## Style, not identity

Prompts describe qualities — "warm documentary photography, 35mm grain, muted
earth palette" — and never a living artist's name. The character sheet describes
a person who does not exist. If the story is a real relative's, the film says so
in the post and in the end card footnote, and the consent record above is filled
in first.

## What would make me stop

* A relative asks not to be in it, at any stage.
* A provider's terms change so that the output cannot be published.
* The only way to finish is to use someone's voice without a record.