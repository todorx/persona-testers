# Mode: feature (`/test-feature`)

Question it answers: **does this one feature work end to end, or does this reported bug
reproduce?** No customer interview, no persona to play. A precise brief in, a verdict out.

## Ask (at most one question)

The **brief**, from the user's text after the command. If missing ask once: "What should I check?
Describe the feature, or paste the bug report with its steps."

Decide the kind from the words:

- **Bug reproduction**: it reads like a bug report (steps, "expected", "actual", "crash", "reproduce")
  or the user says "bug". The verdict is `reproduced`, `not_reproduced` or `unclear`.
- **Feature check**: anything else. Pass or fail, plus what went wrong.

If the brief is too vague to act on (no starting point, no expected result), ask one question to
fix that, not a list.

## Build the run

```bash
python3 "<skill dir>/scripts/make_run.py" feature persona-results/<YYYYMMDD-HHMM> \
  --brief "<the brief>" [--bug] --platforms ios,android
```

One tester per available platform (a bug that reproduces on one platform only is itself a result).
Each has `kind: "feature"` and the brief as its goal.

Show three lines: what will be checked, on which platforms, the time estimate (these runs are short).
Then: **"Say go."**

## Report to the user

- Feature check: pass or fail per platform, the issues, screenshots' paths.
- Bug reproduction: the verdict per platform in one line each, with the screenshot numbers that prove
  it, and anything extra the tester noticed on the way.

Path to `SUMMARY.md`.
