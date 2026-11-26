# Brief — what the film is for

`python run.py stage script` reads this file and writes
`storyboard.draft.json`. It never overwrites `storyboard.json`: you review the
draft and promote it by hand.

Fill in the five answers, then delete the guidance lines. Keep it short — the
model is being asked to shape a story, not to read a novel.

---

**The story, in one sentence.**
(e.g. "My grandmother walked to the same market every Saturday for forty years,
and the road she took is still there.")

**Who it is for.**
(Be specific: age, place, language, where they will watch it. "Everyone" is not
an audience.)

**What they should feel or understand when it ends.**
(One feeling and one idea. If you cannot say it in a sentence, the film will not
say it either.)

**The one image you can already see.**
(The picture you would draw if you had one shot. The storyboard should contain it.)

**What must not be in it.**
(Tone to avoid, details that are private, people who have not consented.)

**Facts that must be right.**
(Names, places, dates, words in the narration language. The model will invent
details if you let it; list the ones that are not negotiable.)

---

## Constraints the pipeline will enforce

* 8–12 shots, 6–9 seconds each, 60–90 seconds of picture plus a 2–3 second end card.
* narration text in the film's language, at most ~13 characters per second of shot.
* an English subtitle for every line, at most two lines of ~38 characters.
* one or two instrumental music cues, described by style, instruments and texture.
* a `reason` for every shot.
* no text inside generated images: the end card and subtitles are drawn in code.
