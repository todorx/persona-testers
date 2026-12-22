# Report format

Write `findings.json` in your output folder (`persona-results/<run>/<persona-id>/`). `report.md` is optional:
if you do not write one, the fleet makes it from your `findings.json` (every field below that a person would want
to read ends up in it), so nothing is lost when a worker cannot write files. A `report.md` you wrote is never
overwritten.

## findings.json

Machine-readable. The fleet merges these into one summary, so keep titles specific.

```json
{
  "score": 7,
  "goal_reached": false,
  "device": "iPhone 17 Pro, iOS 27, 200% text",
  "issues": [
    {
      "title": "Sign-up button hidden behind the keyboard",
      "severity": "major",
      "cause": "defect",
      "screen": "Sign-up",
      "screens": ["05", "06"],
      "repro": "Sign up with a long email",
      "detail": "Continue is under the keyboard; expected it to stay visible"
    }
  ],
  "not_covered": ["Settings tab", "Offline mode"],
  "criteria": [
    {"id": "offline-midtask", "result": "fail", "screen": "07", "note": "Save spins forever; typed text is gone"},
    {"id": "offline-recovery", "result": "pass", "screen": "09", "note": ""}
  ],
  "debrief": {
    "keep": "maybe",
    "keep_why": "The calendar is useful, but I could not find the fasting rules.",
    "pay": "no",
    "pay_why": "I did not see anything worth paying for yet.",
    "most_confusing": "The two different Settings screens"
  }
}
```

- `score`: the persona's own verdict, 1 to 10: would they keep the app? (For `device` and `feature`
  kinds, 10 means it worked perfectly, 1 means it was unusable.)
- `goal_reached`: true only if the persona finished their goal. For `device` this is the pass or
  fail of that phone setting.
- `verdict`: bug reproduction only (`mode: bug`): `reproduced`, `not_reproduced` or `unclear`.
  Use `unclear` when you could not follow the steps (a screen was missing, the build differs).
  Put the screenshot numbers that prove it in the issue's `screens`.
- `title`: say what is wrong and where, not "UI bug". One problem per issue.
- `screen`: the screen's name in the app. `screens`: your screenshot numbers. **Every `blocker` and
  `major` must cite at least one screenshot**: the summary shows "none cited" next to the ones that don't.
- `repro` and `detail` (optional, one sentence each): how to get there, and what happened against what you
  expected. They go into the generated report. Always fill `detail` with **why** it was a problem for you:
  when several testers report the same thing, the summary shows each one's `detail` side by side.
- `not_covered`: a list of screens, tabs or features you did not get to. Always fill it: an empty list says
  "I covered everything I was asked to".
- `cause`: **who is at fault**, one of:

  | Value | Use it when |
  |---|---|
  | `defect` | The app is wrong whoever uses it: crash, cut-off text, dead button, wrong translation, wrong number format. |
  | `friction` | The app works as built, but *this persona* struggled (could not find the free option, did not trust a request). A question about the design, not a bug. The summary lists these apart, as things to check with real people. |
  | `environment` | The test setup got in the way, not the app: the keyboard would not open, a non-ASCII character could not be typed, the emulator was slow, the screen tree was empty. Left out of the counts. |
  | `unclear` | You cannot tell. Say what you would need to find out. |

  Be honest: a simulated person being annoyed is not proof of a bug. Use `defect` only for what you
  can point at on a screenshot.
- `debrief`: `icp` and `stress` personas only, written at the very end, in character, from what
  actually happened and from `behaviors`. Never invent opinions the run did not give you.
  `keep` is `yes`, `maybe` or `no`. `pay` is `yes`, `maybe`, `no` or `never_seen_a_price` (do not make up a
  price). `keep_why` and `pay_why` are one sentence each. `most_confusing` is a few words.
- `criteria`: criteria checkers only (the persona file has a `criteria` list). One entry per criterion you worked
  on: `id` as in your persona file, `result` one of `pass`, `fail`, `not_possible` (the iOS Simulator cannot do it)
  or `not_tested` (you could not get to it, say why in `note`), `screen` (the screenshot that proves it) and a one
  sentence `note`. **Every `fail` also needs an entry in `issues`** with the same screenshot, so it is counted and
  can be turned into a test. Anything you did not list is shown as "not tested".
- `steps`: bug replay only. One entry per step in the persona file: `{"n": 1, "result": "ok", "screen": "03",
  "note": ""}`. `result` is `ok` (done and the app behaved as the report expects), `differs` (done, but the
  app behaved differently), `missing` (the button or screen is not there) or `failed` (done, and it broke).
- `coverage`: optional. `device.py` writes `coverage.json` next to your report (screens seen, repeat views,
  actions used) and the summary reads it. Mention anything you could not reach in `report.md`.

### Severity

| Level | Meaning |
|---|---|
| `blocker` | The persona cannot finish their goal, or the app crashes or loses data. |
| `major` | They finish only with real effort or confusion, or something important is wrong. |
| `minor` | Annoying or unclear, but they carry on. |
| `cosmetic` | Looks off. No effect on the task. |

## report.md (optional)

For a person to read. Keep it short. Skip it if you cannot write files: the fleet makes one from
`findings.json` with the same sections.

1. **Summary** (5 lines): persona, device, goal, result, score.
2. **Issues**, most serious first. Each: screenshot numbers, steps to reproduce,
   what happened, what was expected, severity.
3. **Device-specific problems** (same format): text size, small screen, dark mode,
   tablet, language, right-to-left.
4. **In the persona's own words:** would they keep the app, and would they pay, and why. Two or three
   sentences, the same as the `debrief`.
5. **Not covered:** screens, tabs or features you did not get to, so nobody thinks the app is fine there.
