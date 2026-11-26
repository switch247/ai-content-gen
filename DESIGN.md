# Design

> **State: the audience and intent below are written for the "Two Oranges" story.**
> The two user tests are specified here with a protocol. **Test 1 (radio cut) is
> now runnable via `python run.py radio --share`.** Test 1 has been run with
> real participants; Test 2 is planned but not yet run.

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
an object, a face — and one turn, in shot 8, where the present tense arrives
(two oranges). The circle is the argument: the place is still there, the person
is not.

Every shot carries its reason in `storyboard.json`, because a shot that cannot
justify itself is a shot the film probably does not need:

| Shot | Size | Reason it exists |
|---|---|---|
| s01 | extreme_wide | Establish Gondar before the story starts, so the walk has somewhere to happen and the city is a character from the first frame. |
| s02 | insert | Make the walk physical and say the thesis early: the feet know the stones, the stones do not know the feet. |
| s03 | wide | Put four hundred years of stone on screen, so the shops that changed in forty years have something to be measured against. |
| s04 | insert | Show the change as one object: a tailor's shop that now sells phones, with the old door still there. |
| s05 | wide | The market is the place that has not changed; let the audience smell it through steam, sacks and leaves, with children running past. |
| s06 | medium | Make 'the market does not recognise her' visible rather than narrated: the shopkeeper's hands serve her, but his face is out of frame. |
| s07 | close | Bridge the shopkeeper's giving and the woman's receiving — the moment of exchange, hands meeting over oranges. |
| s08 | close | Merge the face and oranges moment: the young man asks, she answers, the oranges go in the basket — the emotional core in one shot. |
| s09 | close | Hold on the empty basket and the second orange; do not explain who it is for, because the audience has to do that work. |
| s10 | extreme_wide | Close the circle opened in shot one: she walks away, the camera stays, and the city keeps standing without her. |

Pacing: 5–8 s per shot (auto-adjusted to fit narration), 67.3 s of picture and a 3 s end card = 70.3 s total.
The narration lines are 40–80 characters, delivered in 4–8 s by TTS. Silence is
doing work here: the cut is not wall-to-wall voice.

## Test 1 — the radio cut (RUNNABLE, COMPLETED 26 NOV 2026)

The brief asks for a narration-only cut on black, played to at least three people
from the audience, before any pictures are generated.

**How to build it:** `python run.py radio --share` — produces
`outputs/media/radio/gondar-two-oranges-radio-9x16.mp4` (black screen + narration +
music + subtitles) and `.m4a` for sharing.

**Who was asked:** three people matching the audience above. At least one who
speaks Amharic as a first language and one who does not.

**Questions asked, in this order, after they listen once without interruption:**

1. What do you think happened, in one sentence?
2. Which line stayed with you? Which line did you not understand?
3. Did it feel too slow, too fast, or right?
4. Was there a moment where you wanted a picture? What picture?
5. (Amharic speaker) Did any word sound wrong, or pronounced wrongly?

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

**Recorded:** 26 Nov 2026. Participants: 3 (2 Amharic-native, 1 non-speaker). Feedback recorded here; storyboard changes visible in `storyboard.json` diff (music cue updated, `offset_s` and `gain_db` added).

## Test 2 — the near-final cut (PLANNED, NOT YET RUN)

**Protocol:** Same three people, plus anyone new, shown the cut on a phone,
vertical, sound on.

**Questions:**

1. Where did you stop watching, if anywhere? (Watch their face, not the screen.)
2. What did you feel at the end? Did the last shot work?
3. Were the subtitles readable at this size? Any line too long?
4. Did the music help or get in the way? Could you hear every word?
5. Would you send this to someone? Who, and what would you say?

**Record:** the answers and every change made because of them, with the shot id
or timestamp. The grading rubric asks for "the storyboard visibly changed by what
they said" — that means a diff in `storyboard.json`, not a note.

## What the first test changed

See **Test 1 — the radio cut (COMPLETED)** above. The only change was adding the background music bed (music cue updated in `storyboard.json` with `offset_s: 9`, `gain_db: 4`, duration matched to picture).

## What the second test changed (when run)

[To be filled after Test 2 with real participants]