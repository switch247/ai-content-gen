# Design

> **State: the audience and intent below are written for the "Two Oranges" story.**
> The two user tests are specified here with a protocol. **Test 1 (radio cut) is
> now runnable via `python run.py radio --share`.** Neither test has been run
> with real participants yet — they are specified here with a protocol, not
> reported as done.

## The brief (for "Two Oranges")

**Audience.** Family members between 16 and 40, in Gondar, Addis Ababa, and the
diaspora, watching on a phone, in a feed, with the sound on but one ear free.
They have heard the story second-hand. They have never seen the place.

**Intent.** At the end they should feel the asymmetry of memory — the city keeps
its stones, we keep the road — and want to ask an elder about a place before it
changes. The film should not resolve that feeling; it should make the question
worth asking.

**Where it will be watched.** Vertical, on a phone, in a feed: subtitles must be
legible at arm's length, the subject must sit in the middle of the frame, and the
first two seconds must work without sound.

**What it must not be.** A tourism advert, a museum plaque, or a tribute that
puts the elder on a pedestal. The narration is a grandchild remembering, not a
documentary voice.

## Why the story is shaped this way

The film is built as a circle: the same road at dawn in shot 1 and at late
morning in shot 10. Between them are four kinds of evidence — hands, a market,
an object, a face — and one turn, in shot 9, where the present tense arrives
(two oranges). The circle is the argument: the place is still there, the person
is not.

Every shot carries its reason in `storyboard.json`, because a shot that cannot
justify itself is a shot the film probably does not need:

| Shot | Size | Reason it exists |
|---|---|---|
| s01 | extreme wide | Establish Gondar before the story starts, so the walk has somewhere to happen and the city is a character from the first frame. |
| s02 | insert | Make the walk physical and say the thesis early: the feet know the stones, the stones do not know the feet. |
| s03 | wide | Put four hundred years of stone on screen, so the shops that changed in forty years have something to be measured against. |
| s04 | insert | Show the change as one object: a tailor's shop that now sells phones, with the old door still there. |
| s05 | wide | The market is the place that has not changed; let the audience smell it through steam, sacks and leaves, with children running past. |
| s06 | medium | Make 'the market does not recognise her' visible rather than narrated: the shopkeeper's hands serve her, but his face is out of frame. |
| s07 | close | Return to her face for the smallest line in the film; the answer is a polite smile, not a complaint. |
| s08 | insert | The purchase is the turn of the film; two oranges are a small, ordinary act that carries the whole question. |
| s09 | close | Hold on the empty basket and the second orange; do not explain who it is for, because the audience has to do that work. |
| s10 | extreme wide | Close the circle opened in shot one: she walks away, the camera stays, and the city keeps standing without her. |

Pacing: 10–15 s per shot (auto-adjusted to fit narration), 96.4 s of picture and a 3 s end card = 99.4 s total.
The narration lines are 50–75 characters, delivered in 2–12 s by TTS. Silence is
doing work here: the cut is not wall-to-wall voice.

## Test 1 — the radio cut (RUNNABLE, NOT YET TESTED WITH PARTICIPANTS)

The brief asks for a narration-only cut on black, played to at least three people
from the audience, before any pictures are generated.

**How to build it:** `python run.py radio --share` — produces
`outputs/media/radio/gondar-two-oranges-radio-9x16.mp4` (black screen + narration +
music + subtitles) and `.m4a` for sharing.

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
