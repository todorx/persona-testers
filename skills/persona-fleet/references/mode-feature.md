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

## Read the steps out of a bug report

A bug report is replayed best as separate steps. Before building the run, read the brief and pull out:

- the **steps** to reproduce, in order, one action each ("Open the Prayers tab", "Tap Evening prayer");
- what **should** happen (expected) and what the report says **does** happen (actual);
- the starting state if it matters (fresh install, signed in).

Use only what the report says. Do not invent steps. If you cannot find a starting point or any steps, ask
the one question from "Ask" above.

Show it back in a few short lines, which doubles as the confirmation:

```
Reading it as: 1) Open the Prayers tab  2) Tap Evening prayer
Expected: the prayer text opens. Reported: the app closes.
```

## Build the run

For "deep", "every nook and cranny", or interruption sweeps, add `--deep` to feature checks. For an app-wide sweep use the main journeys and all reachable tabs as the brief. Allow 100 actions per platform, flag unsupported events and report coverage gaps. Keep bug reproductions exact.

```bash
python3 "<skill dir>/scripts/make_run.py" feature persona-results/<YYYYMMDD-HHMM> \
  --brief "<the brief>" [--bug] [--step "<step 1>" --step "<step 2>" ...] \
  [--expected "<what should happen>"] [--actual "<what the report says happens>"] --platforms ios,android
```

One tester per available platform (a bug that reproduces on one platform only is itself a result).
Each has `kind: "feature"` and the brief as its goal. With steps, the tester replays them one at a time,
records each step's result, and searches briefly when a step cannot be done as written.

Show three lines: what will be checked, on which platforms, the time estimate (deep runs can take four times the usual actions).
Then: **"Say go."**

## Report to the user

- Feature check: pass or fail per platform, the issues, screenshots' paths.
- Bug reproduction: the verdict per platform in one line each, with the screenshot numbers that prove
  it, how many steps could be replayed ("4 of 5 steps; step 3 was missing"), and anything extra the
  tester noticed on the way.

Path to `SUMMARY.md`.
