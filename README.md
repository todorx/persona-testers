# persona-testers

Test your mobile app on local iOS Simulators and Android emulators with a fleet of AI
personas built from **your ideal customer**, without writing test scripts. It checks that your
computer can take the load before it starts anything.

Two skills for [Claude Code](https://claude.com/claude-code):

| Skill | What it does |
|---|---|
| `persona-fleet` | The team lead. Checks your machine, asks who your customer is, builds personas, runs them in safe batches, merges the results into one `SUMMARY.md`. |
| `persona-tester` | The worker. Plays one persona on one phone: looks at a screenshot after every action, taps, types, scrolls, and writes a bug report. |

## Install

```text
/plugin marketplace add todorx/persona-testers
/plugin install persona-testers@persona-testers
```

Or copy `skills/persona-fleet` and `skills/persona-tester` into `~/.claude/skills/` (all projects)
or `<project>/.claude/skills/` (one project). Copy `commands/test.md` to `.claude/commands/` to get a
short `/test`.

## Use

In your app's project:

```text
/persona-testers:test            # or /test if you copied the command into the project
/persona-testers:test ios 4      # iOS only, 4 personas
```

It asks for a customer document (optional) and one line about your ideal customer and market,
shows the personas it will play, and waits for "go". Afterwards you get `persona-results/<run>/SUMMARY.md`
and a short digest in the chat.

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
