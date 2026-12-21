# Interruptions and recovery

Use only your assigned, exclusive simulator or emulator with test data. Never dial a number,
change host networking or touch the system UI to simulate events. Use setup with --app-id.
Keep the normal screenshot loop, including during interruptions. Reserve actions for recovery.

## Choose where to interrupt

Start with an uninterrupted baseline unless reproducing a bug. For deep runs map reachable
tabs, nested menus, sheets and exits within scope. Record unvisited branches. Prioritize
requested cases, then try each applicable row at least once before repeating combinations.
Use different checkpoints on subsequent passes. Recreate the same starting state each time.

| Checkpoint | Try | Verify after returning |
|---|---|---|
| Half-written form with keyboard open | Ring then cancel, separately Home then resume | Exact draft, selection, focus, validation and back stack |
| Playback, recording or timer | Ring, answer, restore | Pause or continue per product rules, correct elapsed time, no duplicate audio or unintended recording |
| Loading, search, upload or sync | Airplane during request, restore, retry if safe | Clear status, no endless spinner, correct final data, no duplicate records |
| Before fetching, then while disconnected | Airplane, open uncached content, navigate back, restore | Cached vs fresh data, usable error and recovery without reinstall |
| Just after a reversible local save | Home, resume, then separately restart | Exactly one saved item after reopening, consistent list and detail |
| Onboarding, permission dialog or modal | Cancel or deny where safe, leave and return | No trap, usable alternative or retry, no sensitive data revealed |
| Lists, inputs and navigation | Empty, long, Unicode where supported, bounds, repeated taps on safe controls, scroll to end, back and re-enter | Stable ordering, no clipped controls, stale results or stacked screens |

If relevant, list remaining hardware and OS cases such as low storage, Bluetooth changes,
lock/unlock, notifications and real cellular handoff as untested when the driver lacks support.
Never simulate a successful test by describing it.

## Commands

Use `device.py interrupt <platform> <id> <event>` one event at a time.

- Both platforms: `key <platform> <id> home` then interrupt with `resume`. Verify the app
  returned. For a separate forced restart use `launch <platform> <id> <app>` without --fresh.
  A forced restart is different from OS memory pressure.
- Android emulator only: `ring` injects a synthetic incoming call. Confirm it appeared.
  Optionally use `answer` for the connected case. Use `restore` to end it, then `resume` if needed.
- Android emulator only: `airplane` then `restore`. Check actual connectivity with an uncached
  request. Wi-Fi can remain active. Only claim offline coverage with evidence of lost connectivity.
- Always restore before another event or upon error. Reset retries pending cleanup. If reset fails,
  report it and keep that device out of rotation until reset succeeds. Never treat an unsupported
  command, a missed loading window or an unconfirmed event as a pass. Home is a separate case
  on iOS and cannot establish call or radio behavior. Maestro exports mark manual steps.

## Evidence

Add an `interruptions` array to findings.json and summarize it in report.md. Include requested
and planned cases even when skipped. Use pass, fail, unsupported, blocked or untested.
Cite before, during and after screenshots or explain the gap. File observed defects as issues too.

```json
{"interruptions":[{"checkpoint":"draft with keyboard","event":"ring then cancel","result":"fail","evidence":"07 draft, 08 call, 09 empty field after return"}]}
```
