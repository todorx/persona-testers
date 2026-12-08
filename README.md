<div align="center">

<img src="assets/logo.svg" alt="" width="96" height="96">

# persona-testers

**AI testers on your own phones: your ideal customers, every phone setting, one feature at a time.**

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![iOS + Android](https://img.shields.io/badge/platforms-iOS%20%2B%20Android-blue)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-orange)
![Python standard library only](https://img.shields.io/badge/python-standard%20library%20only-lightgrey)

**[Quick start](#quick-start)** · **[Commands](#three-commands-three-questions)** · **[Safe on your machine](#safe-on-your-machine)** · **[Design](docs/design.md)** · **[Contributing](#contributing)**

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
/persona-testers:test
```

It asks about your ideal customer, shows you the personas it will play, and waits for "go". iOS needs
[AXe](https://github.com/cameroncooke/AXe) to tap and type; it asks before installing it
(`brew install cameroncooke/axe/axe`). Android needs the SDK with `adb`, the emulator and one AVD.

<details>
<summary>What a run looks like</summary>

```text
You:    /persona-testers:test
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

## Three commands, three questions

| Command | Question it answers | It asks you |
|---|---|---|
| `/persona-testers:test` | Do my target customers get what they came for? | Your ideal customer and market (one line, plus an optional document) |
| `/persona-testers:test-devices` | Does one task work on every phone setting: largest text, right-to-left, small screen, tablet, dark mode, offline? | The task, in one line |
| `/persona-testers:test-feature "<what>"` | Does this feature work end to end? Does this bug report reproduce? | Nothing beyond the brief |

Examples: `/persona-testers:test ios`, `/persona-testers:test-devices quick open the calendar`,
`/persona-testers:test-feature bug: tapping Evening prayer crashes the app`.
Copy `commands/*.md` into your project's `.claude/commands/` for the short forms `/test`, `/test-devices`
and `/test-feature`.

<details>
<summary>The three modes, one by one</summary>

| Mode | What you get |
|---|---|
| **Personas** | About 4 testers built from your customer and their market, plus 2 edge-case testers. Each tries to reach its goal and reports what got in the way. |
| **Devices** | The same task on 6 phone settings (`quick`: 4, `full`: 8 with flaky and offline on Android). A pass or fail matrix, so you see which setting breaks what. |
| **Feature** | One tester per platform follows your brief, then tries a few variations. For a bug report it follows the steps exactly and returns `reproduced`, `not reproduced` or `unclear` per platform. |

</details>

## Safe on your machine

Simulators and emulators are heavy. Before booting anything the lead runs a capacity check:

- It measures **available** memory (not just total), swap, memory pressure, CPU cores and what any
  running emulators really use, then allows only as many phones as fit.
- Testers queue behind devices: 30 personas can run through 2 phones, one batch at a time, with each
  phone's settings reset in between.
- It never installs, builds or downloads without asking, and tells you the size first.
- It only shuts down devices it started itself, and asks before touching one you already have open.
- Testers use fake data only and stop before payments or anything irreversible.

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
    report.md         the tester's story, issue by issue
    findings.json     machine-readable issues and score
    01.png 02.png     a screenshot after every action
```

The skill adds the folder to `.gitignore`: screenshots can contain private data from the device.

</details>

## Requirements

- macOS (iOS needs Xcode and AXe) or Linux (Android only). Windows and physical devices are not supported.
- Android: the SDK with `adb`, the emulator and at least one AVD.
- Python 3.8 or newer. Standard library only.

## Limits

This is an early version (0.1).

- The iOS Simulator cannot throttle the network; Android typing is ASCII only; per-app language needs Android 13 or newer.
- Some Flutter and game screens expose few controls, so the tester falls back to reading screenshots.
- Personas encode assumptions about a market. They are shown to you first so you can correct them.
- The model's reading of a screenshot sets the quality of the findings.

## Contributing

Ideas that would help: typing non-ASCII text on Android, a network-throttling answer for iOS, comparing two
builds, more edge-case personas, detecting React Native and Expo projects, and CI for the unit tests.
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

---

Made by [todorx](https://github.com/todorx) · MIT license
