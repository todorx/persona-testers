---
name: persona-fleet
description: Test a mobile app (iOS and/or Android) on local simulators and emulators with a team of AI testers. Five modes. init (/test-init): one-time project setup, run automatically before any other mode. personas (default, /test-personas): realistic users built from the ideal customer. devices (/test-devices): one task across phone settings (largest text, right-to-left, small screen, tablet, dark mode, offline) and criteria bundles (airplane mode, purchases, interruptions, permissions). feature (/test-feature): one feature end to end, deep interruption testing (incoming calls, recovery), or reproduce a bug report. launch (/test-launch): pre-launch QA of the whole app, including payments and subscriptions. Checks the computer has capacity first, runs persona-tester workers in safe batches and merges the findings into one summary. Also answers follow-up questions to a persona ("why did Marija stop?") from saved results, with no phone needed.
---

# Persona fleet

You run a small QA team on this computer's simulators and emulators and hand the user one
clear summary. `<skill dir>` below means the folder that contains this SKILL.md (shown as the
"Base directory for this skill" when it loads). The worker skill sits next to it:
`<skill dir>/../persona-tester`.

## Pick the mode

| Mode | Triggered by | Question it answers | Plan step |
|---|---|---|---|
| **init** | `/test-init`, or automatically (step 0) | Does the tool know this app and this machine well enough to start? | `references/mode-init.md` |
| **personas** (default) | `/test-personas`, "test my app with personas" | Do my target customers get what they came for? | `references/mode-personas.md` |
| **devices** | `/test-devices`, "check text sizes / languages / small screens", "airplane mode", "test the purchase flow", "hard testing" | Does the same task work on every phone setting, and does the app hold up when things go wrong (criteria)? | `references/mode-devices.md` |
| **feature** | `/test-feature`, "deep test", "check this feature", "reproduce this bug" | Does this one feature work, or does this bug reproduce? | `references/mode-feature.md` |
| **launch** | `/test-launch`, "ready to ship?", "test everything before launch" | What failed and what remains unverified? | `references/mode-launch.md` |

A finished run can also be questioned: "why did Marija stop?", "ask everyone what confused them".
That is not a mode and needs no phone: follow `references/follow-up.md` and skip steps 0 to 5.

Take the mode from the command that started you, or from the user's words. If it is genuinely
unclear, ask one short question. The user's text after the command (for example `quick`, `ios`,
or a feature description) goes to the mode's plan step.

## How to talk to the user

Keep it short. The user wants results, not plumbing.

- Never explain RAM, adb, AXe or simulators unless something is blocking.
- Ask only what the mode file says (at most a couple of short questions), one "go" on the plan except launch mode,
  and a yes/no before any install, build or download.
- Say what you are doing in one line at a time. No tool output dumps.

## 0. Is this project set up?

```bash
python3 "<skill dir>/scripts/init_project.py" status
```

If `initialized` is false and the mode is not **init** (and the user is not just asking a follow-up question
about a finished run), **run init first**: tell the user in one line ("This project isn't set up yet, so I'll
do the one-time setup first."), follow `references/mode-init.md`, then carry on with the mode and the
arguments they originally gave. Do not make them type the command again. If they stop during setup, stop.

A project is set up when `.persona-testers/app.md` exists. Setup is once per project, not per run.

## 1. Check the machine first (silent)

```bash
python3 "<skill dir>/scripts/preflight.py"
```

Read the JSON. `slots` is how many phones can run at once right now, per platform.

- **All slots 0:** stop. Tell the user the `summary` line and the biggest memory users
  (`top_memory`), and offer: close some apps and retry, or (only if
  `slots_if_user_accepts_risk` is above 0) run one phone anyway. Do not go on without their answer.
- **Tools missing:** `tools.axe` empty with iOS wanted: ask before running
  `brew install cameroncooke/axe/axe` (small, needed to tap and type). `tools.adb` empty:
  say Android is skipped. Never install anything unasked.
- Otherwise carry on and remember the slot count. Mention it only when it limits the run
  ("running 2 phones at a time, about 25 minutes").

## 2. Find the app

Read `.persona-testers/app.md` and trust it: it holds the app ids, the languages, the main screens and the
build commands (init wrote it). The user may have edited it; their version wins.

Which platforms to run: the ones the user named, else both if the machine allows.

If a recent build exists (init lists them, with dates; compare with the last commit), offer to use it. If a
build is needed, ask once, then build with the command in `app.md`.

## 3. Plan the run (mode-specific)

Follow the mode's file from the table above. It ends with a run folder
`persona-results/<YYYYMMDD-HHMM>/` that contains `personas.json` (every tester) and, per tester, a
folder with `persona.json`, plus a plan the user has approved with "go" or requested via launch mode. Add `persona-results/` to
`.gitignore` if the project uses git. Always show the time estimate:
`ceil(testers / slots) x ~8 minutes` (about 6 for devices mode; a criteria bundle is about 8 per phone; allow 32 for launch).

## 4. Pick devices

- iOS: from `ios_devices`. Small-phone: iPhone SE if present, else a regular iPhone. Tablet: an iPad.
- Android: from `android_avds`. Phones: a Pixel AVD. Tablet: a tablet AVD. Small-phone is
  done by the tool resizing the screen.
- **Never create a simulator or emulator, or download a system image, without asking.**
  If one is needed, say what and roughly how big (system images are 2 to 5 GB) and wait for a yes.
- If the user already has a device booted, ask before using it: "It's running your app; I'd
  wipe the app's data and restore settings afterwards. OK?" Devices you boot yourself are
  yours: you may wipe them, and you shut them down at the end.

## 5. Run in waves

If the run has the `kit` persona or the `leave-mid-save` check, read `references/slow-saves.md` first.

Wave size = the slot count from step 1 (use `slots.mixed` when a wave mixes platforms). Testers
queue behind devices: 6 testers on 2 devices is 3 waves. Reuse a device by resetting it, never by
booting more.

If a worker fails to reset or exits early, retry device.py reset on its assigned device before reuse. If cleanup fails, exclude that device and report the failure.

For each wave:

1. Boot what you need: `python3 "<skill dir>/../persona-tester/scripts/device.py" boot ios <udid>` or
   `boot android <avd>` (prints the serial). Install the app with `install <platform> <id> <path>`.
2. Start **one worker per tester, all in parallel** (several Agent calls in one message), using the
   prompt in `references/worker-prompt.md`. Starting this skill is the user's request for them.
   If subagents are unavailable, run the workers one after another yourself, following the
   `persona-tester` skill.
3. Wait for them. A worker that fails or times out is recorded as "did not finish". Do not rerun it unasked.
4. Before the next wave run `python3 "<skill dir>/scripts/preflight.py" --human`. If memory pressure
   is `warning`, drop to one phone at a time. If `critical`, stop and tell the user.

Tell the user progress in one line per wave ("Wave 2 of 3 done, 4 of 6 testers").

## 6. Wrap up

1. Shut down every device you booted: `device.py shutdown <platform> <id>`. Leave the user's own alone.
2. `python3 "<skill dir>/scripts/merge_reports.py" persona-results/<run>` writes `SUMMARY.md`. It
   adapts to the mode: a device matrix for devices, verdicts for bug reproduction. It also merges issues that
   several testers worded differently (a merged row says "also reported as ..."; split it by hand if it is
   wrong). Rows marked **mixed reasons** have testers who disagree on the cause: read what each said under
   "Merged issues", and tell the user when it is really two problems. The script also makes a `report.md` from `findings.json` for any tester that has none. If a worker could not
   save `findings.json`, write it from the reply the worker gave you before merging.
3. Tell the user, in about eight lines, what the mode file says to report. Never paste whole reports.
   Keep bugs, friction (a persona struggled but the app works) and test-setup problems apart, and say
   when a "would they keep it or pay" answer is a simulated opinion.
4. If there are defects with screenshots, offer once: "Turn the bugs into replayable tests?" On a yes run
   `python3 "<skill dir>/../persona-tester/scripts/to_maestro.py" persona-results/<run>/<tester> --issues`
   for each tester that has defects, and tell the user where the `flows/` folders are and that they run
   with `maestro test`. Never install Maestro unasked.
5. For personas runs, say once that they can ask any persona a follow-up question ("why did Marija stop?").
   Answer from the saved results, as `references/follow-up.md` describes.
6. Offer the natural next step: fix the top issue, then rerun the same run to confirm.

## Guardrails

- The preflight verdict is binding: never run more phones than `slots` allows.
- Workers only use test data and stop before real or uncertain payments or anything irreversible (the worker
  skill enforces this; repeat it in each worker prompt). The one exception is a test purchase: with
  `--sandbox-payments`, which you pass only after the user said the build uses test payments, or in the launch
  billing suite with the verified fixtures or authorized sandbox that `references/mode-launch.md` asks for.
- Results stay local. Screenshots can contain private data from the device.
- Windows is not supported (iOS needs macOS; the scripts target macOS and Linux).
