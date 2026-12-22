# Design: persona-testers

## Intent

Let a developer test their mobile app the way many different real people would use it,
using only their own computer, and get one clear list of what to fix. Test scripts are
not written: AI personas explore the app on real simulators and emulators.

## Goals

- Two skills: a **worker** (one tester, one phone) and a **fleet** (many testers, safely).
- Three test modes of the fleet, one command each, because they answer different questions: **personas**
  (`/test-personas`: do my customers get what they came for?), **devices** (`/test-devices`: does one task
  work on every phone setting?) and **feature** (`/test-feature`: does this feature work, does this
  bug reproduce?). The modes share the worker, the capacity check and the summary. A fourth, **init**
  (`/test-init`), sets a project up once.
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
- Results are plain files (`personas.json`, per-persona `findings.json` and `report.md`,
  `SUMMARY.md`) kept in `persona-results/` and ignored by git. `findings.json` is the source of truth:
  workers in a restricted harness cannot always write `report.md`, so the merge makes it from the findings
  (marked as generated, and never overwriting one a tester wrote).
- **Duplicates are merged by word overlap, conservatively.** Titles are reduced to stems and a few
  synonyms (cut off = clipped), and an issue joins a group when it is similar enough to the group's members
  on average (so a chain of loosely related titles cannot become one issue) and shares at least two words.
  On 50 real titles from an 8-tester run, hand-labelled, this cut 47 rows to 33 with no wrong merge; the
  threshold sits in the band where precision stayed at 100%. Merging two different problems hides one, which
  is worse than leaving a duplicate, so a merged row lists how the others worded it.
  Similar wording can still hide different reasons, so the summary also lists each tester's own cause and detail
  for every merged issue, and marks it **mixed reasons** when the causes disagree.
- **`--fresh` really means fresh.** On iOS the simulator's preferences daemon keeps old values in memory
  after the app's files are deleted, so it is restarted too; on Android clearing the app also drops the
  per-app language `setup` gave it, so the language is applied again.

- **Who is at fault is part of every finding** (`cause`: defect, friction, environment, unclear). A
  simulated user's frustration is not proof of a bug; friction is shown apart and test-setup problems
  are not counted. Every blocker or major must cite a screenshot.
- **Opinions are labelled as such.** Customer personas end with a short in-character debrief (keep it,
  pay for it, what confused them). It must be grounded in what happened on screen and in the persona's
  behaviours, and the summary calls it hypotheses for real interviews.
- **Personas differ by `traits`** (mindset, exploration, habit), not only by profile, so a group does not
  repeat the same exploration.
- **The tool remembers, the model decides.** `device.py` logs every action (`trace.jsonl`) and compares each
  screenshot with earlier ones (`coverage.json`), so the tester is told when it is going in circles and how
  many actions are left. This is cheap, needs no extra model calls, and keeps long runs bounded.
- **Bug reports are replayed as steps.** The lead extracts steps, expected and actual results; the tester
  replays them one at a time, searches briefly when a step is missing, and the summary shows how many
  steps could be replayed.
- **A finished run can be questioned.** The lead answers a follow-up as the persona, using only the saved
  files (persona, findings, report, coverage, trace, screenshots), cites screenshots, admits when the run
  does not show something, and offers a new run when the question needs fresh evidence. No devices are used.
  Inspired by being able to chat with an agent after a simulation in MiroFish (AGPL, so ideas only).
- **A finding can become a test.** The trace converts to a Maestro flow up to the screen where the
  problem showed. We chose Maestro because its flows are plain YAML and run without a model. The flow is
  a draft: the expected result still has to be asserted by a person.
- **Setup is one command, and the others cannot skip it.** `/test-init` checks the tools, records the app's
  facts in `.persona-testers/app.md` and keeps `persona-results/` out of git. Every other mode starts with a
  gate in the fleet skill (not in each command file, so plugin and copied commands behave the same): if
  `app.md` is missing it runs init first and then carries on with what the user asked for. `app.md` is the
  marker because the fleet already trusted it, so a project that has one needs no migration. The facts that
  files can state (ids, versions, languages, existing builds, the gitignore line) come from a tested script;
  the model only adds what needs reading (who the app is for, accounts, payments).

- **Hard conditions are criteria, bundled in the skills.** A criterion is a plain pass/fail question with the
  steps to apply a condition (airplane mode, a revoked permission, a killed process). They live in one file
  (`persona-tester/references/criteria.json`) and run through `/test-devices` as bundles: one tester per bundle
  and phone does the task once, then the checklist, because applying a condition on a phone already set up is
  cheaper than a new tester per check. The conditions are `device.py` commands that record what they changed
  so `reset` puts it back. Where the iOS Simulator cannot do a thing (network, rotation, battery, time zone,
  the camera and notification switches) the command fails with "not possible on iOS" and the summary shows n/a,
  because a quiet pass would be a lie. No new command: the question is the same as devices mode, "does it hold
  up", with more conditions.
- **Purchases stop at the pay sheet unless the user confirms test payments.** Real payments stay forbidden.
  Checking a price, cancelling, restoring and failing offline never need a charge. Completing a purchase is
  allowed only with `--sandbox-payments` (the user said the build uses a StoreKit test file, a Play license
  tester or Stripe test keys), only for the purchases bundle, only with a published test card, and the tester
  stops if the sheet shows no test marker. The flag is the lead's to set, never the tester's.

## Prior art

Device-control tools for agents already exist (agent-device, Argent, mobile-mcp, Appium MCP, Maestro MCP),
as do research systems that explore apps with an LLM (DroidAgent, GPTDroid, LLM-Explorer) and persona-driven
testers (PersonaTester, UXAgent, which is web-only). We did not find one that combines personas built from
your own customer and market, a capacity check that bounds how many phones run, and one merged report.
That combination is what this project adds; we kept our own driver rather than depend on another tool.

## Known limits

- iOS cannot throttle the network; Android typing is ASCII only; per-app language needs Android 13+.
- Apps that expose few accessibility elements (some Flutter or game views) fall back to screenshots.
- Market behaviour inferred by the AI is an assumption and is shown for the user to correct.
- Simulated users are good at finding what is broken and poor at predicting what people will pay for.
