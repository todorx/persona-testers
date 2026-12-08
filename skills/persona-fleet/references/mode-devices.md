# Mode: devices (`/test-devices`)

Question it answers: **does the same task work on every phone setting?** Largest text,
right-to-left, small screen, tablet, dark mode, flaky or no connection. No customer interview.
Same steps on every device, so results compare cleanly: pass or fail per setting.

## Ask (at most one question)

The **task** every phone must do, in one line. Take it from the user's text after the command.
If missing, propose one from the app (`.persona-testers/app.md` main screens, README, onboarding)
and ask for a yes: "Every phone will try to: read today's saint and fasting rule. OK?"

Optional words in the user's text: `quick` (4 settings), `full` (all, including network on
Android), `ios` or `android`. Default: the 6 standard settings on each platform that is available.

## Build the run

Use the helper. It writes `personas.json` and one `persona.json` per setting and platform:

```bash
python3 "<skill dir>/scripts/make_run.py" devices persona-results/<YYYYMMDD-HHMM> \
  --task "<the task>" --platforms ios,android [--quick | --full]
```

The settings come from `references/device-matrix.json`. Network settings are Android only (the iOS
Simulator cannot throttle the network); the helper skips them on iOS and says so. Each tester has
`kind: "device"`, no character to play, and the same goal.

Show the user a compact list (setting, platform, device) and the time estimate, then: **"Say go, or
tell me which to drop."** Remove folders and `personas.json` entries for anything they drop.

## Report to the user

A short matrix: setting by platform with pass or fail, then the top issues and which settings
caused them ("Fails at largest text on both platforms: the Save button is cut off"). Path to
`SUMMARY.md`, which has the full matrix table.
