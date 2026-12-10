# Mode: devices (`/test-devices`)

Question it answers: **does the same task work on every phone setting, and does the app hold up when things go
wrong?** Largest text, right-to-left, small screen, tablet, dark mode, flaky or no connection; and the
**criteria** bundles: airplane mode, buying, interruptions, permissions, awkward conditions. No customer
interview. Same steps on every device, so results compare cleanly: pass or fail per setting or criterion.

## Ask (at most one question)

The **task** every phone must do, in one line. Take it from the user's text after the command.
If missing, propose one from the app (`.persona-testers/app.md` main screens, README, onboarding)
and ask for a yes: "Every phone will try to: read today's saint and fasting rule. OK?"

Optional words in the user's text: `quick` (4 settings), `full` (all, including network on
Android), `ios` or `android`. Default: the 6 standard settings on each platform that is available.

**Criteria words** pick bundles from `../persona-tester/references/criteria.json`: `connectivity`, `purchases`,
`interruptions`, `permissions`, `environment`, or `hard` for all of them (also "airplane mode", "offline" =
connectivity; "buying", "paywall", "checkout" = purchases). Criteria **replace** the settings matrix; add `quick`
or `full` to run both. If the user only says "more criteria" or "hard testing", offer `hard` and say it is
about 5 testers per platform.

- **purchases** only makes sense if the app sells something: check `.persona-testers/app.md`. If it does not,
  leave the bundle out and say so in one line.
- For purchases, ask once: "Does this build use test payments (a StoreKit test file, a Play license tester,
  Stripe test keys)? Say yes only if you are sure." On **yes** add `--sandbox-payments`: the tester may then
  complete a purchase with the test card or account, in that bundle only. On no or unsure, leave it out: testers
  then stop at the payment sheet and the two criteria that need a completed purchase are listed as n/a.
  Never offer this for a build that points at real payments.

## Build the run

Use the helper. It writes `personas.json` and one `persona.json` per setting and platform:

```bash
python3 "<skill dir>/scripts/make_run.py" devices persona-results/<YYYYMMDD-HHMM> \
  --task "<the task>" --platforms ios,android [--quick | --full] \
  [--criteria connectivity,purchases,... | --criteria all] [--sandbox-payments]
```

The settings come from `references/device-matrix.json`. Network settings are Android only (the iOS
Simulator cannot throttle the network); the helper skips them on iOS and says so. Each tester has
`kind: "device"`, no character to play, and the same goal.

A criteria tester checks one bundle on one phone (it does the task once, then each criterion in turn), so
count about 8 minutes per bundle per platform. The helper leaves out what a platform cannot do (the iOS
Simulator has no network control, rotation, battery or time zone) and lists it under `criteria_left_out`:
tell the user once which checks are Android-only so they are not surprised by the n/a cells.

Show the user a compact list (setting or bundle, platform, device) and the time estimate, then: **"Say go, or
tell me which to drop."** Remove folders and `personas.json` entries for anything they drop.

## Report to the user

A short matrix: setting by platform with pass or fail, then the top issues and which settings
caused them ("Fails at largest text on both platforms: the Save button is cut off"). For criteria, the count
("3 of 17 checks failed") and the failed ones by name with the platform ("Airplane mode mid-task: Save spins
forever, Android"). Say which checks were n/a and why. Path to `SUMMARY.md`, which has the full tables.
