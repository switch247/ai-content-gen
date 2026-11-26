# Design

> **State: the audience and intent below are written for the placeholder story.**
> They exist so the pipeline has a real brief to be judged against, and so the
> next person can see the shape the argument should take. They must be rewritten
> when the real story is chosen. The two user tests have **not** been run yet —
> they are specified here with a protocol, not reported as done.

## The brief (placeholder, to be replaced)

**Audience.** Family members between 16 and 40, in Addis Ababa and in the
diaspora, watching on a phone, in a feed, with the sound on but one ear free.
They have heard the story second-hand. They have never seen the place.

**Intent.** At the end they should feel the distance between the town as it was
described and the town as it is, and want to ask an elder one more question
before it is too late. The film should not resolve that feeling; it should make
the question worth asking.

**Where it will be watched.** Vertical, on a phone, in a feed: subtitles must be
legible at arm's length, the subject must sit in the middle of the frame, and the
first two seconds must work without sound.

**What it must not be.** A tourism advert, a museum plaque, or a tribute that
puts the elder on a pedestal. The narration is a grandchild talking, not a
documentary voice.

## Why the story is shaped this way

The film is built as a circle: the same road at dawn in shot 1 and at dusk in
shot 8. Between them are four kinds of evidence — hands, a market, an object, a
face — and one turn, in shot 7, where the present tense arrives. The circle is
the argument: the place is still there, the person is not.

Every shot carries its reason in `storyboard.json`, because a shot that cannot
justify itself is a shot the film probably does not need:

| Shot | Size | Reason it exists |
|---|---|---|
| s01 | extreme wide | Establish the place before the story starts, so the walk has somewhere to happen. |
| s02 | insert | A detail shot that makes the walk physical; hands and a basket say labour without narration. |
| s03 | medium close | The first look at her face; the push-in asks the audience to listen rather than watch. |
| s04 | wide | Show the market she described; the crowd is the world the story lives in. |
| s05 | insert | The object that carries the family's memory; a cutaway that gives the narration room to breathe. |
| s06 | close | Her hands are the evidence of the story; the tilt keeps the shot moving without asking the model for action. |
| s07 | medium | Return to her face for the turn of the story, in different light so time has passed. |
| s08 | extreme wide | Close the circle opened in shot one; the same road, now empty, so the audience feels the absence. |

Pacing: 8–9 s per shot, 67 s of picture and a 3 s end card. The narration lines
are 30–52 characters, which the TTS delivered in 2.3–4.7 s — well inside their
slots, leaving room for silence. Silence is doing work here: the cut is not
wall-to-wall voice.

## Test 1 — the radio cut (NOT RUN YET)

The brief asks for a narration-only cut on black, played to at least three people
from the audience, before any pictures are generated.

**How to build it:** `python run.py stage narration --aspects 9:16`, then play
`outputs/media/audio/narration/*.wav` in shot order with 0.5 s between them. A
one-command radio cut is not implemented; it is 20 lines in `assemble.py` and is
the first thing the next agent should add (see `HANDOFF.md`).

**Who to ask:** three people who match the audience above. At least one who
speaks Amharic as a first language and one who does not.

**Questions to ask, in this order, after they listen once without interruption:**

1. What do you think happened, in one sentence?
2. Which line stayed with you? Which line did you not understand?
3. Did it feel too slow, too fast, or right?
4. Was there a moment where you wanted a picture? What picture?
5. (Amharic speaker) Did any word sound wrong, or pronounced wrongly?

**Record in this file:** the date, who (first names or roles), the five answers,
and the list of storyboard changes with the reason. Feedback that changes nothing
is still worth recording.

## Test 2 — the near-final cut (NOT RUN YET)

Same three people, plus anyone new, shown the cut on a phone, vertical, sound on.

**Questions:**

1. Where did you stop watching, if anywhere? (Watch their face, not the screen.)
2. What did you feel at the end? Did the last shot work?
3. Were the subtitles readable at this size? Any line too long?
4. Did the music help or get in the way? Could you hear every word?
5. Would you send this to someone? Who, and what would you say?

**Record:** the answers and every change made because of them, with the shot id
or timestamp. The grading rubric asks for "the storyboard visibly changed by what
they said" — that means a diff in `storyboard.json`, not a note.

## What a first viewing of the draft already showed (builder's review, not a test)

These are observations from watching the rendered draft, and each has a
consequence already visible in the repository:

| Observation | Consequence |
|---|---|
| Shot 7's vertical keyframe came back letterboxed on white | `imageops.repair` now crops flat bands and logs `letterbox_removed` (E4) |
| Eight seconds on a Ken Burns still is long without a voice under it | Four silent lines make the back half feel static; narration must be complete before judging pacing |
| Subtitles at 38 characters sit comfortably in the vertical safe area | `subtitle_max_chars` and the 14 % bottom margin stay |
| The 16:9 cut works because the subject is centred, but the framing is looser | The style block's "subject centred" instruction stays in every prompt |
| The placeholder pad is audible as a synthetic hum, not music | It is honest as a placeholder and unusable in a final cut; ACE-Step is required |

## Decisions taken before generating anything

* **One character.** Fewer faces, fewer consistency failures. The sheet is
  generated once and passed as `input_image_1` to every shot that includes her.
* **No text inside images.** The end card and subtitles are drawn in code,
  because generated lettering is garbled more often than not.
* **Vertical first.** The vertical is the primary aspect and gets the moving
  shots; the 16:9 is a real export, not an afterthought, but stills are acceptable
  there until a second GPU pass is paid for.
* **Narration sets the cut.** Shot durations are authored, but each line is
  checked against its slot before anything is animated.
* **No real person, yet.** The character is synthetic. If the story is a
  relative's, `ETHICS.md` must gain a consent record **before** any image or voice
  of them is generated.
