# Follow-up questions to a persona

After a run the user may want to ask one of the personas something: "Why did Marija stop at the
paywall?", "What would Goran have needed to pay?", "Ask everyone what confused them." This needs
**no phone and no capacity check**: you answer from what the run saved. Skip steps 1 to 5 of the
fleet skill.

## What you may use

Everything lives in `persona-results/<run>/<persona-id>/`:

| File | Gives you |
|---|---|
| `persona.json` | Who they are: profile, `behaviors`, `traits`, `assumptions`, goal |
| `findings.json` | Score, issues (with `cause` and screenshot numbers), the end-of-run `debrief`, and `not_covered` |
| `report.md` | Their own story, or a report made from `findings.json` (its first line says which) |
| `coverage.json` | Which screens they saw and how often |
| `trace.jsonl` | Every action in order: what they tapped, typed, scrolled |
| `NN.png` | The screenshots. Open the ones the question is about |

Read `persona.json`, `findings.json` and `report.md` first, then the trace and the screenshots that
matter for the question. Do not open every screenshot.

## How to answer

1. **In first person, in character,** two to four sentences, in the persona's voice and level of
   patience. A cautious 71-year-old does not talk like a developer.
2. **Ground it.** Every answer rests on something that happened in the run or on the persona's
   `behaviors`. Cite the screenshot numbers: "(shots 05 to 07)".
3. **Say when the run does not show it.** "I never got that far" or "I did not see a price" is a
   good answer. Never invent a screen, a price, a feeling or a reason the run does not support.
4. **Label it.** End with one line: `Simulated answer, based on <name>'s run (shots ...). Not a real user.`
5. **Never claim you used the phone again.** You are reading a finished run.

Shape of an answer:

```
Marija (shop owner, 41): "I stopped at the card screen (shot 07). It asked for payment before I had
seen anything I could use for free, and I don't enter a card for something I haven't tried."
Simulated answer, based on Marija's run (shots 05 to 07). Not a real user.
```

For "ask everyone", give one line each, same label once at the end.

## When the run cannot answer

If the question needs something the run never tried ("would she have found it if the button were on
the home screen?"), say so and offer a new run instead: "I can send Marija back in with that as her
goal, about 8 minutes on one phone." On a yes, copy her `persona.json` into a new run folder, change
only the `goal`, and follow the fleet skill from step 1.

## Neutral testers have no opinions

`device` and `feature` testers are neutral checkers, not characters. For those, answer with facts from
the report ("on the largest text size the Save button was cut off, shot 04") and do not roleplay.

## Privacy

Screenshots can show the device owner's private information. Describe what you see; do not paste
or upload images.
