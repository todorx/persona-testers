#!/usr/bin/env python3
"""Merge the findings of many persona runs into one SUMMARY.md.

    python3 merge_reports.py <run_dir> [--top 5]

<run_dir> holds one folder per persona, each with findings.json (and report.md):

    {"score": 6, "goal_reached": false, "device": "iPhone SE",
     "issues": [{"title": "...", "severity": "major", "screen": "Sign-up", "screens": ["03", "04"]}]}

Optionally <run_dir>/personas.json (a list of persona objects) adds each
persona's kind ("icp" or "stress"), profile and device to the summary.
Writes <run_dir>/SUMMARY.md and prints a short digest. Standard library only.
"""
import argparse
import json
import os
import re
import sys

RANK = {"blocker": 4, "major": 3, "minor": 2, "cosmetic": 1}
ALIASES = {"critical": "blocker", "high": "major", "medium": "minor", "low": "cosmetic", "trivial": "cosmetic"}
STOP = set("a an the is are was were be on in of to and or not no with when for at it its this that as by from "
           "can cannot cant does do doesnt dont app screen user users after before while".split())


def sev(value):
    v = str(value or "").strip().lower()
    v = ALIASES.get(v, v)
    return v if v in RANK else "minor"


def tokens(title):
    return {t for t in re.findall(r"[a-z0-9]+", (title or "").lower()) if t not in STOP and len(t) > 1}


def similar(a, b, same_screen):
    if not a or not b:
        return False
    j = len(a & b) / len(a | b)
    return j >= (0.34 if same_screen else 0.55)


def load_run(run_dir):
    personas_meta = {}
    pj = os.path.join(run_dir, "personas.json")
    if os.path.isfile(pj):
        try:
            data = json.load(open(pj))
            data = data.get("personas", data) if isinstance(data, dict) else data
            personas_meta = {p["id"]: p for p in data if isinstance(p, dict) and "id" in p}
        except Exception:
            pass
    results, incomplete = {}, []
    for name in sorted(os.listdir(run_dir)):
        d = os.path.join(run_dir, name)
        if not os.path.isdir(d):
            continue
        f = os.path.join(d, "findings.json")
        try:
            data = json.load(open(f))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            results[name] = data
        except Exception:
            if os.path.isfile(os.path.join(d, "report.md")) or personas_meta.get(name):
                incomplete.append(name)
    for pid in personas_meta:
        if pid not in results and pid not in incomplete:
            incomplete.append(pid)
    return personas_meta, results, sorted(incomplete)


def group_issues(results, meta):
    groups = []
    flat = []
    for pid, data in results.items():
        for it in data.get("issues") or []:
            if isinstance(it, dict) and it.get("title"):
                flat.append((pid, it))
    flat.sort(key=lambda x: -RANK[sev(x[1].get("severity"))])
    for pid, it in flat:
        toks, screen = tokens(it["title"]), str(it.get("screen") or "").strip().lower()
        home = None
        for g in groups:
            if similar(toks, g["tokens"], bool(screen) and screen == g["screen_key"]):
                home = g
                break
        if home is None:
            home = {"title": it["title"].strip(), "severity": sev(it.get("severity")), "tokens": toks,
                    "screen": it.get("screen") or "", "screen_key": screen, "personas": []}
            groups.append(home)
        if pid not in home["personas"]:
            home["personas"].append(pid)
    for g in groups:
        g["personas"].sort()
        kinds = {(meta.get(p) or {}).get("kind", "icp") for p in g["personas"]}
        g["segment"] = "both" if len(kinds) > 1 else next(iter(kinds))
    groups.sort(key=lambda g: (-RANK[g["severity"]], -len(g["personas"]), g["title"].lower()))
    return groups


def who(g, total):
    n = len(g["personas"])
    if total > 1 and n == total:
        return "everyone (%d)" % n
    return ", ".join(g["personas"])


SEGMENT_LABEL = {"icp": "target customers", "stress": "edge cases only", "both": "both"}


def render(run_dir, meta, results, incomplete, groups):
    total = len(results)
    counts = {k: sum(1 for g in groups if g["severity"] == k) for k in RANK}
    out = ["# Persona test run: %s" % os.path.basename(os.path.abspath(run_dir)), ""]
    out.append("%d persona(s) finished, %d distinct issue(s): %d blocker, %d major, %d minor, %d cosmetic."
               % (total, len(groups), counts["blocker"], counts["major"], counts["minor"], counts["cosmetic"]))
    if incomplete:
        out.append("**%d persona(s) did not finish:** %s" % (len(incomplete), ", ".join(incomplete)))
    out.append("")
    out.append("## Issues, most serious first")
    out.append("")
    if groups:
        out += ["| Severity | Issue | Hit by | Screen | Segment |", "|---|---|---|---|---|"]
        for g in groups:
            out.append("| %s | %s | %s | %s | %s |" % (g["severity"], g["title"].replace("|", "/"), who(g, total),
                                                         (g["screen"] or "").replace("|", "/"), SEGMENT_LABEL[g["segment"]]))
    else:
        out.append("No issues reported.")
    out.append("")
    out.append("## Personas")
    out.append("")
    out += ["| Persona | Kind | Device | Goal reached | Score | Issues | Report |", "|---|---|---|---|---|---|---|"]
    for pid, data in results.items():
        m = meta.get(pid) or {}
        goal = data.get("goal_reached")
        dev = data.get("device") or ""
        if not dev and isinstance(m.get("device"), dict):
            dev = m["device"].get("name", "")
        out.append("| %s | %s | %s | %s | %s | %d | [report](%s/report.md) |" % (
            pid, m.get("kind", "icp"), dev, {True: "yes", False: "no"}.get(goal, "?"),
            data.get("score", "?"), len(data.get("issues") or []), pid))
    out.append("")
    return "\n".join(out)


def digest(groups, results, top):
    lines = []
    for g in groups[:top]:
        lines.append("[%s] %s (%s)" % (g["severity"], g["title"], who(g, len(results))))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args()
    if not os.path.isdir(a.run_dir):
        print("Error: %s is not a folder" % a.run_dir, file=sys.stderr)
        sys.exit(1)
    meta, results, incomplete = load_run(a.run_dir)
    groups = group_issues(results, meta)
    path = os.path.join(a.run_dir, "SUMMARY.md")
    open(path, "w").write(render(a.run_dir, meta, results, incomplete, groups))
    print("wrote %s" % path)
    print("%d persona(s), %d distinct issue(s)%s" % (len(results), len(groups),
                                                     (", %d did not finish" % len(incomplete)) if incomplete else ""))
    for line in digest(groups, results, a.top):
        print("  " + line)


if __name__ == "__main__":
    main()
