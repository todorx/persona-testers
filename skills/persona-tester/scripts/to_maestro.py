#!/usr/bin/env python3
"""Turn what a tester did into a Maestro flow, so a bug becomes a test that replays without AI.

    to_maestro.py <tester_dir> [--to-screen NN] [--expect "text"] [--out flow.yaml] [--app-id ID]
    to_maestro.py <tester_dir> --issues

<tester_dir> is a tester's output folder (it holds trace.jsonl, written by device.py while the
tester worked, and findings.json). The first form writes one flow: every action up to the screen
where the problem showed (--to-screen), plus an assertion for what *should* be visible (--expect).
The second form writes flows/full-path.yaml plus one flow per defect in findings.json, stopping at
the first screenshot cited by that issue. Run the result with `maestro test <file>`.

Standard library only.
"""
import argparse
import json
import os
import re
import sys


def die(msg):
    print("Error: " + msg, file=sys.stderr)
    sys.exit(1)


def q(text):
    """A YAML single-quoted string."""
    return "'" + str(text).replace("'", "''") + "'"


def regex_literal(text):
    """Maestro matches tapOn text as a regular expression: escape what has a special meaning."""
    return re.sub(r"([\\.^$*+?()\[\]{}|])", r"\\\1", text)


def slug(text, limit=40):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:limit].strip("-") or "issue"


def load_trace(tester_dir):
    path = os.path.join(tester_dir, "trace.jsonl")
    if not os.path.isfile(path):
        die("no trace.jsonl in %s (the tester must start with `device.py setup --persona <file in this folder>`)" % tester_dir)
    steps = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    steps.append(json.loads(line))
                except ValueError:
                    continue
    if not steps:
        die("trace.jsonl in %s is empty" % tester_dir)
    return steps


def screen_no(value):
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


DIRECTION = {"down": "UP", "up": "DOWN", "left": "LEFT", "right": "RIGHT"}   # a scroll is the opposite swipe
KEYS = {"enter": "enter", "backspace": "backspace", "home": "home"}   # names as in the Maestro docs


def convert(step):
    """One trace record -> the lines of one Maestro command."""
    a = step.get("action")
    if a == "launch":
        return ["- launchApp:", "    clearState: true"] if step.get("fresh") else ["- launchApp"]
    if a == "interrupt":
        return ["# MANUAL: device.py interrupt <platform> <id> %s" % q(step["event"])]
    if a == "tap":
        label = step.get("label") or ""
        long = bool(step.get("long"))
        if label and not label.startswith("("):
            return ["- %s: %s" % ("longPressOn" if long else "tapOn", q(regex_literal(label)))]
        if step.get("at"):
            return ["- %s:" % ("longPressOn" if long else "tapOn"), "    point: %s" % q(step["at"])]
        return ["# tap with no label or position: skipped"]
    if a == "type":
        return ["- inputText: %s" % q(step.get("text", ""))]
    if a == "open-url":
        return ["- openLink: %s" % q(step.get("url", ""))]
    if a == "kill":
        return ["- stopApp"]
    if a == "scroll":
        d = step.get("direction")
        return ["- scroll"] if d == "down" else ["- swipe:", "    direction: %s" % DIRECTION.get(d, "UP")]
    if a == "swipe" and step.get("from") and step.get("to"):
        return ["- swipe:", "    start: %s" % q(step["from"]), "    end: %s" % q(step["to"])]
    if a == "key":
        name = step.get("name")
        if name == "back":
            if step.get("platform") == "ios":   # the simulator's back gesture is an edge swipe
                return ["- swipe:", "    start: '1%,50%'", "    end: '70%,50%'"]
            return ["- back"]
        return ["- pressKey: %s" % KEYS.get(name, "enter")]
    return ["# %s: not supported, skipped" % a]


def build_flow(steps, app_id=None, to_screen=None, expect=None, notes=()):
    """Maestro YAML for the steps taken on screens before `to_screen` (all steps if None)."""
    chosen = [s for s in steps if to_screen is None or screen_no(s.get("screen")) < to_screen]
    if not app_id:
        app_id = next((s.get("app") for s in steps if s.get("action") == "launch" and s.get("app")), None)
    if not app_id:
        die("the trace has no launch step: pass --app-id")
    out = ["# Made by persona-testers from a tester's trace. Check it, then: maestro test <this file>"]
    out += ["# " + n for n in notes]
    out += ["appId: %s" % q(app_id), "---"]
    if not any(s.get("action") == "launch" for s in chosen):
        out.append("- launchApp")
    for s in chosen:
        if "after_ms" in s:
            out.append("# TIMING: the tester left %s ms after the tap above. Maestro may wait longer: slow the backend down."
                       % s["after_ms"])
        out += convert(s)
    if expect:
        out.append("- assertVisible: %s" % q(regex_literal(expect)))
    elif to_screen is not None:
        out.append("# TODO: assert what should be visible here (the problem was seen on screen %02d)" % to_screen)
    return "\n".join(out) + "\n"


def write(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    print("wrote %s" % path)


def issue_flows(tester_dir, steps, app_id):
    """One flow per defect that cites at least one screenshot, plus the whole path."""
    written = [os.path.join(tester_dir, "flows", "full-path.yaml")]
    write(written[0], build_flow(steps, app_id, notes=["Everything the tester did, in order."]))
    try:
        with open(os.path.join(tester_dir, "findings.json")) as f:
            issues = (json.load(f).get("issues") or [])
    except (OSError, ValueError):
        return written
    for i, it in enumerate(issues, 1):
        if not isinstance(it, dict) or not it.get("title"):
            continue
        if (it.get("cause") or "defect") not in ("defect", "unclear"):
            continue   # friction is a question for real users; test-setup problems are not the app's
        shots = sorted(n for n in (screen_no(x) for x in it.get("screens") or []) if n)
        if not shots:
            continue
        notes = ["Issue: %s (%s)" % (it["title"], it.get("severity", "?")),
                 "Seen on screen(s): %s" % ", ".join("%02d" % n for n in shots)]
        path = os.path.join(tester_dir, "flows", "issue-%d-%s.yaml" % (i, slug(it["title"])))
        write(path, build_flow(steps, app_id, to_screen=shots[0], notes=notes))
        written.append(path)
    return written


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tester_dir")
    ap.add_argument("--issues", action="store_true", help="one flow per defect in findings.json, plus the full path")
    ap.add_argument("--to-screen", type=int, help="stop before this screenshot number (where the problem was seen)")
    ap.add_argument("--expect", help="text that should be visible at the end")
    ap.add_argument("--out")
    ap.add_argument("--app-id")
    a = ap.parse_args()
    if not os.path.isdir(a.tester_dir):
        die("%s is not a folder" % a.tester_dir)
    steps = load_trace(a.tester_dir)
    if a.issues:
        issue_flows(a.tester_dir, steps, a.app_id)
        return
    out = a.out or os.path.join(a.tester_dir, "flows", "flow.yaml")
    write(out, build_flow(steps, a.app_id, a.to_screen, a.expect))


if __name__ == "__main__":
    main()
