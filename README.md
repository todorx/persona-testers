# persona-testers

Test your mobile app on local iOS Simulators and Android emulators with a fleet of AI
personas built from **your ideal customer**, without writing test scripts. It checks that your
computer can take the load before it starts anything.

Two skills for [Claude Code](https://claude.com/claude-code):

| Skill | What it does |
|---|---|
| `persona-fleet` | The team lead, with three modes (personas, devices, feature). Checks your machine, plans the run with you, runs the testers in safe batches, merges the results into one `SUMMARY.md`. |
| `persona-tester` | The worker. Plays one persona on one phone: looks at a screenshot after every action, taps, types, scrolls, and writes a bug report. |

## Install

```text
/plugin marketplace add todorx/persona-testers
/plugin install persona-testers@persona-testers
```

Or copy `skills/persona-fleet` and `skills/persona-tester` into `~/.claude/skills/` (all projects)
or `<project>/.claude/skills/` (one project). Copy `commands/*.md` to `.claude/commands/` for short commands.

## Use

In your app's project. Three commands, one per question:

| Command | Question it answers | Asks you |
|---|---|---|
| `/persona-testers:test` | Do my target customers get what they came for? | Your ideal customer and market (one line, plus an optional document) |
| `/persona-testers:test-devices` | Does one task work on every phone setting: largest text, right-to-left, small screen, tablet, dark mode, offline? | The task, in one line |
| `/persona-testers:test-feature "<what>"` | Does this feature work end to end? Does this bug report reproduce? | Nothing beyond the brief |

Examples: `/persona-testers:test ios`, `/persona-testers:test-devices quick open the calendar`,
`/persona-testers:test-feature bug: tapping Evening prayer crashes the app`. Copy
`commands/*.md` into your project's `.claude/commands/` for the short forms `/test`,
`/test-devices` and `/test-feature`.

Each shows you the plan and waits for "go". Afterwards you get `persona-results/<run>/SUMMARY.md`
and a short digest in the chat: a list of issues for personas, a pass or fail matrix for devices,
a verdict per platform for bugs.

## Safe on your machine

Before booting anything, `preflight.py` measures available RAM (not just total), swap, memory
pressure, CPU cores and the real size of emulators already running, then allows only as many phones
as fit. Personas queue behind devices, so 30 personas can run through 2 phones. It never installs,
builds or downloads without asking, and it only shuts down devices it started itself.

## Requirements

- macOS (iOS needs Xcode and [AXe](https://github.com/cameroncooke/AXe): `brew install cameroncooke/axe/axe`)
  or Linux (Android only). Android needs the SDK with `adb`, the emulator and at least one AVD.
- Python 3.8 or newer. Standard library only.

## Limits

- iOS Simulator cannot throttle the network; Android typing is ASCII only; per-app language needs Android 13+.
- Some Flutter or game screens expose few controls, so the tester falls back to reading screenshots.
- Personas encode assumptions about a market. They are shown to you first so you can correct them.
- Windows and physical devices are not supported.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Acknowledgements

Inspired by [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers) by Pierre
Raffalli (MIT), which runs AI personas on simulators and emulators in CI. persona-testers is an
independent implementation for your own machine, with a capacity check and a customer interview
added; its report format (`findings.json` and the severity levels) follows the same conventions.
iOS taps and typing use [AXe](https://github.com/cameroncooke/AXe).

## License

MIT
