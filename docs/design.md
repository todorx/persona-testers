# Design: persona-testers

## Intent

Let a developer test their mobile app the way many different real people would use it,
using only their own computer, and get one clear list of what to fix. Test scripts are
not written: AI personas explore the app on real simulators and emulators.

## Goals

- Two skills: a **worker** (one tester, one phone) and a **fleet** (many testers, safely).
- Three modes of the fleet, one command each, because they answer different questions: **personas**
  (`/test`: do my customers get what they came for?), **devices** (`/test-devices`: does one task
  work on every phone setting?) and **feature** (`/test-feature`: does this feature work, does this
  bug reproduce?). The modes share the worker, the capacity check and the summary.
- **Never crash the user's computer.** Measure capacity before booting anything; never
  run more phones than the measurement allows; never download or install without asking.
- Personas come from the user's **ideal customer** and their market, plus a fixed set of
  edge-case ("stress") personas.
- Short conversation: a customer document (optional), the ideal customer (always), one "go".

## Non-goals

- Not a CI service, dashboard or hosted app. It runs locally, in the user's agent session.
- Not a replacement for scripted tests (Maestro, Appium): it finds what nobody thought to test.
- Windows is not supported. Physical devices are not supported.

## Approaches considered

| Approach | Verdict |
|---|---|
| **Agent skills in a plugin** (chosen) | The engine is already an agent plus device scripts. Zero hosting, installs in one command, works from the user's own project. |
| Standalone app / service | Only worth it if other people run it or a shared dashboard is needed. Can be layered on later, because the output is plain files. |
| Fork the existing GitHub-Actions template | Runs in CI on free runners, but needs setup, secrets and a public repo, and is not capacity-aware on a laptop. |

Persona source, for the fleet: asking only (accurate but tiring), inferring only (fast but
generic), or **infer from the app and documents, then confirm** (chosen), with a fixed stress
set because customer-shaped personas miss text-size, right-to-left and small-screen bugs.

## Decisions

- One repo that is both a Claude Code plugin and a marketplace, so it installs with
  `/plugin marketplace add` and its skill folders can also be copied by hand.
- Modes are thin: a command picks the mode, a mode file plans the run, `make_run.py` builds the
  deterministic runs (device matrix, feature checks). Only the personas mode needs creative drafting.
- **One driver tool** (`device.py`) with identical commands for iOS (`xcrun simctl` and AXe) and
  Android (`adb`), so the worker prompt is platform-agnostic.
- **Personas are data, devices are a pool.** 30 personas can queue through 2 devices; a device is
  reconfigured and restored per persona. This is what keeps memory use bounded.
- Capacity is computed from available RAM (not total), swap and memory pressure, CPU cores, and
  the real size of emulators already running. The verdict is binding.
- Workers use test data only and stop before payments or other irreversible steps.
- Results are plain files (`personas.json`, per-persona `report.md` and `findings.json`,
  `SUMMARY.md`) kept in `persona-results/` and ignored by git.

## Known limits

- iOS cannot throttle the network; Android typing is ASCII only; per-app language needs Android 13+.
- Apps that expose few accessibility elements (some Flutter or game views) fall back to screenshots.
- Market behaviour inferred by the AI is an assumption and is shown for the user to correct.
