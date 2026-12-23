# Mode: personas (`/test-personas`)

Question it answers: **do my target customers get what they came for?**

## Ask about the customer (the one thing you always ask)

Follow `references/icp-intake.md`. In short:

1. "Do you have a document about your customers (brief, pitch, personas)? Give me the path or say skip."
2. "Who is your ideal customer, and in which country or market? One line is fine."

If `.persona-testers/icp.md` exists in the project (`/test-init` can save it), show its first lines instead and ask "Still right?"

Read the document and the app (README, store listing, onboarding text, translations) to fill gaps.
If the user says "you decide", infer from the app and say what you assumed.

## Draft the personas

Default **6**: about 4 built from the ideal customer (`kind: "icp"`), 2 from
`references/stress-personas.json` (`kind: "stress"`: largest text, right-to-left, small screen, bad
connection). Fewer if the machine is tight. Use `../persona-tester/references/persona-format.md` for
the fields. Fill `{main_task}` in the stress goals with the app's main task.

- If the app saves anything to a server, make one of the two stress personas `kit` (always goes back). Kit has one
  habit on purpose: a tester with a single habit repeats it on every screen and finds navigation bugs that an
  all-round customer walks past. Keep that goal narrow, do not add other checks to it. Prefer Android for Kit,
  where the connection can be slowed. On iOS tell the user it needs a slow test backend to be reliable.
- Build the customer personas from how people in **that market** actually use apps:
  what they pay for, what they trust, which phones and connections they have, which language.
  Turn each into behaviours the tester can act on (for example "looks for the free option first").
- Everything you inferred about a country or group is an **assumption**. Mark it
  "(assumed)", keep it to behaviour that affects the app, never stereotype or demean,
  and let the user correct it. They know their market better than you do.
- Pick a locale for each persona. It may be one the app does not support; that is a finding.
- Give each persona **different `traits`** (mindset, exploration, habit; see persona-format.md): one
  cautious reader, one impatient skipper, one who wanders into menus, one who leaves and returns. Six
  copies of the same careful tester find the same bugs six times. Do not put traits in the table you
  show: they are craft, not something the user needs to approve.

Show a compact table: name, age and place, how they behave, device, platform, plus the
time estimate. Ask: **"Fix anything that's wrong, or say go."** Take one round of corrections;
more only if they want.

Then offer once to save the confirmed customer profile to `.persona-testers/icp.md` so
next time you only ask "Still right?".

Create the run folder with `personas.json` and one `<id>/persona.json` per persona.

## Report to the user

How many personas finished; the top 3 to 5 issues with who hit each; anything that **only the
edge-case personas** found; the path to `SUMMARY.md`.

Then, in two lines, what the personas said at the end (the "keep it? pay for it?" section of the
summary): for example "3 of 4 would keep it, 1 would pay". Always call it what it is: simulated opinions
that should be checked with real people, never a result. Mention friction notes separately from bugs.
