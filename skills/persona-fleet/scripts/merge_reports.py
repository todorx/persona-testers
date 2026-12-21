#!/usr/bin/env python3
"""Merge the findings of many persona runs into one SUMMARY.md.

    python3 merge_reports.py <run_dir> [--top 5]

<run_dir> holds one folder per persona, each with findings.json (and report.md):

    {"score": 6, "goal_reached": false, "device": "iPhone SE",
     "issues": [{"title": "...", "severity": "major", "cause": "defect", "screen": "Sign-up", "screens": ["03", "04"]}],
     "debrief": {"keep": "maybe", "pay": "no", "keep_why": "...", "pay_why": "...", "most_confusing": "..."},
     "steps": [{"n": 1, "result": "ok"}]}

Each issue's `cause` is defect (the app is wrong), friction (it works, but this persona struggled: check
with real users), environment (a problem with the test setup, not the app) or unclear.
A tester folder may also hold coverage.json (written by device.py): screens seen and repeat views.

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


CAUSES = ("defect", "friction", "unclear", "environment")   # when members of a group disagree, the first wins
CAUSE_ALIASES = {"app": "defect", "bug": "defect", "ux": "friction", "persona": "friction",
                 "setup": "environment", "test-setup": "environment", "test_setup": "environment", "tooling": "environment"}


def cause_of(value):
    v = str(value or "").strip().lower()
    v = CAUSE_ALIASES.get(v, v)
    return v if v in CAUSES else "unclear"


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
            with open(pj) as pf:
                data = json.load(pf)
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
            with open(f) as ff:
                data = json.load(ff)
            if not isinstance(data, dict):
                raise ValueError("not an object")
            if not isinstance(data.get("coverage"), dict):
                try:
                    with open(os.path.join(d, "coverage.json")) as cf:
                        data["coverage"] = json.load(cf)
                except (OSError, ValueError):
                    pass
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
                    "screen": it.get("screen") or "", "screen_key": screen, "personas": [], "causes": set(),
                    "evidence": {}}
            groups.append(home)
        if pid not in home["personas"]:
            home["personas"].append(pid)
        home["causes"].add(cause_of(it.get("cause")))
        shots = [str(x) for x in (it.get("screens") or [])]
        home["evidence"].setdefault(pid, [])
        home["evidence"][pid] += [x for x in shots if x not in home["evidence"][pid]]
    for g in groups:
        g["personas"].sort()
        kinds = {(meta.get(p) or {}).get("kind", "icp") for p in g["personas"]}
        g["segment"] = "both" if len(kinds) > 1 else next(iter(kinds))
        g["cause"] = next(c for c in CAUSES if c in g["causes"])
    groups.sort(key=lambda g: (-RANK[g["severity"]], -len(g["personas"]), g["title"].lower()))
    return groups


def evidence(g):
    """Which screenshots prove it: 'ana 03,04; big 05'. 'none' when nobody cited one."""
    parts = ["%s %s" % (p, ",".join(shots)) for p, shots in sorted(g["evidence"].items()) if shots]
    if not parts:
        return "none cited"
    return "; ".join(parts[:3]) + (" ..." if len(parts) > 3 else "")


def who(g, total):
    n = len(g["personas"])
    if total > 1 and n == total:
        return "everyone (%d)" % n
    return ", ".join(g["personas"])


SEGMENT_LABEL = {"icp": "target customers", "stress": "edge cases only", "device": "phone settings",
                 "feature": "feature check", "both": "mixed"}
VERDICT_LABEL = {"reproduced": "REPRODUCED", "not_reproduced": "not reproduced", "unclear": "unclear"}


def issues_of(data):
    return [i for i in (data.get("issues") or []) if isinstance(i, dict) and i.get("title")]


def worst_issue(data):
    issues = issues_of(data)
    return max(issues, key=lambda i: RANK[sev(i.get("severity"))]) if issues else None


def matrix_section(meta, results):
    """Pass or fail per phone setting (devices mode)."""
    out = ["## Device matrix", "",
           "| Setting | Platform | Device | Task done | Issues | Worst issue |", "|---|---|---|---|---|---|"]
    rows = sorted(results.items(), key=lambda kv: ((meta.get(kv[0]) or {}).get("setting", kv[0]), kv[0]))
    for pid, data in rows:
        m = meta.get(pid) or {}
        w = worst_issue(data)
        out.append("| %s | %s | %s | %s | %d | %s |" % (
            m.get("setting", pid), m.get("platform", ""), data.get("device", ""),
            {True: "pass", False: "FAIL"}.get(data.get("goal_reached"), "?"), len(issues_of(data)),
            (w["title"] if w else "").replace("|", "/")))
    out.append("")
    return out


def steps_text(data):
    """'5 of 6 steps done; first problem: step 4 (missing)' for a bug replay."""
    steps = [x for x in (data.get("steps") or []) if isinstance(x, dict)]
    if not steps:
        return ""
    ok = sum(1 for x in steps if str(x.get("result", "")).lower() == "ok")
    text = "%d of %d steps done" % (ok, len(steps))
    bad = next((x for x in steps if str(x.get("result", "")).lower() != "ok"), None)
    if bad:
        text += "; first problem: step %s (%s)" % (bad.get("n", "?"), bad.get("result", "?"))
    return text


def verdict_section(meta, results):
    """Reproduced / not reproduced per platform (bug reproduction)."""
    with_steps = any(steps_text(d) for d in results.values() if d.get("verdict"))
    head = ["Tester", "Platform", "Verdict"] + (["Steps"] if with_steps else []) + ["Evidence"]
    out = ["## Bug reproduction", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for pid, data in results.items():
        v = data.get("verdict")
        if not v:
            continue
        w = worst_issue(data)
        evidence_text = ""
        if w:
            screens = ", ".join(str(x) for x in (w.get("screens") or []))
            evidence_text = "%s%s" % (w["title"].replace("|", "/"), (" (screens %s)" % screens) if screens else "")
        row = [pid, (meta.get(pid) or {}).get("platform", ""), VERDICT_LABEL.get(v, v)]
        if with_steps:
            row.append(steps_text(data))
        row.append(evidence_text)
        out.append("| " + " | ".join(row) + " |")
    out.append("")
    return out


PAY_LABEL = {"yes": "yes", "maybe": "maybe", "no": "no", "never_seen_a_price": "no price seen"}


def clip(text, n=160):
    text = " ".join(str(text or "").split()).replace("|", "/")
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def debrief_section(meta, results):
    """What each simulated person said at the end (customer and edge-case personas only)."""
    rows = []
    for pid, data in results.items():
        d = data.get("debrief")
        if isinstance(d, dict) and (meta.get(pid) or {}).get("kind", "icp") in ("icp", "stress"):
            rows.append((pid, d))
    if not rows:
        return []
    keep = {}
    pay = {}
    for _, d in rows:
        k = str(d.get("keep", "?")).lower()
        keep[k] = keep.get(k, 0) + 1
        pv = str(d.get("pay", "?")).lower()
        pay[pv] = pay.get(pv, 0) + 1
    order = ["yes", "maybe", "no", "never_seen_a_price"]

    def tally(c, label):
        keys = sorted(c, key=lambda k: (order.index(k) if k in order else len(order), k))
        return ", ".join("%d %s" % (c[k], label.get(k, k)) for k in keys)

    out = ["## Would they keep it? Would they pay?", "",
           "Keep the app: %s. Pay: %s." % (tally(keep, {}), tally(pay, PAY_LABEL)),
           "_These are simulated opinions grounded in what happened on screen. Treat them as hypotheses to check "
           "with real people, not as findings._", "",
           "| Persona | Keep | Pay | In their words |", "|---|---|---|---|"]
    for pid, d in rows:
        words = " ".join(x for x in (str(d.get("keep_why") or ""), str(d.get("pay_why") or ""),
                                     ("Most confusing: %s" % d["most_confusing"]) if d.get("most_confusing") else "") if x)
        out.append("| %s | %s | %s | %s |" % (pid, d.get("keep", "?"), PAY_LABEL.get(str(d.get("pay", "?")).lower(), d.get("pay", "?")),
                                              clip(words, 260)))
    out.append("")
    return out


TYPE_LABEL = {"defect": "bug", "unclear": "unclear"}


def split_groups(groups):
    """(bugs and unclear ones, friction, test-setup problems)."""
    main = [g for g in groups if g["cause"] in ("defect", "unclear")]
    return main, [g for g in groups if g["cause"] == "friction"], [g for g in groups if g["cause"] == "environment"]


def coverage_text(data):
    c = data.get("coverage")
    if not isinstance(c, dict) or "screens" not in c:
        return ""
    text = "%s screens" % c["screens"]
    if c.get("actions") is not None:
        text += " / %s actions" % c["actions"]
    if c.get("repeat_views"):
        text += " (%s repeat views)" % c["repeat_views"]
    return text


def launch_section(meta, results):
    rows = []
    failed = False
    gap = False
    for pid, plan in meta.items():
        if plan.get("mode") != "launch":
            continue
        data = results.get(pid, {})
        checks = data.get("checks")
        if not isinstance(checks, dict):
            checks = {}
        passed = False
        for name in plan["checks"]:
            item = checks.get(name)
            item = item if isinstance(item, dict) else {}
            status = item.get("result")
            evidence = item.get("evidence")
            if not isinstance(evidence, str) or not evidence.strip():
                evidence = "Missing evidence"
                if status != "fail":
                    status = "untested"
            if status not in ("pass", "fail", "blocked", "unsupported", "n/a"):
                status = "untested"
            failed |= status == "fail"
            passed |= status == "pass"
            gap |= status in ("blocked", "unsupported", "untested")
            rows.append("- %s / %s — **%s** — %s" % (pid, name, status, evidence))
        if not passed and plan["suite"] != "billing":
            gap = True
    if not rows:
        return []
    serious = [i for data in results.values() for i in issues_of(data)
               if sev(i.get("severity")) in ("major", "blocker")]
    failed |= any(i.get("cause") == "defect" for i in serious)
    gap |= bool(serious)
    verdict = "HOLD" if failed else "INCOMPLETE" if gap else "PLANNED CHECKS PASSED"
    return ["## Pre-launch review — " + verdict, ""] + rows + [""]


def render(run_dir, meta, results, incomplete, groups):
    total = len(results)
    main, friction, environment = split_groups(groups)
    counts = {k: sum(1 for g in main if g["severity"] == k) for k in RANK}
    out = ["# Persona test run: %s" % os.path.basename(os.path.abspath(run_dir)), ""]
    line = ("%d persona(s) finished, %d distinct issue(s): %d blocker, %d major, %d minor, %d cosmetic."
            % (total, len(main), counts["blocker"], counts["major"], counts["minor"], counts["cosmetic"]))
    extra = []
    if friction:
        extra.append("%d friction note(s)" % len(friction))
    if environment:
        extra.append("%d test-setup problem(s)" % len(environment))
    if extra:
        line += " Also %s, listed separately and not counted." % " and ".join(extra)
    out.append(line)
    if incomplete:
        out.append("**%d persona(s) did not finish:** %s" % (len(incomplete), ", ".join(incomplete)))
    out.append("")
    out += launch_section(meta, results)
    kinds = {(meta.get(p) or {}).get("kind", "icp") for p in results}
    if results and kinds == {"device"}:
        out += matrix_section(meta, results)
    if any(d.get("verdict") for d in results.values()):
        out += verdict_section(meta, results)
    checks = []
    for pid, data in results.items():
        rows = data.get("interruptions") or []
        if not rows and (meta.get(pid) or {}).get("deep"):
            checks.append("- %s — coverage missing" % pid)
        for row in rows:
            if isinstance(row, dict):
                checks.append("- %s — %s during %s — **%s** — %s" %
                              (pid, row.get("event", "?"), row.get("checkpoint", "?"),
                               row.get("result", "untested"), row.get("evidence", "")))
    if checks:
        out += ["## Interruptions and recovery", ""] + checks + [""]
    out.append("## Issues, most serious first")
    out.append("")
    if main:
        out += ["| Severity | Issue | Type | Hit by | Evidence (screenshots) | Segment |", "|---|---|---|---|---|---|"]
        for g in main:
            out.append("| %s | %s | %s | %s | %s | %s |" % (g["severity"], g["title"].replace("|", "/"), TYPE_LABEL[g["cause"]],
                                                           who(g, total), evidence(g), SEGMENT_LABEL.get(g["segment"], g["segment"])))
    else:
        out.append("No issues reported.")
    out.append("")
    if friction:
        out += ["## Friction for these personas (check with real people)", "",
                "The app works as built, but a simulated person struggled. These are questions about the design, not bugs.", "",
                "| Issue | Hit by | Evidence (screenshots) |", "|---|---|---|"]
        for g in friction:
            out.append("| %s | %s | %s |" % (g["title"].replace("|", "/"), who(g, total), evidence(g)))
        out.append("")
    if environment:
        out += ["## Probably the test setup, not the app", ""]
        for g in environment:
            out.append("- %s (%s)" % (g["title"], who(g, total)))
        out.append("")
    out += debrief_section(meta, results)
    out.append("## Personas")
    out.append("")
    show_cov = any(coverage_text(d) for d in results.values())
    head = ["Persona", "Kind", "Device", "Goal reached", "Score", "Issues"] + (["Covered"] if show_cov else []) + ["Report"]
    out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for pid, data in results.items():
        m = meta.get(pid) or {}
        goal = data.get("goal_reached")
        dev = data.get("device") or ""
        if not dev and isinstance(m.get("device"), dict):
            dev = m["device"].get("name", "")
        row = [pid, m.get("kind", "icp"), dev, {True: "yes", False: "no"}.get(goal, "?"), str(data.get("score", "?")),
               str(len(data.get("issues") or []))]
        if show_cov:
            row.append(coverage_text(data))
        row.append("[report](%s/report.md)" % pid)
        out.append("| " + " | ".join(row) + " |")
    out.append("")
    return "\n".join(out)


def digest(groups, results, top):
    lines = []
    for g in split_groups(groups)[0][:top]:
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
    with open(path, "w") as f:
        f.write(render(a.run_dir, meta, results, incomplete, groups))
    main_groups, friction, environment = split_groups(groups)
    print("wrote %s" % path)
    print("%d persona(s), %d distinct issue(s)%s" % (len(results), len(main_groups),
                                                     (", %d did not finish" % len(incomplete)) if incomplete else ""))
    if friction or environment:
        print("  also: %d friction note(s), %d test-setup problem(s)" % (len(friction), len(environment)))
    for pid, data in results.items():
        if data.get("verdict"):
            print("  verdict %s: %s" % (pid, VERDICT_LABEL.get(data["verdict"], data["verdict"])))
    for line in digest(groups, results, a.top):
        print("  " + line)


if __name__ == "__main__":
    main()
