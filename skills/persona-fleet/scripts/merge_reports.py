#!/usr/bin/env python3
"""Merge the findings of many persona runs into one SUMMARY.md.

    python3 merge_reports.py <run_dir> [--top 5]

<run_dir> holds one folder per persona, each with findings.json (report.md is optional):

    {"score": 6, "goal_reached": false, "device": "iPhone SE",
     "issues": [{"title": "...", "severity": "major", "cause": "defect", "screen": "Sign-up", "screens": ["03", "04"]}],
     "debrief": {"keep": "maybe", "pay": "no", "keep_why": "...", "pay_why": "...", "most_confusing": "..."},
     "steps": [{"n": 1, "result": "ok"}],
     "not_covered": ["Settings tab", "Offline mode"]}

An issue may also carry `detail` (what happened and what was expected) and `repro` (how to get there).

Each issue's `cause` is defect (the app is wrong), friction (it works, but this persona struggled: check
with real users), environment (a problem with the test setup, not the app) or unclear.
A tester folder may also hold coverage.json (written by device.py): screens seen and repeat views.

Optionally <run_dir>/personas.json (a list of persona objects) adds each
persona's kind ("icp" or "stress"), profile and device to the summary.
Writes <run_dir>/SUMMARY.md and prints a short digest. A tester whose report.md is missing (some agents
may not write one) gets a report.md made from its findings.json, so the links in the summary work. A
report.md that a tester wrote is never touched. Standard library only.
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


# Words that mean the same thing in a bug title, so "cut off" and "clipped" count as one word.
SYNONYMS = {}
for _canon, _words in (
        ("clip", "clipped cut cutoff truncated cropped ellipsis"),
        ("scroll", "fold scrolled scrolling scrolls offscreen"),
        ("onboarding", "onboarding welcome intro"),
        ("break", "breaks broken breaking split splits wrap wraps wrapped"),
        ("overlap", "overlaps overlapping covers covered cover"),
        ("touch", "touch tap hit"),
        ("hidden", "hidden obscured behind"),
        ("heading", "headings title titles"),
        ("button", "buttons")):
    for _w in _words.split():
        SYNONYMS[_w] = _canon
STOP |= set("only still also very more than into over onto up down out so then there their they them which what "
            "who has have had been being but if else too one two three all any each both some such per via".split())


def stem(word):
    if word in SYNONYMS:
        return SYNONYMS[word]
    for suffix, replacement in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("ly", ""), ("s", "")):
        if len(word) > len(suffix) + 2 and word.endswith(suffix) and not word.endswith("ss"):
            word = word[:-len(suffix)] + replacement
            break
    return SYNONYMS.get(word, word)


def tokens(title):
    """The meaningful words of a title, lower-cased and reduced to a stem. Works for any alphabet."""
    return {stem(t) for t in re.findall(r"[^\W_]+", (title or "").lower()) if t not in STOP and len(t) > 1}


# How alike two titles must be to count as the same problem. Measured on 50 real titles from a 8-tester run
# (hand-labelled): precision stayed 100% from 0.40 to 0.52 and fell below that, so this sits inside the safe
# band. Merging two different problems hides one of them, which is worse than leaving a duplicate.
SAME_PROBLEM = 0.44
SAME_SCREEN_BONUS = 0.05     # a little easier when both were seen on the screen of the same name
MIN_SHARED = 2               # one shared word ("crash", "button") is never enough


def similar(a, b):
    """Overlap coefficient: how much of the shorter title the longer one contains (0 to 1)."""
    shared = len(a & b)
    if shared < MIN_SHARED:
        return 0.0
    return shared / min(len(a), len(b))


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


def group_score(toks, screen, group):
    """How well an issue fits a group: its average similarity to the group's members (0 if it falls short)."""
    score = sum(similar(toks, t) for t in group["member_tokens"]) / len(group["member_tokens"])
    same_screen = bool(screen) and group["screens"] == {screen}
    return score if score >= SAME_PROBLEM - (SAME_SCREEN_BONUS if same_screen else 0) else 0.0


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
        home, best = None, 0.0
        for g in groups:
            score = group_score(toks, screen, g)
            if score > best:
                home, best = g, score
        if home is None:
            home = {"title": it["title"].strip(), "severity": sev(it.get("severity")), "member_tokens": [], "titles": [],
                    "screen": it.get("screen") or "", "screens": set(), "personas": [], "causes": set(),
                    "evidence": {}, "notes": []}
            groups.append(home)
        home["member_tokens"].append(toks)
        if it["title"].strip() not in home["titles"]:
            home["titles"].append(it["title"].strip())
        home["screens"].add(screen)
        if pid not in home["personas"]:
            home["personas"].append(pid)
        home["causes"].add(cause_of(it.get("cause")))
        home["notes"].append({"pid": pid, "cause": cause_of(it.get("cause")), "title": it["title"].strip(),
                              "detail": str(it.get("detail") or "").strip()})
        shots = [str(x) for x in (it.get("screens") or [])]
        home["evidence"].setdefault(pid, [])
        home["evidence"][pid] += [x for x in shots if x not in home["evidence"][pid]]
    for g in groups:
        g["personas"].sort()
        kinds = {(meta.get(p) or {}).get("kind", "icp") for p in g["personas"]}
        g["segment"] = "both" if len(kinds) > 1 else next(iter(kinds))
        g["cause"] = next(c for c in CAUSES if c in g["causes"])
        g["mixed"] = len(g["causes"] - {"unclear"}) > 1     # "unclear" is a missing answer, not a disagreement
    groups.sort(key=lambda g: (-RANK[g["severity"]], -len(g["personas"]), g["title"].lower()))
    return groups


def evidence(g):
    """Which screenshots prove it: 'ana 03,04; big 05'. 'none' when nobody cited one."""
    parts = ["%s %s" % (p, ",".join(shots)) for p, shots in sorted(g["evidence"].items()) if shots]
    if not parts:
        return "none cited"
    return "; ".join(parts[:3]) + (" ..." if len(parts) > 3 else "")


def title_cell(g):
    """The group's title, plus how the others worded it, so a wrong merge is easy to spot."""
    text = g["title"].replace("|", "/")
    others = [t.replace("|", "/") for t in g["titles"] if t != g["title"]]
    if others:
        text += " (also reported as: %s%s)" % ("; ".join(clip(t, 90) for t in others[:2]),
                                               " ..." if len(others) > 2 else "")
    return text


def type_cell(g):
    return TYPE_LABEL[g["cause"]] + (" (**mixed reasons**)" if g["mixed"] else "")


def reasons_section(groups):
    """For every issue merged from several reports: who said what, so the merge cannot hide a second cause."""
    merged = [g for g in groups if len(g["notes"]) > 1]
    if not merged:
        return []
    out = ["## Merged issues: what each tester said", "",
           "Issues are merged by wording. **Mixed reasons** means the testers disagree on the cause: check whether "
           "it is really one problem.", ""]
    for g in sorted(merged, key=lambda g: not g["mixed"]):      # disagreements first, otherwise the same order
        out.append("- **%s**%s" % (clip(g["title"]), " (**mixed reasons**)" if g["mixed"] else ""))
        for n in sorted(g["notes"], key=lambda n: n["pid"]):
            out.append("  - %s (%s): %s" % (n["pid"], TYPE_LABEL[n["cause"]], clip(n["detail"] or n["title"], 240)))
    return out + [""]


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


def is_criteria_tester(m):
    return bool(m.get("criteria") or m.get("criteria_skipped"))


def matrix_section(meta, results):
    """Pass or fail per phone setting (devices mode). Criteria checkers have their own table."""
    rows = sorted(((pid, d) for pid, d in results.items() if not is_criteria_tester(meta.get(pid) or {})),
                  key=lambda kv: ((meta.get(kv[0]) or {}).get("setting", kv[0]), kv[0]))
    if not rows:
        return []
    out = ["## Device matrix", "",
           "| Setting | Platform | Device | Task done | Issues | Worst issue |", "|---|---|---|---|---|---|"]
    for pid, data in rows:
        m = meta.get(pid) or {}
        w = worst_issue(data)
        out.append("| %s | %s | %s | %s | %d | %s |" % (
            m.get("setting", pid), m.get("platform", ""), data.get("device", ""),
            {True: "pass", False: "FAIL"}.get(data.get("goal_reached"), "?"), len(issues_of(data)),
            (w["title"] if w else "").replace("|", "/")))
    out.append("")
    return out


RESULT_LABEL = {"pass": "pass", "fail": "FAIL", "not_possible": "not possible", "not_tested": "not tested"}
PLATFORM_LABEL = {"ios": "iOS", "android": "Android"}


def criteria_section(meta, results):
    """Pass or fail per criterion and platform (devices mode with --criteria)."""
    testers = [(pid, m) for pid, m in meta.items() if is_criteria_tester(m)]
    if not testers:
        return []
    plats = [p for p in ("ios", "android") if any(m.get("platform") == p for _, m in testers)]
    rows, failed, checked = {}, 0, 0
    for pid, m in testers:
        plat = m.get("platform", "")
        data = results.get(pid)
        reported = {c.get("id"): c for c in ((data or {}).get("criteria") or []) if isinstance(c, dict)}
        for c in m.get("criteria") or []:
            row = rows.setdefault(c["id"], {"label": c.get("label", c["id"]), "bundle": c.get("bundle", ""), "cells": {}})
            if data is None:
                cell = "did not finish"
            else:
                r = reported.get(c["id"]) or {}
                cell = RESULT_LABEL.get(r.get("result"), "not tested")
                checked += r.get("result") in ("pass", "fail")
                if r.get("result") == "fail":
                    failed += 1
                    if r.get("screen"):
                        cell += " (shot %s)" % r["screen"]
            row["cells"][plat] = cell
        for c in m.get("criteria_skipped") or []:
            row = rows.setdefault(c["id"], {"label": c.get("label", c["id"]), "bundle": c.get("bundle", ""), "cells": {}})
            row["cells"][plat] = "n/a: %s" % c.get("reason", "")
    out = ["## Criteria", "", "%d of %d checks failed." % (failed, checked), "",
           "| Criterion | Bundle | " + " | ".join(PLATFORM_LABEL[p] for p in plats) + " |",
           "|---|---|" + "---|" * len(plats)]
    for row in rows.values():
        out.append("| %s | %s | %s |" % (row["label"].replace("|", "/"), row["bundle"],
                                         " | ".join(row["cells"].get(p, "") for p in plats)))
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


TYPE_LABEL = {"defect": "bug", "unclear": "unclear", "friction": "friction", "environment": "test setup"}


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


GENERATED = "<!-- generated from findings.json by merge_reports.py -->"


def shot_link(folder, shot):
    name = "%s.png" % shot
    return "[%s](%s)" % (shot, name) if os.path.isfile(os.path.join(folder, name)) else str(shot)


def render_report(folder, pid, meta, data):
    """A readable report.md made only from what findings.json holds."""
    m = meta.get(pid) or {}
    dev = data.get("device") or (m.get("device", {}).get("name", "") if isinstance(m.get("device"), dict) else "")
    out = [GENERATED, "", "# %s%s" % (pid, (" (%s)" % m["name"]) if m.get("name") else ""), ""]
    facts = [("Kind", m.get("kind", "icp")), ("Device", dev),
             ("Goal reached", {True: "yes", False: "no"}.get(data.get("goal_reached"), "?")),
             ("Score", data.get("score", "?")), ("Covered", coverage_text(data)), ("Verdict", VERDICT_LABEL.get(data.get("verdict"), data.get("verdict") or "")),
             ("Steps", steps_text(data))]
    out += ["- **%s:** %s" % (k, v) for k, v in facts if v not in ("", None)]
    out.append("")
    issues = sorted(issues_of(data), key=lambda i: -RANK[sev(i.get("severity"))])
    kinds = (("Issues, most serious first", ("defect", "unclear")), ("Friction (check with real people)", ("friction",)),
             ("Probably the test setup, not the app", ("environment",)))
    for heading, causes in kinds:
        part = [i for i in issues if cause_of(i.get("cause")) in causes]
        if not part:
            continue
        out += ["## " + heading, ""]
        for i in part:
            out.append("### [%s] %s" % (sev(i.get("severity")), i["title"].strip()))
            if i.get("screen"):
                out.append("- Screen: %s" % i["screen"])
            if i.get("screens"):
                out.append("- Screenshots: %s" % ", ".join(shot_link(folder, x) for x in i["screens"]))
            if i.get("repro"):
                out.append("- How to get there: %s" % i["repro"])
            if i.get("detail"):
                out.append("- What happened: %s" % i["detail"])
            out.append("")
    if not issues:
        out += ["## Issues", "", "No issues reported.", ""]
    checks = [c for c in (data.get("criteria") or []) if isinstance(c, dict) and c.get("id")]
    if checks:
        out += ["## Criteria", ""]
        for c in checks:
            line = "- %s: %s" % (c["id"], RESULT_LABEL.get(c.get("result"), "not tested"))
            if c.get("screen"):
                line += " (shot %s)" % shot_link(folder, c["screen"])
            if c.get("note"):
                line += ". %s" % c["note"]
            out.append(line)
        out.append("")
    d = data.get("debrief")
    if isinstance(d, dict):
        out += ["## In their own words", "",
                "- Keep the app: %s. %s" % (d.get("keep", "?"), d.get("keep_why", "")),
                "- Pay: %s. %s" % (PAY_LABEL.get(str(d.get("pay", "?")).lower(), d.get("pay", "?")), d.get("pay_why", ""))]
        if d.get("most_confusing"):
            out.append("- Most confusing: %s" % d["most_confusing"])
        out.append("")
    nc = [str(x) for x in (data.get("not_covered") or [])]
    out += ["## Not covered", ""] + (["- " + x for x in nc] if nc else ["The tester did not list anything it left out."]) + [""]
    out += ["_Made from findings.json: the tester did not save its own write-up._", ""]
    return "\n".join(out)


def ensure_reports(run_dir, meta, results):
    """Write report.md for every tester that has none. Return the ids written."""
    written = []
    for pid, data in results.items():
        folder = os.path.join(run_dir, pid)
        path = os.path.join(folder, "report.md")
        if os.path.isfile(path):
            with open(path) as f:
                if not f.readline().startswith(GENERATED):
                    continue                      # the tester wrote this one: leave it alone
        with open(path, "w") as f:
            f.write(render_report(folder, pid, meta, data))
        written.append(pid)
    return written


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
        out += criteria_section(meta, results)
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
            out.append("| %s | %s | %s | %s | %s | %s |" % (g["severity"], title_cell(g), type_cell(g),
                                                           who(g, total), evidence(g), SEGMENT_LABEL.get(g["segment"], g["segment"])))
    else:
        out.append("No issues reported.")
    out.append("")
    if friction:
        out += ["## Friction for these personas (check with real people)", "",
                "The app works as built, but a simulated person struggled. These are questions about the design, not bugs.", "",
                "| Issue | Hit by | Evidence (screenshots) |", "|---|---|---|"]
        for g in friction:
            out.append("| %s | %s | %s |" % (title_cell(g), who(g, total), evidence(g)))
        out.append("")
    if environment:
        out += ["## Probably the test setup, not the app", ""]
        for g in environment:
            out.append("- %s (%s)" % (g["title"], who(g, total)))
        out.append("")
    out += reasons_section(main + friction)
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
        lines.append("[%s] %s (%s)%s" % (g["severity"], g["title"], who(g, len(results)),
                                         " - mixed reasons, check the summary" if g["mixed"] else ""))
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
    made = ensure_reports(a.run_dir, meta, results)
    groups = group_issues(results, meta)
    path = os.path.join(a.run_dir, "SUMMARY.md")
    with open(path, "w") as f:
        f.write(render(a.run_dir, meta, results, incomplete, groups))
    main_groups, friction, environment = split_groups(groups)
    print("wrote %s" % path)
    if made:
        print("made report.md from findings.json for: %s" % ", ".join(made))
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
