# Mode: init (`/test-init`)

The one-time setup of a project. It runs when the user types `/test-init`, and **automatically before any
other mode** when `init_project.py status` says the project is not set up (SKILL.md, step 0). Then the mode
the user asked for carries on with their original arguments.

Question it answers: **does the tool know this app and this machine well enough to start?**

It takes about a minute and asks at most three short things. Never explain RAM, adb, AXe or simulators
unless something is missing.

Say one line first: "Setting up persona-testers for this project (one time)."

If the project is already set up (a direct `/test-init`), show the first lines of `.persona-testers/app.md`
and ask once: "Already set up. Re-read the project and refresh it?" On no, stop. On yes, do steps 2 to 4 and
keep what the user wrote in `icp.md`.

## 1. This computer

```bash
python3 "<skill dir>/scripts/preflight.py"
```

Tell the user in one or two lines what can run: which platforms (iOS needs `xcrun` and AXe; Android needs
`adb`, the emulator and one AVD), how many phones at a time, and how many simulators and emulators exist.

- `tools.axe` empty with an iOS app: ask before `brew install cameroncooke/axe/axe` (small, needed to tap and
  type). Never install anything unasked. If they decline, iOS is skipped until it is installed.
- `tools.adb` or `tools.emulator` empty, or no AVD: say Android is skipped, and what would fix it.
- No simulators or emulators at all: say so. **Never create one, or download a system image, without asking.**
- All slots 0 is not a setup failure. Say what is using the memory and that a run will wait for it.

## 2. This app

```bash
python3 "<skill dir>/scripts/init_project.py" detect
```

It reports the project type, name, version, bundle id, application id, platforms, languages, build commands
and which builds already exist (with their dates). Read the project's README, CLAUDE.md and store listing
for what the files cannot say:

- what the app is and who uses it (the app's users, not its developers),
- the language of the app and whether it can be switched,
- whether there is an account, a sign-in, a paywall or a purchase (testers **never complete** a payment unless the user
  confirms the build uses test payments, see `mode-devices.md`; note any test-mode setup you can see: a StoreKit
  configuration file, Stripe test keys, a license-tester note),
- any link scheme or web link the app opens (for the deep-link check),
- what needs the network and what a simulator cannot do (microphone, camera, push),
- the main screens.

Fields `detect` left empty are unknown: say "I could not find X" instead of inventing it. Compare the dates of
the existing builds with `last_commit` and say which look old.

Show the key facts in five lines (name, platforms and ids, language, account or payment) and ask:
**"Fix anything that's wrong, or say ok."** Take one round of corrections.

Then write `.persona-testers/app.md` in this shape (keep it under about 60 lines, plain words):

```markdown
# App facts for persona-testers

Facts read from this repo. The `persona-fleet` skill trusts this file instead of rediscovering the project.
Correct it if it is wrong.

- **App:** <name and one line on what it is and who uses it>, <type>, version <version>.
- **Platforms:** <ios and/or android>
- **iOS bundle id:** `<id>`
- **Android application id:** `<id>`
- **Language of the app:** <language, and whether it can be switched>
- **Account / payment:** <none | sign-in optional | required>; <what is sold, and "never complete a purchase">; <test payments set up: yes (what) | no | unknown>
- **Links the app opens:** <url schemes and web links, or none found>
- **Network:** <what works offline, what needs the network>

## Main screens

<the tabs and the main screens, in two or three lines>

## Build for the simulator or emulator

<the project's own build commands in a code block, and where the builds land>

## Not in this file on purpose

The ideal customer. See `.persona-testers/icp.md`.
```

## 3. Keep the results out of git

```bash
python3 "<skill dir>/scripts/init_project.py" gitignore
```

It adds `persona-results/` once (screenshots can contain private data), and only in a git project.

## 4. The ideal customer (optional)

Ask once: **"Who is your ideal customer, and in which country or market? One line, or say skip."**

- A line: save it as `.persona-testers/icp.md`, in the user's own words (a few lines at most). Do not draft
  personas now.
- "skip": do not save anything. `/test-personas` asks the first time it runs.
- Only `/test-personas` uses it. `/test-devices` and `/test-feature` never ask about customers, so when init
  runs before one of those, skip this step entirely.

## 5. Finish

Say what was written (`.persona-testers/app.md`, the `.gitignore` line, `icp.md` if saved) so the user can
commit it, never commit it yourself. Then:

- Run on its own (`/test-init`): "Ready. Try `/test-personas`, `/test-devices` or `/test-feature`."
- Run before another command: say "Setup done." and go straight on with that command.
