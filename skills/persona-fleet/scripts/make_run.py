#!/usr/bin/env python3
"""Build a run folder for the devices, feature and launch modes of persona-fleet.

    make_run.py devices <run_dir> --task "..." [--platforms ios,android] [--quick | --full]
    make_run.py feature <run_dir> --brief "..." [--bug] [--step "..." ...] [--expected "..."] [--actual "..."]
                        [--platforms ios,android]

Writes <run_dir>/personas.json and <run_dir>/<id>/persona.json for every tester,
and prints a JSON summary (testers, skipped settings) for the fleet to read.
The `personas` mode needs no helper: personas are written by the agent.
Standard library only.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MATRIX = os.path.join(HERE, "..", "references", "device-matrix.json")
PLATFORMS = ("ios", "android")


def die(msg):
    print("Error: " + msg, file=sys.stderr)
    sys.exit(1)


def parse_platforms(text):
    plats = [p.strip().lower() for p in text.split(",") if p.strip()]
    if not plats or any(p not in PLATFORMS for p in plats):
        die("--platforms must be ios, android or ios,android")
    return list(dict.fromkeys(plats))


def write_run(run_dir, personas):
    marker = os.path.join(run_dir, "personas.json")
    if os.path.exists(marker):
        die("%s already has a run in it; use a new run folder" % run_dir)
    os.makedirs(run_dir, exist_ok=True)
    with open(marker, "w") as f:
        json.dump(personas, f, indent=2, ensure_ascii=False)
    for p in personas:
        folder = os.path.join(run_dir, p["id"])
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "persona.json"), "w") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)


def summary(run_dir, personas, skipped):
    return {
        "run_dir": run_dir,
        "count": len(personas),
        "testers": [{"id": p["id"], "platform": p["platform"], "form": p["device"]["form"],
                     "setting": p.get("setting", "")} for p in personas],
        "skipped": skipped,
    }


def cmd_devices(a):
    if not a.task.strip():
        die("--task is required: what should every phone do?")
    plats = parse_platforms(a.platforms)
    which = "quick" if a.quick else "full" if a.full else "standard"
    with open(a.matrix or MATRIX) as f:
        matrix = json.load(f)
    personas, skipped = [], []
    for cfg in matrix:
        if which not in cfg.get("sets", []):
            continue
        allowed = cfg.get("platforms", list(PLATFORMS))
        for plat in plats:
            if plat not in allowed:
                skipped.append("%s on %s (only possible on %s)" % (cfg["id"], plat, "/".join(allowed)))
                continue
            persona = {
                "id": cfg["id"] if len(plats) == 1 else "%s-%s" % (cfg["id"], plat),
                "kind": "device",
                "setting": cfg["id"],
                "profile": "Neutral device checker. Setting: %s." % cfg["label"],
                "goal": a.task.strip(),
                "behaviors": ["Do exactly the task, with the same steps on every device",
                              "Report anything the device settings break or hide"],
                "platform": plat,
                "device": dict(cfg["device"]),
            }
            if cfg.get("locale"):
                persona["locale"] = cfg["locale"]
            personas.append(persona)
    if not personas:
        die("no settings selected")
    write_run(a.run_dir, personas)
    print(json.dumps(summary(a.run_dir, personas, skipped), indent=2))


def numbered(steps):
    return " ".join("%d) %s." % (i, s.rstrip(".")) for i, s in enumerate(steps, 1))


def cmd_feature(a):
    brief = a.brief.strip()
    if not brief:
        die("--brief is required: what should be checked?")
    plats = parse_platforms(a.platforms)
    steps = [s.strip() for s in (a.step or []) if s.strip()]
    expected, actual = (a.expected or "").strip(), (a.actual or "").strip()
    detail = ""
    if steps:
        detail += " Steps, in order: %s" % numbered(steps)
    if expected:
        detail += " Expected: %s." % expected.rstrip(".")
    if actual:
        detail += " Reported instead: %s." % actual.rstrip(".")
    if a.bug:
        goal = ("Reproduce this bug report, then decide: reproduced, not_reproduced or unclear. Report: " + brief + detail)
        behaviors = ["Follow the steps exactly, with no shortcuts",
                     "Do not work around or fix the bug: decide whether it happens"]
        if steps:
            behaviors = ["Replay the steps one at a time and note each step's result (ok, differs, missing or failed)",
                         "If a step cannot be done as written, mark it missing, look around for at most 8 actions "
                         "to find the intended path, then carry on",
                         "Do not work around or fix the bug: decide whether it happens"]
    else:
        goal = "Check this feature end to end: " + brief + detail
        behaviors = ["Follow the brief exactly first",
                     "Then try a few variations: wrong input, going back, leaving and returning"]
    personas = []
    for plat in plats:
        persona = {
            "id": "check-%s" % plat,
            "kind": "feature",
            "mode": "bug" if a.bug else "feature",
            "profile": "Neutral QA tester checking one %s." % ("bug report" if a.bug else "feature"),
            "goal": goal,
            "brief": brief,
            "behaviors": behaviors,
            "platform": plat,
            "device": {"form": "phone", "font_scale": 1.0, "theme": "light", "network": "normal",
                       "increase_contrast": False},
        }
        if a.deep and not a.bug:
            persona["deep"] = True
        if steps:
            persona["steps"] = [{"n": i, "do": s} for i, s in enumerate(steps, 1)]
        if expected:
            persona["expected"] = expected
        if actual:
            persona["actual"] = actual
        personas.append(persona)
    write_run(a.run_dir, personas)
    print(json.dumps(summary(a.run_dir, personas, []), indent=2))


LAUNCH = {
    "account": ["first launch and onboarding", "sign-up and login", "invalid credentials and recovery",
                "session persistence and logout", "account switching and private data isolation"],
    "journeys": ["primary journey", "all navigation and secondary actions", "empty and invalid input",
                 "save, edit and reload", "settings, help and legal links"],
    "billing": ["all paywall entry points and dismissal", "plan, trial, currency and renewal terms",
                "purchase and subscribe buttons", "cancel checkout", "decline and retry",
                "pending payment and duplicate prevention", "successful purchase and entitlement",
                "restore purchases and relaunch", "manage plan, cancellation and expiry"],
    "recovery": ["draft background and return", "interrupted request and reconnection",
                 "incoming call during work", "restart and persisted data", "slow response and retry"],
    "device": ["large text and keyboard", "dark theme contrast", "accessible controls and focus",
               "permission denial and recovery", "deep links and notification routing"],
}


def cmd_launch(a):
    personas = []
    for platform in parse_platforms(a.platforms):
        for suite, checks in LAUNCH.items():
            device = {"form": "phone", "font_scale": 1.0, "theme": "light", "network": "normal"}
            if suite == "device":
                device.update(font_scale=1.6, theme="dark")
            personas.append({
                "id": "%s-%s" % (suite, platform), "platform": platform, "device": device,
                "kind": "feature", "mode": "launch", "suite": suite, "deep": True,
                "goal": "Pre-launch %s checks. %s" % (suite, a.brief),
                "checks": checks + (a.journey if suite == "journeys" else []),
                "behaviors": ["Verify each assigned check and record evidence or a gap."],
            })
    write_run(a.run_dir, personas)
    print(json.dumps(summary(a.run_dir, personas, []), indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    launch = sub.add_parser("launch")
    launch.add_argument("run_dir")
    launch.add_argument("--platforms", default="ios,android")
    launch.add_argument("--brief", default="")
    launch.add_argument("--journey", action="append", default=[])
    launch.set_defaults(fn=cmd_launch)

    d = sub.add_parser("devices")
    d.add_argument("run_dir")
    d.add_argument("--task", required=True)
    d.add_argument("--platforms", default="ios,android")
    d.add_argument("--matrix", help="alternative device-matrix.json")
    g = d.add_mutually_exclusive_group()
    g.add_argument("--quick", action="store_true", help="4 settings")
    g.add_argument("--full", action="store_true", help="all settings, including network (Android)")
    d.set_defaults(fn=cmd_devices)

    f = sub.add_parser("feature")
    f.add_argument("run_dir")
    f.add_argument("--brief", required=True)
    f.add_argument("--deep", action="store_true", help="exercise interruptions and recovery")
    f.add_argument("--bug", action="store_true", help="treat the brief as a bug report to reproduce")
    f.add_argument("--step", action="append", help="one step to reproduce (repeat for each step, in order)")
    f.add_argument("--expected", help="what should happen")
    f.add_argument("--actual", help="what the report says happens instead")
    f.add_argument("--platforms", default="ios,android")
    f.set_defaults(fn=cmd_feature)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
