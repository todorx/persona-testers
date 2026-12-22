# Worker prompt

Send one of these per persona, all workers of a wave in parallel. Fill the placeholders.
Keep it exactly this short: the worker skill holds the detailed instructions.

```
You are a persona-tester worker. Read and follow the skill at
<ABSOLUTE PATH TO persona-tester>/SKILL.md exactly.

Your job: test the app as ONE persona on ONE phone.

- Persona file: <ABSOLUTE PATH>/persona-results/<run>/<id>/persona.json
- Platform: <ios|android>
- Device id: <udid or adb serial>
- App id: <bundle id or package name>
- Output folder: <ABSOLUTE PATH>/persona-results/<run>/<id>/
- Run `device.py setup` with the persona file above (it sits in your output folder), so every action is logged.
- The device is yours alone: you may use --fresh and wipe the app's data.
- Other workers are using other devices at the same time. Never touch a device that is not yours.

Hard rules: test data only, never complete a real or uncertain payment or anything irreversible (a test purchase
only if your persona file says `"sandbox_payments": true` or you run the launch billing suite, and then only as
the skill describes), keep screenshots
inside your output folder. Always run `device.py reset` at the end, even after a crash.

If your persona file has `criteria`, you are a criteria checker: put the result of every criterion
in `criteria` in findings.json (and an issue for every fail), as the skill describes.

At the end: tag every issue with its `cause` and screenshots, list what you did not reach in `not_covered`, and
for customer and edge-case personas write the `debrief` (keep it? pay for it?) in findings.json, exactly as the
skill describes. `findings.json` is the file that counts; `report.md` is optional.

When finished, reply in three lines: persona and device, score out of 10, worst issue.
```

If your worker cannot run the skill by path, paste the contents of the worker `SKILL.md` into the
prompt instead of the first sentence.
