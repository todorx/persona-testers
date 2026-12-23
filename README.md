<div align="center">

<img src="assets/logo.svg" alt="" width="96" height="96">

# persona-testers

**AI testers on your own phones: your ideal customers, every phone setting, one feature at a time.**

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![iOS + Android](https://img.shields.io/badge/platforms-iOS%20%2B%20Android-blue)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-orange)
![Python standard library only](https://img.shields.io/badge/python-standard%20library%20only-lightgrey)

**[Quick start](#quick-start)** · **[Commands](#commands)** · **[Safe on your machine](#safe-on-your-machine)** · **[Design](docs/design.md)** · **[Contributing](#contributing)**

</div>

No test scripts to write. Each tester is a Claude Code agent with its own iOS Simulator or Android
emulator on your Mac. It plays a person (a shop owner on an older phone, a retiree at the largest text
size, an Arabic reader who expects every screen to flow right to left), uses your app, and writes a
bug report with numbered screenshots. A lead agent first checks that your computer can take the load,
asks who your customer is, and merges everything into one summary.

It runs on your machine inside your own Claude Code session: no cloud runners, no accounts, and the
only cost is your model usage. Built for apps that run in a simulator or emulator; tested with Flutter so far.

## Quick start

```text
/plugin marketplace add todorx/persona-testers
/plugin install persona-testers@persona-testers
```

Then, in your app's project:

```text
/persona-testers:test-init
/persona-testers:test-personas
```

`test-init` is a one-time setup of the project: it checks your tools, records the app's ids, languages and
screens in `.persona-testers/app.md`, keeps the results out of git, and can save your ideal customer. You can
skip it: any other command runs it first when the project is not set up yet, then carries on with what you
asked for. `test-personas` asks about your ideal customer, shows you the personas it will play, and waits for
"go". iOS needs
[AXe](https://github.com/cameroncooke/AXe) to tap and type; it asks before installing it
(`brew install cameroncooke/axe/axe`). Android needs the SDK with `adb`, the emulator and one AVD.

<details>
<summary>What a run looks like</summary>

```text
You:    /persona-testers:test-personas
Lead:   This project isn't set up yet, so I'll do the one-time setup first.
        Found: Flutter app, iOS com.example.shop and Android com.example.shop, 2 phones at a time. Right?
You:    ok
Lead:   Got a document about your customers? Drop it in, or skip.
Lead:   Who is your ideal customer, and where? One line is fine.
You:    Small shop owners in North Macedonia, price-sensitive
Lead:   Here's who I'll test as. Fix anything that's wrong:
          1. Marija, 41, Skopje: older Android, looks for the free option first (assumed)
          2. Goran, 55, Bitola: distrusts entering a card, weak connection (assumed)
          + 2 edge-case testers: largest text, right-to-left
        Running 2 phones at a time, about 25 minutes. Say go.
You:    go
        ... one line per batch ...
Lead:   6 of 6 finished. Top issues: ...  Full summary: persona-results/20261208-1530/SUMMARY.md
```

</details>

## Before launch

Run `/persona-testers:test-launch` or ask “Test everything before launch, including subscriptions.”
Five suites per platform cover accounts, core journeys, billing, interruption recovery and device
accessibility. The agent discovers app-specific journeys and reports failures and missing evidence
in SUMMARY.md. Transaction outcomes require isolated fixtures or an authorized verified sandbox.
Without one, the agent checks safe controls and marks unverified purchases as blocked.

## Commands

| Command | Question it answers | It asks you |
|---|---|---|
| `/persona-testers:test-init` | Does the tool know this app and this machine well enough to start? (once per project) | To confirm the app's facts, and optionally your ideal customer in one line |
| `/persona-testers:test-personas` | Do my target customers get what they came for? | Your ideal customer and market (one line, plus an optional document) |
| `/persona-testers:test-devices` | Does one task work on every phone setting (largest text, right-to-left, small screen, tablet, dark mode), and does the app hold up under hard criteria (airplane mode, purchases, interruptions, permissions)? | The task, in one line |
| `/persona-testers:test-launch` | What could block release? | Optional critical journeys and sandbox details |
| `/persona-testers:test-feature "<what>"` | Does this feature work end to end? Does this bug report reproduce? | Nothing beyond the brief |

Examples: `/persona-testers:test-personas ios`, `/persona-testers:test-devices quick open the calendar`,
`/persona-testers:test-devices hard buy the premium plan`,
`/persona-testers:test-feature bug: tapping Evening prayer crashes the app`.
To use the short forms `/test-init`, `/test-personas`, `/test-devices`, `/test-feature` and `/test-launch`
without installing the plugin, copy the skills and commands into a project with the sync script, and run it again after every update:

```bash
python3 scripts/sync.py --new ~/path/to/app     # first time
python3 scripts/sync.py                         # later: every project listed in .sync-projects
python3 scripts/sync.py --check                 # change nothing; exit 1 if a project is behind
```

It only touches its own files (the two skills and the commands, never your other skills or commands, and never
the project's `.persona-testers/`), and it never commits. `.sync-projects` is one project path per line and is
ignored by git.

<details>
<summary>Persona, device and feature modes</summary>

| Mode | What you get |
|---|---|
| **Personas** | About 4 testers built from your customer and their market, plus 2 edge-case testers. Each tries to reach its goal and reports what got in the way. |
| **Devices** | The same task on 6 phone settings (`quick`: 4, `full`: 8 with flaky and offline on Android). A pass or fail matrix, so you see which setting breaks what. Add criteria words for the hard checks below. |
| **Feature** | One tester per platform follows your brief, then tries a few variations. For a bug report it pulls out the steps, replays them one at a time and returns `reproduced`, `not reproduced` or `unclear` per platform, with how many steps it could replay. |

</details>

## Hard criteria

Criteria are bundles of "what if it goes wrong" checks, built into the skills and run through `/test-devices`.
Name a bundle (`connectivity`, `purchases`, `interruptions`, `permissions`, `environment`) or say `hard` for all
five. One tester per bundle and phone does the task once normally, then works through the checklist and answers a
plain pass or fail for each, with a screenshot. They replace the settings matrix; add `quick` or `full` to run both.

| Bundle | Checks |
|---|---|
| `connectivity` | Opens in airplane mode, connection lost mid-task, recovery when it returns (no lost input, no double submit), slow and flaky connection |
| `purchases` | Price and terms clear before paying, cancelling at the pay sheet, restore purchases, paying offline, app killed at the pay step; with test payments also a declined card and a completed purchase that unlocks and survives a restart |
| `interruptions` | Leave and return, the system killing the app, rotation, double-tapping the main button, going back while a save is still running |
| `permissions` | Saying no at the prompt, access taken away while using the app |
| `environment` | Low battery, time-zone change, a deep link from a cold start, long, empty and odd text |

The iOS Simulator cannot cut the network, rotate, drain a battery or change time zone, and has no switch for the
camera or notification permission. Those checks run on Android and show as "n/a: not possible on iOS" on iOS,
never as a pass. **Purchases never use real money:** testers stop at the pay sheet unless you confirm the build uses
test payments (a StoreKit test file, a Play license tester, Stripe test keys). Then, in that bundle only, they may
finish a purchase with a published test card.

The criteria live in [`skills/persona-tester/references/criteria.json`](skills/persona-tester/references/criteria.json):
add your own by copying an entry.

## Findings you can trust

A simulated person being annoyed is not the same as a bug, so every issue says who is at fault:

| Type | Meaning | In the summary |
|---|---|---|
| **bug** | The app is wrong whoever uses it | Counted, ranked, with the screenshots that prove it |
| **friction** | It works, but this persona struggled | Listed apart, as questions for real users |
| **test setup** | The tooling got in the way (keyboard, emulator) | Left out of the counts |

When several testers report the same problem it becomes one issue, but the summary keeps what each of them said
and marks it **mixed reasons** when they disagree on the cause.

Customer personas also answer three questions in character at the end: would you keep this app, would you pay,
what confused you. Answers must come from what happened on screen; the summary labels them as simulated
opinions to check with real people. Each tester also logs the screens it saw, flags when it is going in
circles, and lists what it did not reach.

**Ask them afterwards.** Once a run is done you can ask any persona a follow-up ("why did Marija stop at
the paywall?"). The answer comes from that persona's saved run, cites the screenshots, says "I never got that
far" when the run doesn't show it, and needs no phone. If a question needs something the run never tried,
the lead offers to send that persona back in with it as the goal.

**Bugs become tests.** Every action is logged, so a bug's path can be exported as a
[Maestro](https://maestro.dev) flow that replays without AI:

```bash
python3 skills/persona-tester/scripts/to_maestro.py persona-results/<run>/<tester> --issues
```

## Safe on your machine

Simulators and emulators are heavy. Before booting anything the lead runs a capacity check:

- It measures **available** memory (not just total), swap, memory pressure, CPU cores and what any
  running emulators really use, then allows only as many phones as fit.
- Testers queue behind devices: 30 personas can run through 2 phones, one batch at a time, with each
  phone's settings reset in between.
- It never installs, builds or downloads without asking, and tells you the size first.
- It only shuts down devices it started itself, and asks before touching one you already have open.
- Testers use fake data only and stop before real or uncertain payments or anything irreversible. The one
  exception is a test purchase, and only after you confirm the build uses test payments.

## How the personas are built

<details>
<summary>From your customer, not from a template</summary>

You give one line about your ideal customer and their country, and optionally a document. The lead reads
your app (README, store listing, onboarding text, translations) and turns the market into behaviours a
tester can act on: what people there pay for, what they trust, which phones and connections they have,
which language. Anything inferred is marked **assumed** and shown to you before the run, so you can correct it.
Two fixed edge-case personas always join (largest text, right-to-left, small screen, bad connection),
because customer-shaped personas miss those bugs.

</details>

<details>
<summary>What is in a run folder</summary>

```text
persona-results/20261208-1530/
  SUMMARY.md          issues grouped and ranked, a matrix or verdicts depending on the mode
  personas.json       who tested
  marija/
    persona.json
    findings.json     machine-readable issues, score and what was not covered
    report.md         the tester's story, or one made from findings.json
    01.png 02.png     a screenshot after every action
    trace.jsonl       every action taken, in order
    coverage.json     screens seen, repeat views, actions used
    flows/            Maestro flows for the bugs (after to_maestro.py)
```

The skill adds the folder to `.gitignore`: screenshots can contain private data from the device.

</details>

## Requirements

- macOS (iOS needs Xcode and AXe) or Linux (Android only). Windows and physical devices are not supported.
- Android: the SDK with `adb`, the emulator and at least one AVD.
- Python 3.8 or newer. Standard library only.

## Limits

This is an early version (0.3).

- The iOS Simulator cannot throttle the network; Android typing is ASCII only; per-app language needs Android 13 or newer.
- Leaving a screen mid-save can only be caught if the save is slow enough. For that, `slow_proxy.py` holds the answers of a test server (see [the demo](examples/late-save-demo)); it needs a build whose server address you can set, and does not carry WebSockets. A save that was too fast is reported as not tested, not as a pass.
- Some Flutter and game screens expose few controls, so the tester falls back to reading screenshots.
- Personas encode assumptions about a market. They are shown to you first so you can correct them.
- Simulated users generate hypotheses, not evidence. Their "would pay" answers are a prompt for real interviews.
- Maestro flows are a starting point: check the target text and add the assertion before relying on one.
- The model's reading of a screenshot sets the quality of the findings.

## Contributing

Ideas that would help: typing non-ASCII text on Android, a network-throttling answer for iOS, comparing two
builds, annotated screen recordings, more edge-case personas, detecting React Native and Expo projects, and CI for the unit tests.
Open an issue before a big change. Run the tests with:

```bash
python3 -m unittest discover -s tests
```

## Acknowledgements

Inspired by [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) by Pierre
Raffalli (MIT), which runs AI personas on simulators and emulators in CI. persona-testers is an
independent implementation for your own machine, with a capacity check and a customer interview
added; its report format (`findings.json` and the severity levels) follows the same conventions.
iOS taps and typing use [AXe](https://github.com/cameroncooke/AXe).

Several ideas come from published research on LLM testing agents. The persona `traits` follow
[PersonaTester](https://arxiv.org/html/2603.24160v1) (mindset, exploration, habit); the end-of-run
interview follows [UXAgent](https://arxiv.org/pdf/2504.09407); replaying a bug report step by step follows
[AdbGPT](https://arxiv.org/html/2306.01987v3); the screen memory that stops a tester going in circles is
in the spirit of [GPTDroid](https://arxiv.org/pdf/2310.15780) and [LLM-Explorer](https://arxiv.org/html/2505.10593v1);
and separating bugs from a simulated person's frustration answers a warning in a
[CHI'26 workshop paper](https://ceur-ws.org/Vol-4249/paper4.pdf). These are ideas, not code: nothing is copied.

---

Made by [todorx](https://github.com/todorx) · MIT license

## Deep interruption testing

Try `/persona-testers:test-feature deep test draft editing and sync during incoming calls and airplane mode`.
For a broader sweep, ask to deep test the whole app. The fleet plans up to 100 actions per platform,
checks recovery and lists skipped cases in the summary. Android emulators support simulated calls
and airplane mode where available. Both platforms can background, resume and restart the app.
Maestro replay requires manual interruption steps. See the [test matrix](skills/persona-tester/references/interruptions.md).
