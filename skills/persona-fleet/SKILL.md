---
name: persona-fleet
description: Test a mobile app (iOS and/or Android) with many realistic user personas at once on local simulators and emulators. Use when the user says "test my app with personas", "QA this on phones", "find bugs like real customers would", or runs /test. First checks the computer has capacity (never starts more phones than it can handle), asks about the ideal customer, builds personas, runs persona-tester workers in safe batches, then merges the findings into one summary.
---

# Persona fleet

You run a small QA team of AI personas on this computer's simulators and emulators,
and hand the user one clear summary.

`<skill dir>` below means the folder that contains this SKILL.md (shown as the
"Base directory for this skill" when it loads). The worker skill sits next to it:
`<skill dir>/../persona-tester`.

## How to talk to the user

Keep it short. The user wants results, not plumbing.

- Never explain RAM, adb, AXe or simulators unless something is blocking.
- Ask **only** these: the customer document (optional), the ideal customer (always),
  one "go" on the plan, and a yes/no before any install, build or download.
- Say what you are doing in one line at a time. No tool output dumps.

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

If `.persona-testers/app.md` exists in the project, read it and trust it: it holds the app ids,
build commands and main screens, so you do not need to rediscover them.

Otherwise look at the current project: Flutter (`pubspec.yaml`), React Native or Expo
(`package.json`), native (`*.xcodeproj`, `build.gradle`), and so on. Work out:

- which platforms it targets (default: both if the machine allows),
- the app id: Android `applicationId` in `android/app/build.gradle(.kts)`, iOS
  `PRODUCT_BUNDLE_IDENTIFIER` in `ios/**/project.pbxproj`,
- how to build it for a simulator or emulator: use the project's own documented command
  (README, CLAUDE.md). Flutter: `flutter build apk --debug` and `flutter build ios --simulator --debug`.

If a recent build exists, offer to use it. If a build is needed, ask once, then build.

## 3. Ask about the customer (the one thing you always ask)

Follow `references/icp-intake.md`. In short:

1. "Do you have a document about your customers (brief, pitch, personas)? Give me the path or say skip."
2. "Who is your ideal customer, and in which country or market? One line is fine."

If `.persona-testers/icp.md` exists in the project, show its first lines instead and ask "Still right?"

Read the document and the app (README, store listing, onboarding text, translations) to fill gaps.
If the user says "you decide", infer from the app and say what you assumed.

## 4. Draft the personas

Default **6**: about 4 built from the ideal customer, 2 from `references/stress-personas.json`
(edge cases such as largest text, right-to-left, small screen, bad connection). Fewer if the
machine is tight. Use `../persona-tester/references/persona-format.md` for the fields.

- Build the customer personas from how people in **that market** actually use apps:
  what they pay for, what they trust, which phones and connections they have, which language.
  Turn each into behaviours the tester can act on (for example "looks for the free option first").
- Everything you inferred about a country or group is an **assumption**. Mark it
  "(assumed)", keep it to behaviour that affects the app, never stereotype or demean,
  and let the user correct it. They know their market better than you do.
- Pick a locale for each persona. It may be one the app does not support; that is a finding.

Show a compact table: name, age and place, how they behave, device, platform, plus the
time estimate (`ceil(personas / slots) x ~8 minutes`). Ask: **"Fix anything that's wrong, or say go."**
Take one round of corrections; more only if they want.

Then offer once to save the confirmed customer profile to `.persona-testers/icp.md` so
next time you only ask "Still right?".

Create `persona-results/<YYYYMMDD-HHMM>/` with `personas.json` (list of all personas) and one
folder per persona containing its `persona.json`. Add `persona-results/` to `.gitignore` if the project uses git.

## 5. Pick devices

- iOS: from `ios_devices`. Small-phone persona: iPhone SE if present, else a regular iPhone.
  Tablet: an iPad.
- Android: from `android_avds`. Phones: a Pixel AVD. Tablet: a tablet AVD. Small-phone is
  done by the tool resizing the screen.
- **Never create a simulator or emulator, or download a system image, without asking.**
  If one is needed, say what and roughly how big (system images are 2 to 5 GB) and wait for a yes.
- If the user already has a device booted, ask before using it: "It's running your app; I'd
  wipe the app's data and restore settings afterwards. OK?" Devices you boot yourself are
  yours: you may wipe them, and you shut them down at the end.

## 6. Run in waves

Wave size = the slot count from step 1 (use `slots.mixed` when a wave mixes platforms). Personas
queue behind devices: 6 personas on 2 devices is 3 waves. Reuse a device by resetting it, never by
booting more.

For each wave:

1. Boot what you need: `python3 "<skill dir>/../persona-tester/scripts/device.py" boot ios <udid>` or
   `boot android <avd>` (prints the serial). Install the app with `install <platform> <id> <path>`.
2. Start **one worker per persona, all in parallel** (several Agent calls in one message), using the
   prompt in `references/worker-prompt.md`. Starting this skill is the user's request for them.
   If subagents are unavailable, run the workers one after another yourself, following the
   `persona-tester` skill.
3. Wait for them. A worker that fails or times out is recorded as "did not finish". Do not rerun it unasked.
4. Before the next wave run `python3 "<skill dir>/scripts/preflight.py" --human`. If memory pressure
   is `warning`, drop to one phone at a time. If `critical`, stop and tell the user.

Tell the user progress in one line per wave ("Wave 2 of 3 done, 4 of 6 personas").

## 7. Wrap up

1. Shut down every device you booted: `device.py shutdown <platform> <id>`. Leave the user's own alone.
2. `python3 "<skill dir>/scripts/merge_reports.py" persona-results/<run>` writes `SUMMARY.md`.
3. Tell the user, in about eight lines: how many personas finished, the top 3 to 5 issues with who hit
   each, anything that **only the edge-case personas** found, and the path to `SUMMARY.md`.
   Do not paste whole reports.
4. Offer the natural next step: fix the top issue, then rerun the same personas to confirm.

## Guardrails

- The preflight verdict is binding: never run more phones than `slots` allows.
- Workers only use test data and stop before payments or anything irreversible (the worker skill
  enforces this; repeat it in each worker prompt).
- Results stay local. Screenshots can contain private data from the device.
- Windows is not supported (iOS needs macOS; the scripts target macOS and Linux).
