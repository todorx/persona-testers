# Slow saves (optional)

A tester can only leave a screen mid-save if the save takes long enough. Phone network settings add too little
delay, and the iOS Simulator has none. `slow_proxy.py` sits between a **test build** and its **test server**: it
passes each save on at once and holds the answer for 8 seconds. Loading stays fast.

Use it when the run has the `kit` persona or the `leave-mid-save` check, and the app's server address can be set
at build time (an env file, `--dart-define`, a build setting; look in `.persona-testers/app.md`).

1. Ask once: "To catch late-save bugs I'd make a test build that talks to your test server through a slow proxy
   on this computer. Which test server address?" On no, or if there is only a production server, skip it and
   say that fast saves will be reported as not tested. **Never point it at production:** the saves are real.
2. Start it in the background and keep it running for the whole wave:
   `python3 "<skill dir>/../persona-tester/scripts/slow_proxy.py" --to <test server> --log persona-results/<run>/slow-saves.log`
   Add `--match` with the path of the saves if signing in becomes slow too, or if other calls use POST for loading.
3. Build with the server address set to `http://localhost:8899` (iOS Simulator) or `http://10.0.2.2:8899`
   (Android emulator). Pass it as a build option; do not edit or commit the user's config. Native apps may refuse
   plain HTTP: allow it for debug builds only (Android `usesCleartextTraffic`, iOS `NSAllowsLocalNetworking`),
   and ask before changing those files. Flutter's own HTTP client needs neither.
4. Tell the workers in one line: "Saves are held for 8 seconds; the log is <absolute path>."
5. Stop the proxy at the end, and remind the user that this build only works while the proxy runs.

It does not carry WebSockets, so live updates will not work in that build. Do not report that as a bug.
