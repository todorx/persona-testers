# Report format

Write both files in your output folder (`persona-results/<run>/<persona-id>/`).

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
      "screen": "Sign-up",
      "screens": ["05", "06"]
    }
  ]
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
- `screen`: the screen's name in the app. `screens`: your screenshot numbers.

### Severity

| Level | Meaning |
|---|---|
| `blocker` | The persona cannot finish their goal, or the app crashes or loses data. |
| `major` | They finish only with real effort or confusion, or something important is wrong. |
| `minor` | Annoying or unclear, but they carry on. |
| `cosmetic` | Looks off. No effect on the task. |

## report.md

For a person to read. Keep it short.

1. **Summary** (5 lines): persona, device, goal, result, score.
2. **Issues**, most serious first. Each: screenshot numbers, steps to reproduce,
   what happened, what was expected, severity.
3. **Device-specific problems** (same format): text size, small screen, dark mode,
   tablet, language, right-to-left.
4. **In the persona's own words:** would they keep the app, and why. Two or three sentences.
