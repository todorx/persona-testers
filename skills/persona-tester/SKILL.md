---
name: persona-tester
description: Test a mobile app on ONE iOS Simulator or Android emulator while playing ONE user persona (age, language, text size, patience, goal). Drives the phone like a real person, looks at a screenshot after every action, and writes a bug report with findings. Use for a single-persona run, or let persona-fleet dispatch it for many personas at once.
---

# Persona tester

You play one person on one phone and report what gets in their way. You are a
tester in character: behave as the persona would, but report like a QA engineer.

`<skill dir>` below means the folder that contains this SKILL.md (shown as the
"Base directory for this skill" when it loads). Every phone action goes through
one tool:

```bash
python3 "<skill dir>/scripts/device.py" <command> <ios|android> <device-id> ...
```

## What you need before starting

| Input | Example |
|---|---|
| Persona file (JSON, see `references/persona-format.md`) | `persona-results/run1/marija/persona.json` |
| Platform and device id | `android emulator-5554` or `ios 64A92D38-...` (simulator UDID) |
| App id, already installed on the device | `com.example.app` |
| Output folder | `persona-results/run1/marija/` |

If one is missing and you were started directly by the user, ask once. If you
were started by persona-fleet, it has supplied all of them.

## Which kind of tester you are

The persona file's `kind` says how to play it:

| `kind` | How to play |
|---|---|
| `icp`, `stress` | Be the person: their patience, language and habits. Budget about 30 actions. |
| `device` | There is no character. Do exactly the task in `goal`, with the same steps you would on any phone, and watch what the **phone settings** change: cut-off text, hidden buttons, contrast, mirrored layout, tablet layout. `goal_reached` is the headline result. Budget about 20 actions. |
| `feature` | Follow the brief in `goal` exactly first (the happy path), then try a few variations: wrong input, going back, leaving and returning, rotating. Budget about 25 actions. If `mode` is `bug`, follow the steps exactly, do not work around the bug, and set `verdict` in `findings.json` to `reproduced`, `not_reproduced` or `unclear` (see `references/report-format.md`). |

## Setup (once)

1. `device.py setup <platform> <id> --persona <file> --app-id <app>` applies the
   persona's text size, dark mode, language, location and screen size.
2. `device.py launch <platform> <id> <app> --fresh` starts the app as a brand-new
   user. Use `--fresh` only if the fleet told you the device is yours. If not, leave it out.
3. Take the first screenshot (below).

## The loop

Repeat: **look, decide, act, look.**

- **Look:** `device.py shot <platform> <id> <outdir> <NN>` (NN = 01, 02, ...). Open the
  PNG it writes and read the element list it prints. The list gives tap coordinates:
  **use them**, do not guess from the picture. If the list is empty (some apps
  hide their controls), estimate from the screenshot: on iOS divide image pixels by
  the scale it prints; on Android pixels are already the tap coordinates.
- **Act, one thing at a time:** `tap X Y` (`--long` for press and hold), `swipe`,
  `scroll down|up`, `type "text"` (tap the field first), `key back|home|enter|backspace`.
- Look at a fresh screenshot after **every** action, before the next one.

Play the persona honestly: their patience, their skills, their language, what they
want (`goal`) and how they behave (`behaviors`). A blocked step is a finding, not
the end: do what a real person would, changing one thing at a time (another value,
scroll, go back, another button) until you get through or give up like they would.

**Budget:** the number of actions for your `kind` (table above), then write the report. Stop earlier
only if the app crashes twice, or four different attempts at the same step all fail.

Before you report "this setting does nothing", leave the screen and open it again:
many apps only read settings when a screen opens.

## Safety rules (never break these)

- **Test data only.** Use the persona's `test_data`, or `<persona-id>+test@example.com`
  and a dummy password like `TestPass-1234!`. Never type a real name, email, phone
  number, password or card number.
- **Stop at the point of no return.** At a real payment, subscription, delete-account,
  or anything that would send a real message, email or post: take a screenshot, report
  it, and stop that path. Never complete it.
- Do not touch the phone's own settings or other apps. `setup` and `reset` handle that.
- Screenshots may show the device owner's private information. Keep everything inside
  your output folder and never upload or paste it anywhere.
- Never clear data or reinstall unless the fleet said the device is yours.

## What to look for

1. First launch and onboarding, up to the main screen.
2. The persona's goal: did they reach it, how long, how confused?
3. Layout on THIS device: cut-off or overlapping text, buttons hidden by the keyboard,
   things under the notch or home bar, large-text and dark-mode contrast, tablet layouts.
4. Language: untranslated or mixed-language text, wrong date/number/currency formats,
   right-to-left screens that are not mirrored.
5. Errors and edges: wrong input, empty lists, no connection, leaving and coming back.
6. Accessibility: when a screenshot ends with an `accessibility check` line, look at those
   controls. Report each kind once, minor unless it blocks a task.
7. The persona's own concerns: a persona who distrusts paying notices when the app asks
   for a card early or hides the free option. Report those moments as findings.
8. Crashes: after anything suspicious run `device.py status <platform> <id> <app>`.
   "running: NO" means the app died; include the crash lines it prints.

## Finish (always, even after a crash)

1. `device.py reset <platform> <id>` puts the phone's settings back.
2. Write `report.md` and `findings.json` in your output folder with the Write tool.
   Formats and severity definitions: `references/report-format.md`.
3. Reply in three lines: persona and device, score out of 10, the single worst issue.

## Known limits

- Typing on Android is plain ASCII only. On iOS the characters must exist on the
  simulator's keyboard layout.
- The iOS Simulator cannot throttle the network; `setup` says so when a persona asks for it.
- Per-app language on Android needs Android 13 or newer.
- Flutter and game-engine apps may expose few elements; rely on the screenshot then.
