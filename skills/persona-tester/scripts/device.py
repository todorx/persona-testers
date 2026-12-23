#!/usr/bin/env python3
"""device.py - one command-line tool to drive a phone. Same commands on the
iOS Simulator (needs Xcode + AXe) and on an Android emulator (needs adb).

    device.py boot     ios <udid> | android <avd> [--port N] [--window]
    device.py shutdown <platform> <id>
    device.py install  <platform> <id> <path to .app or .apk>
    device.py setup    <platform> <id> --persona persona.json [--app-id APP]
    device.py reset    <platform> <id>
    device.py launch   <platform> <id> <app-id> [--fresh]
    device.py interrupt <platform> <id> resume|ring|answer|airplane|restore
    device.py status   <platform> <id> <app-id>
    device.py shot     <platform> <id> <outdir> <NN> [--all]
    device.py tap      <platform> <id> X Y [--long]
    device.py leave    <platform> <id> X Y [--after 300] [--back-at X Y]   tap (Save), then go back while it is still working
    device.py swipe    <platform> <id> X1 Y1 X2 Y2 [--ms 400]
    device.py scroll   <platform> <id> down|up|left|right
    device.py type     <platform> <id> "text"
    device.py key      <platform> <id> back|home|enter|backspace

Conditions, for the criteria checks (each says "not possible on iOS" where the Simulator cannot do it):
    device.py network    <platform> <id> off|on|slow|flaky        airplane mode and bad connections (Android)
    device.py permission <platform> <id> <app-id> grant|revoke <location|camera|microphone|notifications|photos|contacts|calendar>
    device.py kill       <platform> <id> <app-id>                 stop the app's process, as if the system killed it
    device.py open-url   <platform> <id> <url>                    open a deep link
    device.py rotate     <platform> <id> landscape|portrait       (Android)
    device.py battery    <platform> <id> low|normal               (Android)
    device.py timezone   <platform> <id> <Area/City>              (Android)
`reset` puts every one of these back.

<platform> is "ios" or "android". <id> is a simulator UDID or an adb serial.
After `setup`, every action is logged to <output folder>/trace.jsonl and every screenshot is compared with
the earlier ones (coverage.json, plus a "coverage:" hint line). to_maestro.py turns the trace into a flow.
Standard library only. Errors go to stderr as "Error: ..." with exit code 1.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

SETTLE = 0.8          # seconds to let the screen settle after an action
MAX_LINES = 60        # element lines printed per screen unless --all


def die(msg):
    print("Error: " + msg, file=sys.stderr)
    sys.exit(1)


def sh(cmd, timeout=60, check=True, env=None, binary=False):
    cmd = [str(c) for c in cmd]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, text=not binary)
    except FileNotFoundError:
        die("command not found: %s" % cmd[0])
    except subprocess.TimeoutExpired:
        die("timed out: %s" % " ".join(cmd[:4]))
    if check and r.returncode != 0:
        err = r.stderr.decode(errors="replace") if binary else r.stderr
        out = "" if binary else r.stdout
        die("%s failed: %s" % (" ".join(cmd[:4]), (err.strip() or out.strip())[:300]))
    return r.stdout if binary else r.stdout.strip()


# --------------------------------------------------------------------- state


def state_file(platform, dev):
    d = os.path.join(tempfile.gettempdir(), "persona-testers")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "%s-%s.json" % (platform, dev))


def load_state(platform, dev):
    try:
        with open(state_file(platform, dev)) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(platform, dev, st):
    with open(state_file(platform, dev), "w") as f:
        json.dump(st, f)


def clear_state(platform, dev):
    try:
        os.remove(state_file(platform, dev))
    except OSError:
        pass


# ------------------------------------------------- trace and screen coverage
#
# While a tester works, every action is appended to <output folder>/trace.jsonl
# (to_maestro.py turns that into a replayable flow) and every screenshot is
# compared with the screens seen before (coverage.json, and a one-line hint that
# tells the tester when it is going in circles). The output folder is the one that
# holds persona.json (`setup --persona`), or the folder given to `shot`.

BUDGETS = {"icp": 30, "stress": 30, "device": 20, "feature": 25}
PER_CRITERION = 8     # actions for each criterion of a checklist, on top of 6 to do the task once normally


def budget_for(persona):
    if persona.get("deep"):
        return 100
    if persona.get("criteria"):
        return 6 + PER_CRITERION * len(persona["criteria"])
    return BUDGETS.get(persona.get("kind"), BUDGETS["icp"])
SAME_SCREEN = 0.75    # share of matching labels that makes two screenshots "the same screen"


def screen_signature(elems):
    """A comparable fingerprint of a screen: its labels, with digits blurred so clocks and counters do not matter."""
    sig = set()
    for e in elems:
        label = re.sub(r"\d+", "#", (e.get("label") or "").lower()).strip()[:40]
        if label and not label.startswith("("):
            sig.add("%s:%s" % ("text" if e["kind"] == "text" else "ctl", label))
    return sorted(sig)


def same_screen(a, b):
    a, b = set(a), set(b)
    return bool(a and b) and len(a & b) / len(a | b) >= SAME_SCREEN


def screen_title(elems):
    for kind in ("text", None):
        for e in sorted(elems, key=lambda e: (e["y"], e["x"])):
            if (kind is None or e["kind"] == kind) and e["label"] and not e["label"].startswith("("):
                return e["label"][:40]
    return ""


def register_screen(st, nn, sig, title=""):
    """Record one screenshot in the state. Returns (screen number, visit count, first shot)."""
    screens = st.setdefault("screens", [])
    for i, s in enumerate(screens, 1):
        if same_screen(sig, s["sig"]):
            s["visits"] += 1
            return i, s["visits"], s["first"]
    screens.append({"sig": sig, "first": nn, "visits": 1, "title": title})
    return len(screens), 1, nn


def coverage_hint(number, visits, first, actions, budget):
    line = "coverage: new screen (#%d)" % number if visits == 1 else \
        "coverage: seen before (first in shot %s, visit %d). Going in circles? Try something different." % (first, visits)
    line += " | action %d of ~%d" % (actions, budget)
    if actions >= budget:
        line += " | budget reached: finish up and write the report"
    elif actions >= budget - 3:
        line += " | %d action(s) left" % (budget - actions)
    return line


def element_at(elems, x, y):
    """The control (else the text) under a tap point, smallest first."""
    hits = [e for e in elems if abs(x - e["x"]) <= e["w"] / 2 and abs(y - e["y"]) <= e["h"] / 2]
    hits.sort(key=lambda e: (e["kind"] == "text", e["w"] * e["h"]))
    return hits[0] if hits else None


def note_shot(platform, dev, outdir, nn, elems, size):
    """Called after every screenshot. Returns the coverage hint line, or "" if there is no tree."""
    st = load_state(platform, dev)
    st["last_shot"] = nn
    if not st.get("trace_dir"):
        st["trace_dir"] = os.path.abspath(outdir)
    line = ""
    if elems:
        st["screen_size"] = list(size)
        st["last_elems"] = [{k: e[k] for k in ("kind", "label", "x", "y", "w", "h")} for e in elems]
        number, visits, first = register_screen(st, nn, screen_signature(elems), screen_title(elems))
        budget = st.get("budget") or BUDGETS["icp"]
        line = coverage_hint(number, visits, first, st.get("actions", 0), budget)
        shots = sum(s["visits"] for s in st["screens"])
        cov = {"screens": len(st["screens"]), "screenshots": shots, "repeat_views": shots - len(st["screens"]),
               "actions": st.get("actions", 0), "budget": budget,
               "list": [{"first_shot": s["first"], "visits": s["visits"], "title": s["title"]} for s in st["screens"]]}
        with open(os.path.join(st["trace_dir"], "coverage.json"), "w") as f:
            json.dump(cov, f, indent=2, ensure_ascii=False)
    save_state(platform, dev, st)
    return line


def trace_action(platform, dev, action, counts=True, **rec):
    """Append one action to trace.jsonl (does nothing before `setup` or the first `shot`)."""
    st = load_state(platform, dev)
    d = st.get("trace_dir")
    if not d:
        return
    if action == "tap" and "x" in rec:
        hit = element_at(st.get("last_elems", []), rec["x"], rec["y"])
        if hit:
            rec["label"], rec["kind"] = hit["label"], hit["kind"]
    w, h = st.get("screen_size") or (0, 0)
    if w and h:
        for k_x, k_y, name in (("x", "y", "at"), ("x1", "y1", "from"), ("x2", "y2", "to")):
            if k_x in rec:
                rec[name] = "%d%%,%d%%" % (round(100 * rec[k_x] / w), round(100 * rec[k_y] / h))
    if counts:
        st["actions"] = st.get("actions", 0) + 1
    rec.update(action=action, step=st.get("actions", 0), platform=platform, screen=st.get("last_shot", "00"))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "trace.jsonl"), "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    save_state(platform, dev, st)


# ------------------------------------------------------------------- locating


def android_roots():
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
             os.path.expanduser("~/Library/Android/sdk"), os.path.expanduser("~/Android/Sdk"),
             "/opt/homebrew/share/android-commandlinetools", "/usr/local/share/android-commandlinetools",
             "/opt/homebrew/share/android-sdk", "/usr/local/share/android-sdk"]
    return [r for r in roots if r and os.path.isdir(r)]


def find_android_tool(name, sub):
    p = shutil.which(name)
    if p:
        return p
    for r in android_roots():
        c = os.path.join(r, sub, name)
        if os.path.isfile(c):
            return c
    return None


def adb_bin():
    p = find_android_tool("adb", "platform-tools")
    if not p:
        die("adb not found. Install the Android SDK platform-tools or set ANDROID_HOME.")
    return p


_READY = set()


def wait_ready(dev, timeout=90):
    """adb can restart between commands and report a booted device as 'offline' for a few seconds."""
    end = time.time() + timeout
    while time.time() < end:
        out = sh([adb_bin(), "-s", dev, "get-state"], check=False, timeout=20)
        if out.strip().splitlines()[-1:] == ["device"]:
            return
        time.sleep(2)
    die("device %s is not ready (adb reports it offline or missing)" % dev)


def adb(dev, *args, **kw):
    if dev not in _READY:
        wait_ready(dev)
        _READY.add(dev)
    return sh([adb_bin(), "-s", dev] + list(args), **kw)


def axe(udid, *args, **kw):
    if not shutil.which("axe"):
        die("AXe not found. Install it with: brew install cameroncooke/axe/axe")
    return sh(["axe"] + [str(a) for a in args] + ["--udid", udid], **kw)


def simctl(*args, **kw):
    return sh(["xcrun", "simctl"] + [str(a) for a in args], **kw)


# ------------------------------------------------------------ element parsing


BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def _elem(kind, label, x, y, w, h, note=""):
    return {"kind": kind, "label": label, "x": int(x + w / 2), "y": int(y + h / 2), "w": int(w), "h": int(h), "note": note}


def _drop_duplicate_text(elems):
    """A text inside a button with the same label is noise: keep the button."""
    boxes = [(e, e["x"] - e["w"] / 2, e["y"] - e["h"] / 2, e["x"] + e["w"] / 2, e["y"] + e["h"] / 2)
             for e in elems if e["kind"] in ("button", "field")]
    out, seen = [], set()
    for e in elems:
        if e["kind"] == "text":
            if any(b[0]["label"] == e["label"] and b[1] <= e["x"] <= b[3] and b[2] <= e["y"] <= b[4] for b in boxes):
                continue
        key = (e["kind"], e["label"], e["x"], e["y"])
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def parse_android_xml(xml_text, density=160):
    """uiautomator dump -> (screen_w, screen_h, elements, unlabeled, small_targets)."""
    root = ET.fromstring(xml_text)
    dp = density / 160.0
    elems, unlabeled, small = [], [], []
    screen_w = screen_h = 0

    def subtree_has_label(n):
        return any(c.get("text") or c.get("content-desc") for c in n.iter("node"))

    for n in root.iter("node"):
        m = BOUNDS.match(n.get("bounds", ""))
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        if not screen_w:
            screen_w, screen_h = x2, y2
        full_w, full_h = x2 - x1, y2 - y1
        x1, y1, x2, y2 = max(x1, 0), max(y1, 0), min(x2, screen_w), min(y2, screen_h)  # visible part only
        w, h = x2 - x1, y2 - y1
        if w <= 0 or h <= 0:
            continue
        text, desc = n.get("text") or "", n.get("content-desc") or ""
        label = text or desc
        cls = n.get("class") or ""
        clickable = n.get("clickable") == "true" or n.get("checkable") == "true"
        scrollable = n.get("scrollable") == "true"
        is_field = cls.endswith("EditText")
        notes = []
        if n.get("enabled") == "false":
            notes.append("disabled")
        if n.get("checked") == "true":
            notes.append("checked")
        if n.get("focused") == "true":
            notes.append("focused")
        if is_field:
            elems.append(_elem("field", label or "(empty field)", x1, y1, w, h, " ".join(notes)))
        elif clickable:
            if not label and not subtree_has_label(n):
                rid = (n.get("resource-id") or "").split("/")[-1]
                label = "(no name)" + (" id=" + rid if rid else "")
                unlabeled.append("%s at (%d,%d)" % (rid or cls.split(".")[-1], x1 + w // 2, y1 + h // 2))
            elif not label:
                label = next((c.get("text") or c.get("content-desc") for c in n.iter("node")
                              if c.get("text") or c.get("content-desc")), "")
            elems.append(_elem("button", label, x1, y1, w, h, " ".join(notes)))
            if min(full_w, full_h) < 48 * dp:
                small.append("%s %dx%dpx at (%d,%d)" % (label[:30], full_w, full_h, x1 + w // 2, y1 + h // 2))
        elif scrollable:
            elems.append(_elem("scroll", label or "scrollable area", x1, y1, w, h, "scrollable"))
        elif label:
            elems.append(_elem("text", label, x1, y1, w, h, " ".join(notes)))
    return screen_w, screen_h, _drop_duplicate_text(elems), unlabeled, small


IOS_BUTTONS = {"Button", "Link", "Tab", "Cell", "Switch", "Toggle", "SegmentedControl", "Stepper", "Picker",
               "PageIndicator", "MenuItem", "Key", "TabBarButton"}
IOS_FIELDS = {"TextField", "SecureTextField", "SearchField", "TextView"}


def parse_ios_tree(tree):
    """axe describe-ui JSON -> (screen_w, screen_h, elements, unlabeled, small_targets). Points."""
    roots = tree if isinstance(tree, list) else [tree]
    screen_w = screen_h = 0
    for r in roots:
        f = r.get("frame") or {}
        if r.get("type") == "Application" and f:
            screen_w, screen_h = f["width"], f["height"]
            break
    elems, unlabeled, small = [], [], []

    def visit(n):
        f = n.get("frame") or {}
        t = n.get("type") or ""
        label = (n.get("AXLabel") or "").strip()
        value = n.get("AXValue")
        if f and screen_w:
            x, y, w, h = f.get("x", 0), f.get("y", 0), f.get("width", 0), f.get("height", 0)
            on_screen = w > 0 and h > 0 and x + w > 0 and y + h > 0 and x < screen_w and y < screen_h
            full_w, full_h = w, h
            if on_screen:  # clip to the visible part so the tap point is on screen
                x2, y2 = min(x + w, screen_w), min(y + h, screen_h)
                x, y = max(x, 0), max(y, 0)
                w, h = x2 - x, y2 - y
            if on_screen and t != "Application":
                note = []
                if n.get("enabled") is False:
                    note.append("disabled")
                if value not in (None, "") and t not in ("StaticText", "Heading"):
                    note.append("value=%s" % str(value)[:40])
                if t in IOS_FIELDS:
                    shown = label or (str(value) if value not in (None, "") else "(empty field)")
                    if label:
                        pass
                    else:
                        note = [n_ for n_ in note if not n_.startswith("value=")]
                    elems.append(_elem("field", shown, x, y, w, h, " ".join(note)))
                elif t in IOS_BUTTONS:
                    if not label and t == "Button" and not n.get("children"):
                        unlabeled.append("%s at (%d,%d)" % (n.get("AXUniqueId") or "button", x + w / 2, y + h / 2))
                        label = "(no name)" + (" id=%s" % n["AXUniqueId"] if n.get("AXUniqueId") else "")
                    if label or t != "Cell":
                        elems.append(_elem("button", label, x, y, w, h, " ".join(note)))
                    if t in ("Button", "Switch", "Toggle") and min(full_w, full_h) < 44:
                        small.append("%s %dx%dpt at (%d,%d)" % (label[:30], full_w, full_h, x + w / 2, y + h / 2))
                elif t == "Slider":
                    if w <= 40 or h <= 40:  # a scroll bar, whatever its language
                        elems.append(_elem("scroll", "scrollable area (%s)" % label, x, y, w, h, "scrollable"))
                    else:
                        elems.append(_elem("button", label, x, y, w, h, " ".join(note)))
                elif t in ("StaticText", "Heading") and label:
                    elems.append(_elem("text", label, x, y, w, h, " ".join(note)))
        for c in n.get("children") or []:
            visit(c)

    for r in roots:
        visit(r)
    return screen_w, screen_h, _drop_duplicate_text(elems), unlabeled, small


def format_screen(elems, unlabeled, small, show_all=False, unit="px", min_target=""):
    lines = []
    ordered = sorted(elems, key=lambda e: (e["y"], e["x"]))
    for i, e in enumerate(ordered, 1):
        if not show_all and len(lines) >= MAX_LINES:
            lines.append("... %d more (use --all)" % (len(ordered) - MAX_LINES))
            break
        note = (" [%s]" % e["note"]) if e["note"] else ""
        if e["kind"] == "text":
            lines.append('  text   "%s"  @(%d,%d)%s' % (e["label"][:80], e["x"], e["y"], note))
        else:
            lines.append('  %-6s "%s"  tap (%d,%d)  %dx%d%s' % (e["kind"], e["label"][:60], e["x"], e["y"], e["w"], e["h"], note))
    if not lines:
        lines.append("  (no elements reported: look at the screenshot and estimate coordinates)")
    check = []
    unlabeled, small = list(dict.fromkeys(unlabeled)), list(dict.fromkeys(small))
    if unlabeled:
        check.append("%d control(s) without a name: %s" % (len(unlabeled), "; ".join(unlabeled[:4])))
    if small:
        check.append("%d touch target(s) under %s: %s" % (len(small), min_target, "; ".join(small[:4])))
    if check:
        lines.append("accessibility check: " + " | ".join(check))
    return "\n".join(lines)


# -------------------------------------------------------------------- android


def a_density(dev):
    out = adb(dev, "shell", "wm", "density", check=False)
    nums = re.findall(r"(\d+)", out.splitlines()[-1] if out else "")
    return int(nums[-1]) if nums else 160


def a_size(dev):
    out = adb(dev, "shell", "wm", "size", check=False)
    m = re.findall(r"(\d+)x(\d+)", out)
    return (int(m[-1][0]), int(m[-1][1])) if m else (1080, 1920)


def a_dump(dev):
    for _ in range(2):
        adb(dev, "shell", "uiautomator", "dump", "/sdcard/pt_ui.xml", check=False, timeout=30)
        xml = adb(dev, "exec-out", "cat", "/sdcard/pt_ui.xml", check=False, timeout=30)
        if xml.lstrip().startswith("<"):
            return xml
        time.sleep(1)
    return ""


def a_focus(dev):
    out = adb(dev, "shell", "dumpsys", "window", check=False, timeout=30)
    m = re.search(r"mCurrentFocus=.*?\s([\w.]+)/([\w.$]+)", out)
    return "%s/%s" % (m.group(1), m.group(2)) if m else "unknown"


def a_shot(a):
    png = os.path.join(a.outdir, "%s.png" % a.nn)
    data = adb(a.id, "exec-out", "screencap", "-p", binary=True, timeout=60)
    open(png, "wb").write(data)
    xml = a_dump(a.id)
    dens = a_density(a.id)
    w, h = a_size(a.id)
    print("screenshot: %s  (%dx%d px; tap coordinates are these pixels)" % (png, w, h))
    print("focus: %s" % a_focus(a.id))
    if not xml:
        print("elements: could not read the screen tree (app animating?). Use the screenshot.")
        return
    sw, sh_, elems, unl, small = parse_android_xml(xml, dens)
    print("elements:")
    print(format_screen(elems, unl, small, a.all, "px", "48dp"))
    hint = note_shot("android", a.id, a.outdir, a.nn, elems, (sw or w, sh_ or h))
    if hint:
        print(hint)


def a_tap(a):
    if a.long:
        adb(a.id, "shell", "input", "swipe", a.x, a.y, a.x, a.y, 800)
    else:
        adb(a.id, "shell", "input", "tap", a.x, a.y)


def a_swipe(a):
    adb(a.id, "shell", "input", "swipe", a.x1, a.y1, a.x2, a.y2, a.ms)


def a_scroll(a):
    w, h = a_size(a.id)
    cx, cy = w // 2, h // 2
    d = {"down": (cx, int(h * .7), cx, int(h * .3)), "up": (cx, int(h * .3), cx, int(h * .7)),
         "left": (int(w * .8), cy, int(w * .2), cy), "right": (int(w * .2), cy, int(w * .8), cy)}[a.direction]
    adb(a.id, "shell", "input", "swipe", *d, 400)


def a_type(a):
    if not a.text.isascii():
        die("Android typing supports plain ASCII only. Type a transliterated or English value instead.")
    adb(a.id, "shell", "input", "text", shlex.quote(a.text.replace(" ", "%s")))


def a_key(a):
    code = {"back": 4, "home": 3, "enter": 66, "backspace": 67}[a.name]
    adb(a.id, "shell", "input", "keyevent", code)


def a_launch(a):
    if a.fresh:
        adb(a.id, "shell", "pm", "clear", a.app, check=False)
        st = load_state("android", a.id)  # clearing the app also drops the language `setup` gave it
        if st.get("locale") and st.get("saved", {}).get("locale"):
            adb(a.id, "shell", "cmd", "locale", "set-app-locales", a.app, "--locales", st["locale"], check=False)
    adb(a.id, "shell", "am", "force-stop", a.app, check=False)
    out = adb(a.id, "shell", "monkey", "-p", a.app, "-c", "android.intent.category.LAUNCHER", "1", check=False)
    if "No activities found" in out or "monkey aborted" in out.lower():
        die("could not launch %s (is it installed on this device?)" % a.app)


def a_status(a):
    pid = adb(a.id, "shell", "pidof", a.app, check=False)
    print("running: %s" % ("yes" if pid.strip() else "NO (not running: it may have crashed or been closed)"))
    crash = adb(a.id, "logcat", "-b", "crash", "-d", "-t", "40", check=False, timeout=30)
    lines = [l for l in crash.splitlines() if a.app in l or "FATAL EXCEPTION" in l]
    if lines:
        print("recent crash log lines:")
        for l in lines[-6:]:
            print("  " + l[:200])


def a_setup(a, persona):
    d = persona.get("device", {})
    st = {"app": a.app_id, "saved": {}}
    saved = st["saved"]
    if d.get("font_scale") is not None:
        saved["font_scale"] = adb(a.id, "shell", "settings", "get", "system", "font_scale", check=False)
        adb(a.id, "shell", "settings", "put", "system", "font_scale", d["font_scale"])
    if d.get("theme") in ("dark", "light"):
        out = adb(a.id, "shell", "cmd", "uimode", "night", check=False)
        m = re.search(r"(yes|no|auto)", out)
        saved["night"] = m.group(1) if m else "auto"
        adb(a.id, "shell", "cmd", "uimode", "night", "yes" if d["theme"] == "dark" else "no")
    if d.get("increase_contrast") is not None:
        saved["contrast"] = adb(a.id, "shell", "settings", "get", "secure", "high_text_contrast_enabled", check=False)
        adb(a.id, "shell", "settings", "put", "secure", "high_text_contrast_enabled", 1 if d["increase_contrast"] else 0)
    if d.get("form") == "small-phone":
        saved["wm"] = True
        adb(a.id, "shell", "wm", "size", "640x1136")
        adb(a.id, "shell", "wm", "density", "320")
    net = d.get("network", "normal")
    if net != "normal":
        st["conditions"] = {"network": True}
        android_network(a.id, "off" if net == "offline" else net)
    geo = persona.get("geo")
    if geo and a.id.startswith("emulator-"):
        adb(a.id, "emu", "geo", "fix", geo[1], geo[0], check=False)
    loc = persona.get("locale")
    if loc and a.app_id:
        sdk = int(adb(a.id, "shell", "getprop", "ro.build.version.sdk", check=False) or 0)
        if sdk >= 33:
            adb(a.id, "shell", "cmd", "locale", "set-app-locales", a.app_id, "--locales", loc, check=False)
            saved["locale"] = True
            st["locale"] = loc
        else:
            print("note: app language needs Android 13+; this device is API %d, so the locale was NOT applied." % sdk)
    save_state("android", a.id, st)
    print("android device configured for persona: %s" % json.dumps({k: d.get(k) for k in d}, ensure_ascii=False))


CALLER = "5550100"


def gsm(dev, command):
    reply = adb(dev, "emu", "gsm", command, *([] if command == "list" else [CALLER]))
    if "KO" in reply or "OK" not in reply:
        die("emulator GSM command failed: " + reply)
    return reply


def airplane(dev):
    mode = adb(dev, "shell", "cmd", "connectivity", "airplane-mode")
    if mode not in ("enabled", "disabled"):
        die("cannot read airplane mode: " + mode)
    return mode


def set_airplane(dev, mode):
    adb(dev, "shell", "cmd", "connectivity", "airplane-mode", mode[:-1])
    for _ in range(10):
        if airplane(dev) == mode:
            return
        time.sleep(.2)
    die("airplane mode change unconfirmed, run reset")


def restore_event(dev, st):
    event = st.get("pending")
    if event == "ring":
        if CALLER in gsm(dev, "list"):
            gsm(dev, "cancel")
        if CALLER in gsm(dev, "list"):
            die("simulated call still present, retry reset")
    elif event == "airplane":
        set_airplane(dev, "disabled")  # only started from disabled
    if event:
        del st["pending"]
        save_state("android", dev, st)


def interrupt(a):
    st = load_state(a.platform, a.id)
    event = a.event
    if not st.get("app") or not st.get("trace_dir"):
        die("run setup with --app-id first")
    pending = st.get("pending")
    if event == "resume":
        if a.platform == "ios":
            simctl("launch", a.id, st["app"])
        else:
            adb(a.id, "shell", "am", "start", "-a", "android.intent.action.MAIN",
                "-c", "android.intent.category.LAUNCHER", "-p", st["app"])
    elif a.platform != "android" or not re.fullmatch(r"emulator-\d+", a.id):
        die("calls and airplane mode require an Android emulator")
    elif event == "restore":
        if not pending:
            die("no active interruption")
        restore_event(a.id, st)
    elif event == "answer":
        if pending != "ring":
            die("simulate a ring first")
        gsm(a.id, "accept")
    else:
        if pending:
            die("restore the previous interruption first")
        if event == "airplane" and airplane(a.id) != "disabled":
            die("airplane mode already enabled")
        if event == "ring" and gsm(a.id, "list").strip() != "OK":
            die("expected an idle emulator modem")
        # Save before injection so reset can recover even after a timeout.
        st["pending"] = event
        save_state(a.platform, a.id, st)
        if event == "ring":
            gsm(a.id, "call")
        else:
            set_airplane(a.id, "enabled")
    trace_action(a.platform, a.id, "interrupt", event=event)
    time.sleep(SETTLE)


def a_reset(a):
    st = load_state("android", a.id)
    restore_event(a.id, st)
    saved = st.get("saved", {})
    fs = saved.get("font_scale")
    adb(a.id, "shell", "settings", "put", "system", "font_scale", "1.0" if fs in (None, "", "null") else fs, check=False)
    if "night" in saved:
        adb(a.id, "shell", "cmd", "uimode", "night", saved["night"], check=False)
    if "contrast" in saved:
        c = saved["contrast"]
        adb(a.id, "shell", "settings", "put", "secure", "high_text_contrast_enabled", "0" if c in ("", "null") else c, check=False)
    if saved.get("wm"):
        adb(a.id, "shell", "wm", "size", "reset", check=False)
        adb(a.id, "shell", "wm", "density", "reset", check=False)
    restore_conditions("android", a.id, st)
    if saved.get("locale") and st.get("app"):
        adb(a.id, "shell", "cmd", "locale", "set-app-locales", st["app"], "--locales", "", check=False)
    clear_state("android", a.id)
    print("android device settings restored")


def a_boot(a):
    adb_bin()
    emu = find_android_tool("emulator", "emulator")
    if not emu:
        die("Android emulator binary not found.")
    used = set(re.findall(r"emulator-(\d+)", sh([adb_bin(), "devices"], check=False)))
    port = a.port or next(p for p in range(5554, 5600, 2) if str(p) not in used)
    env = dict(os.environ)
    env.setdefault("ANDROID_AVD_HOME", os.environ.get("ANDROID_AVD_HOME") or os.path.expanduser("~/.android/avd"))
    cmd = [emu, "-avd", a.name, "-port", str(port), "-no-snapshot-save", "-no-boot-anim", "-no-audio"]
    if not a.window:
        cmd += ["-no-window", "-gpu", "swiftshader_indirect"]
    logdir = os.path.join(tempfile.gettempdir(), "persona-testers")
    os.makedirs(logdir, exist_ok=True)
    log = open(os.path.join(logdir, "emulator-%d.log" % port), "w")
    subprocess.Popen(cmd, env=env, stdout=log, stderr=log, start_new_session=True)
    serial = "emulator-%d" % port
    deadline = time.time() + 300
    while time.time() < deadline:
        time.sleep(4)
        out = sh([adb_bin(), "-s", serial, "shell", "getprop", "sys.boot_completed"], check=False, timeout=15)
        if out.strip() == "1":
            print(serial)
            return
    die("emulator %s did not finish booting in 5 minutes (see %s)" % (a.name, log.name))


# ------------------------------------------------------------------------ ios


def i_tree(udid):
    for _ in range(3):
        raw = axe(udid, "describe-ui", check=False, timeout=60)
        try:
            return json.loads(raw)
        except Exception:
            time.sleep(1)
    return None


def i_shot(a):
    png = os.path.join(a.outdir, "%s.png" % a.nn)
    axe(a.id, "screenshot", "--output", png)
    tree = i_tree(a.id)
    for _ in range(3):  # right after a launch only the status bar may exist yet
        if tree and len(parse_ios_tree(tree)[2]) > 2:
            break
        time.sleep(1.5)
        axe(a.id, "screenshot", "--output", png)
        tree = i_tree(a.id)
    px_w = int(re.search(r"pixelWidth: (\d+)", sh(["sips", "-g", "pixelWidth", png])).group(1))
    if not tree:
        print("screenshot: %s" % png)
        print("elements: could not read the screen tree. Use the screenshot.")
        return
    w, h, elems, unl, small = parse_ios_tree(tree)
    scale = round(px_w / w, 1) if w else 1
    print("screenshot: %s  (image is %sx the screen size; element positions below are in POINTS: use them for taps)" % (png, scale))
    print("screen: %dx%d points" % (w, h))
    print("elements:")
    print(format_screen(elems, unl, small, a.all, "pt", "44pt"))
    hint = note_shot("ios", a.id, a.outdir, a.nn, elems, (w, h))
    if hint:
        print(hint)


def i_tap(a):
    args = ["tap", "-x", a.x, "-y", a.y]
    if a.long:
        args += ["--hold", "1"]
    axe(a.id, *args)


def i_swipe(a):
    axe(a.id, "swipe", "--start-x", a.x1, "--start-y", a.y1, "--end-x", a.x2, "--end-y", a.y2, "--duration", a.ms / 1000.0)


def i_size(udid):
    tree = i_tree(udid)
    if not tree:
        die("could not read the screen size")
    w, h, *_ = parse_ios_tree(tree)
    return w, h


def i_scroll(a):
    w, h = i_size(a.id)
    cx, cy = w / 2, h / 2
    d = {"down": (cx, h * .7, cx, h * .3), "up": (cx, h * .3, cx, h * .7),
         "left": (w * .8, cy, w * .2, cy), "right": (w * .2, cy, w * .8, cy)}[a.direction]
    axe(a.id, "swipe", "--start-x", d[0], "--start-y", d[1], "--end-x", d[2], "--end-y", d[3], "--duration", 0.4)


def i_type(a):
    axe(a.id, "type", a.text)


def i_key(a):
    if a.name == "home":
        axe(a.id, "button", "home")
    elif a.name == "enter":
        axe(a.id, "key", 40)
    elif a.name == "backspace":
        axe(a.id, "key", 42)
    else:  # back = edge swipe; tapping the Back button from the element list is more reliable
        w, h = i_size(a.id)
        axe(a.id, "swipe", "--start-x", 2, "--start-y", h / 2, "--end-x", w * .7, "--end-y", h / 2, "--duration", 0.3)


def i_restart_prefs(udid):
    """Deleting an app's files is not enough on the simulator: its preferences daemon keeps the old
    values in memory, so a "fresh" app could still think the welcome screens were already done."""
    simctl("spawn", udid, "launchctl", "kickstart", "-k", "system/com.apple.cfprefsd.xpc.daemon", check=False)
    time.sleep(1.5)


def i_launch(a):
    st = load_state("ios", a.id)
    simctl("terminate", a.id, a.app, check=False)
    if a.fresh:
        path = simctl("get_app_container", a.id, a.app, "data", check=False)
        if path and os.path.isdir(path):
            for name in os.listdir(path):
                item = os.path.join(path, name)
                if os.path.isdir(item) and not os.path.islink(item):
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    try:
                        os.remove(item)
                    except OSError:
                        pass
        i_restart_prefs(a.id)
    simctl("launch", a.id, a.app, *st.get("launch_args", []))


def i_status(a):
    out = simctl("spawn", a.id, "launchctl", "list", check=False)
    running = any(a.app in line for line in out.splitlines())
    print("running: %s" % ("yes" if running else "NO (not running: it may have crashed or been closed)"))


def i_settings(udid):
    out = axe(udid, "settings", "show", check=False)
    cur = {}
    for line in out.splitlines():
        if line.startswith("Appearance"):
            cur["appearance"] = line.split()[-1]
        elif line.startswith("Text size"):
            cur["text_size"] = line.split(None, 2)[-1].strip()
        elif line.startswith("Increase Contrast"):
            cur["contrast"] = line.split()[-1]
    return cur


def text_size_for(scale):
    table = [(0.9, "small"), (1.05, "large"), (1.2, "extra-large"), (1.4, "extra-extra-large"),
             (1.7, "accessibility-medium"), (2.2, "accessibility-extra-extra-large")]
    for limit, name in table:
        if scale <= limit:
            return name
    return "accessibility-extra-extra-extra-large"


def i_setup(a, persona):
    d = persona.get("device", {})
    st = {"app": a.app_id, "saved": i_settings(a.id), "launch_args": []}
    args = []
    if d.get("theme") in ("dark", "light"):
        args += ["--appearance", d["theme"]]
    if d.get("font_scale") is not None:
        args += ["--text-size", text_size_for(float(d["font_scale"]))]
    if d.get("increase_contrast") is not None:
        args += ["--increase-contrast", "on" if d["increase_contrast"] else "off"]
    if args:
        axe(a.id, "settings", "set", *args)
    loc = persona.get("locale")
    if loc:
        st["launch_args"] = ["-AppleLanguages", "(%s)" % loc, "-AppleLocale", loc.replace("-", "_")]
    geo = persona.get("geo")
    if geo:
        axe(a.id, "settings", "location", "set", "--latitude", geo[0], "--longitude", geo[1], check=False)
        st["location"] = True
    if d.get("network", "normal") != "normal":
        print("note: the iOS Simulator cannot throttle the network; the network profile was NOT applied.")
    save_state("ios", a.id, st)
    print("ios simulator configured for persona: %s" % json.dumps({k: d.get(k) for k in d}, ensure_ascii=False))


def i_reset(a):
    st = load_state("ios", a.id)
    saved = st.get("saved", {})
    args = []
    if saved.get("appearance") in ("light", "dark"):
        args += ["--appearance", saved["appearance"]]
    if saved.get("text_size"):
        args += ["--text-size", saved["text_size"].replace(" ", "-")]
    if saved.get("contrast") in ("on", "off"):
        args += ["--increase-contrast", saved["contrast"]]
    if args:
        axe(a.id, "settings", "set", *args, check=False)
    if st.get("location"):
        simctl("location", a.id, "clear", check=False)
    restore_conditions("ios", a.id, st)
    clear_state("ios", a.id)
    print("ios simulator settings restored")


def i_boot(a):
    simctl("boot", a.name, check=False)
    simctl("bootstatus", a.name, "-b", timeout=240)
    print(a.name)


# ------------------------------------------------------ conditions (criteria)
#
# Things a real phone does to an app that a persona's settings cannot express: the connection drops in the
# middle of a task, a permission is taken away, the system kills the process. Each command changes one thing,
# records it in the state file, and `reset` undoes all of it. Where the iOS Simulator cannot do it the
# command says so and fails, so a tester reports "not possible" instead of guessing.

PERMISSIONS = {
    # name: (Android runtime permissions, iOS `simctl privacy` service or None when the Simulator has none)
    "location": (["android.permission.ACCESS_FINE_LOCATION", "android.permission.ACCESS_COARSE_LOCATION"], "location"),
    "camera": (["android.permission.CAMERA"], None),
    "microphone": (["android.permission.RECORD_AUDIO"], "microphone"),
    "notifications": (["android.permission.POST_NOTIFICATIONS"], None),
    "photos": (["android.permission.READ_MEDIA_IMAGES", "android.permission.READ_EXTERNAL_STORAGE"], "photos"),
    "contacts": (["android.permission.READ_CONTACTS"], "contacts"),
    "calendar": (["android.permission.READ_CALENDAR"], "calendar"),
}


def not_on_ios(what):
    die("not possible on iOS: %s. Report this criterion as not possible on iOS and move on." % what)


def android_network(dev, mode):
    """normal | off (airplane mode) | slow | flaky."""
    if mode == "off":
        adb(dev, "shell", "cmd", "connectivity", "airplane-mode", "enable", check=False)
        adb(dev, "shell", "svc", "wifi", "disable", check=False)
        adb(dev, "shell", "svc", "data", "disable", check=False)
        return
    adb(dev, "shell", "cmd", "connectivity", "airplane-mode", "disable", check=False)
    adb(dev, "shell", "svc", "wifi", "enable", check=False)
    adb(dev, "shell", "svc", "data", "enable", check=False)
    speed, delay = {"normal": ("full", "none"), "slow": ("edge", "umts"), "flaky": ("gsm", "gprs")}[mode]
    adb(dev, "emu", "network", "speed", speed, check=False)
    adb(dev, "emu", "network", "delay", delay, check=False)


def parse_permissions(dump):
    """{permission: granted} from the text of `dumpsys package <app>`."""
    return {m.group(1): m.group(2) == "true"
            for m in re.finditer(r"^\s+([A-Za-z][\w.]*): granted=(true|false)", dump, re.M)}


def remember(platform, dev, **cond):
    st = load_state(platform, dev)
    st.setdefault("conditions", {}).update(cond)
    save_state(platform, dev, st)


def restore_conditions(platform, dev, st):
    """Undo everything the condition commands changed (called by `reset`)."""
    cond = st.get("conditions") or {}
    if platform == "android":
        if cond.get("network"):
            android_network(dev, "normal")
        for perm in cond.get("regrant", []):
            adb(dev, "shell", "pm", "grant", cond.get("app", ""), perm, check=False)
        if "rotation" in cond:
            adb(dev, "shell", "settings", "put", "system", "user_rotation", 0, check=False)
            adb(dev, "shell", "settings", "put", "system", "accelerometer_rotation", cond["rotation"] or 1, check=False)
        if cond.get("battery"):
            adb(dev, "shell", "dumpsys", "battery", "reset", check=False)
        if cond.get("timezone"):
            adb(dev, "shell", "cmd", "alarm", "set-timezone", cond["timezone"], check=False)
    else:
        for service in cond.get("ios_permissions", []):
            simctl("privacy", dev, "reset", service, cond.get("app", ""), check=False)


def cmd_network(a):
    if a.platform == "ios":
        not_on_ios("the Simulator uses this Mac's network and cannot be cut off or slowed")
    android_network(a.id, "normal" if a.mode == "on" else a.mode)
    remember("android", a.id, network=a.mode != "on")
    trace_action("android", a.id, "network", counts=False, mode=a.mode)
    time.sleep(SETTLE)
    print("network: %s" % {"off": "off (airplane mode)", "on": "back to normal"}.get(a.mode, a.mode))


def cmd_permission(a):
    perms, service = PERMISSIONS[a.name]
    if a.platform == "ios":
        if not service:
            not_on_ios("the Simulator can only answer %s at the system prompt (tap Don't Allow there instead)" % a.name)
        simctl("privacy", a.id, a.action, service, a.app)
        st = load_state("ios", a.id)
        known = st.get("conditions", {}).get("ios_permissions", [])
        remember("ios", a.id, app=a.app, ios_permissions=known + ([service] if service not in known else []))
    else:
        known = parse_permissions(adb(a.id, "shell", "dumpsys", "package", a.app, check=False, timeout=30))
        mine = [p for p in perms if p in known]
        if not mine:
            die("%s does not ask for the %s permission, so there is nothing to %s" % (a.app, a.name, a.action))
        regrant = load_state("android", a.id).get("conditions", {}).get("regrant", [])
        for p in mine:
            if a.action == "revoke" and known[p] and p not in regrant:
                regrant.append(p)
            adb(a.id, "shell", "pm", a.action, a.app, p, check=False)
        remember("android", a.id, app=a.app, regrant=regrant)
    trace_action(a.platform, a.id, "permission", counts=False, name=a.name, action=a.action)
    time.sleep(SETTLE)
    print("%s permission %s. The app may have been closed by the system: check, and launch it again if so." %
          (a.name, "taken away" if a.action == "revoke" else "granted"))


def cmd_kill(a):
    if a.platform == "ios":
        simctl("terminate", a.id, a.app, check=False)
    else:
        adb(a.id, "shell", "am", "force-stop", a.app, check=False)
    trace_action(a.platform, a.id, "kill", counts=False, app=a.app)
    print("%s stopped. Launch it again (without --fresh) to see what it kept." % a.app)


def cmd_open_url(a):
    if a.platform == "ios":
        simctl("openurl", a.id, a.url)
    else:
        adb(a.id, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", shlex.quote(a.url))


def cmd_rotate(a):
    if a.platform == "ios":
        not_on_ios("the Simulator cannot be rotated from the command line")
    old = adb(a.id, "shell", "settings", "get", "system", "accelerometer_rotation", check=False).strip()
    cond = load_state("android", a.id).get("conditions", {})
    if "rotation" not in cond:
        remember("android", a.id, rotation=int(old) if old.isdigit() else 1)
    adb(a.id, "shell", "settings", "put", "system", "accelerometer_rotation", 0, check=False)
    adb(a.id, "shell", "settings", "put", "system", "user_rotation", 1 if a.orientation == "landscape" else 0, check=False)
    trace_action("android", a.id, "rotate", counts=False, orientation=a.orientation)
    time.sleep(SETTLE)
    print("rotated to %s" % a.orientation)


def cmd_battery(a):
    if a.platform == "ios":
        not_on_ios("the Simulator has no battery to drain")
    if a.level == "low":
        adb(a.id, "shell", "dumpsys", "battery", "unplug", check=False)
        adb(a.id, "shell", "dumpsys", "battery", "set", "level", 5, check=False)
    else:
        adb(a.id, "shell", "dumpsys", "battery", "reset", check=False)
    remember("android", a.id, battery=a.level == "low")
    trace_action("android", a.id, "battery", counts=False, level=a.level)
    print("battery: %s" % ("5%, not charging" if a.level == "low" else "back to normal"))


def cmd_timezone(a):
    if a.platform == "ios":
        not_on_ios("the Simulator follows this Mac's time zone")
    if not re.fullmatch(r"[A-Za-z_]+(/[A-Za-z_+\-0-9]+)+", a.zone):
        die("time zone must look like Asia/Tokyo")
    cond = load_state("android", a.id).get("conditions", {})
    if not cond.get("timezone"):
        remember("android", a.id, timezone=adb(a.id, "shell", "getprop", "persist.sys.timezone", check=False).strip() or "UTC")
    adb(a.id, "shell", "cmd", "alarm", "set-timezone", a.zone, check=False)
    trace_action("android", a.id, "timezone", counts=False, zone=a.zone)
    print("time zone: %s" % a.zone)


# ----------------------------------------------------------------- dispatching


NOT_AN_ACTION = ("launch",)    # the action budget counts what a person does on the screen, not (re)starts


def with_settle(fn, name=None):
    """Run an action, let the screen settle, and log it to trace.jsonl under `name`."""
    def run(a):
        fn(a)
        if name:
            rec = {"tap": lambda: {"x": a.x, "y": a.y, "long": bool(a.long)},
                   "swipe": lambda: {"x1": a.x1, "y1": a.y1, "x2": a.x2, "y2": a.y2},
                   "scroll": lambda: {"direction": a.direction},
                   "type": lambda: {"text": a.text},
                   "key": lambda: {"name": a.name},
                   "open-url": lambda: {"url": a.url},
                   "launch": lambda: {"app": a.app, "fresh": bool(a.fresh)}}[name]()
            trace_action(a.platform, a.id, name, counts=(name not in NOT_AN_ACTION), **rec)
        time.sleep(SETTLE)
    return run


def cmd_leave(a):
    """Tap X Y, wait --after ms, go back. One call to the phone, because a tester who looks at a
    screenshot in between is seconds too late to leave while a save is still running."""
    if not 0 <= a.after <= 10000:
        die("--after must be between 0 and 10000 milliseconds")
    pause = "%.3f" % (a.after / 1000.0)
    if a.platform == "android":
        back = "input tap %g %g" % tuple(a.back_at) if a.back_at else "input keyevent 4"
        adb(a.id, "shell", "input tap %g %g && sleep %s && %s" % (a.x, a.y, pause, back))
    else:
        if a.back_at:
            back = "tap -x %g -y %g" % tuple(a.back_at)
        else:      # read the screen size first: it is slow, and must not eat into the pause
            w, h = i_size(a.id)
            back = "swipe --start-x 2 --start-y %g --end-x %g --end-y %g --duration 0.3" % (h / 2, w * .7, h / 2)
        steps = ["tap -x %g -y %g" % (a.x, a.y), "sleep " + pause, back]
        axe(a.id, "batch", *[arg for step in steps for arg in ("--step", step)])
    left_at = time.strftime("%H:%M:%S")
    trace_action(a.platform, a.id, "tap", x=a.x, y=a.y, long=False)
    if a.back_at:
        trace_action(a.platform, a.id, "tap", x=a.back_at[0], y=a.back_at[1], long=False, after_ms=a.after)
    else:
        trace_action(a.platform, a.id, "key", name="back", after_ms=a.after)
    time.sleep(SETTLE)
    print("tapped, then went back %d ms later, at %s" % (a.after, left_at))


def load_persona(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception as e:
        die("cannot read persona file %s: %s" % (path, e))


def cmd_setup(a):
    if load_state(a.platform, a.id).get("pending"):
        die("reset the previous interruption before setup")
    p = load_persona(a.persona)
    (a_setup if a.platform == "android" else i_setup)(a, p)
    st = load_state(a.platform, a.id)  # remember where to log, and how many actions this tester gets
    st["trace_dir"] = os.path.dirname(os.path.abspath(a.persona))
    st["budget"] = budget_for(p)
    save_state(a.platform, a.id, st)


def cmd_install(a):
    if not os.path.exists(a.path):
        die("no such file: %s" % a.path)
    if a.platform == "ios":
        simctl("install", a.id, a.path, timeout=180)
    else:
        adb(a.id, "install", "-r", "-t", a.path, timeout=300)
    print("installed %s" % os.path.basename(a.path.rstrip("/")))


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *extra):
        p = sub.add_parser(name)
        p.add_argument("platform", choices=["ios", "android"])
        p.add_argument("id")
        for e in extra:
            e(p)
        p.set_defaults(fn=fn)
        return p

    def positional(*names, **kw):
        return lambda p: [p.add_argument(n, **kw) for n in names]

    def num(*names):
        return lambda p: [p.add_argument(n, type=float if n in ("x", "y", "x1", "y1", "x2", "y2") else int) for n in names]

    p = sub.add_parser("boot")
    p.add_argument("platform", choices=["ios", "android"])
    p.add_argument("name", help="iOS: simulator UDID. Android: AVD name")
    p.add_argument("--port", type=int)
    p.add_argument("--window", action="store_true", help="Android: show the emulator window (default is headless)")
    p.set_defaults(fn=lambda a: (i_boot if a.platform == "ios" else a_boot)(a))

    p = add("shutdown", None)
    p.set_defaults(fn=lambda a: (simctl("shutdown", a.id, check=False) if a.platform == "ios"
                                 else adb(a.id, "emu", "kill", check=False)) or print("shutdown requested"))

    p = add("setup", cmd_setup)
    p.add_argument("--persona", required=True)
    p.add_argument("--app-id")
    add("reset", lambda a: (a_reset if a.platform == "android" else i_reset)(a))
    add("install", cmd_install, positional("path"))
    p = add("launch", with_settle(lambda a: (a_launch if a.platform == "android" else i_launch)(a), "launch"), positional("app"))
    p.add_argument("--fresh", action="store_true", help="wipe the app's data first (new-user state)")
    add("interrupt", interrupt, positional("event", choices=["resume", "ring", "answer", "airplane", "restore"]))
    add("status", lambda a: (a_status if a.platform == "android" else i_status)(a), positional("app"))
    p = add("shot", lambda a: (os.makedirs(a.outdir, exist_ok=True), (a_shot if a.platform == "android" else i_shot)(a)),
            positional("outdir", "nn"))
    p.add_argument("--all", action="store_true")
    p = add("tap", with_settle(lambda a: (a_tap if a.platform == "android" else i_tap)(a), "tap"), num("x", "y"))
    p.add_argument("--long", action="store_true")
    p = add("leave", cmd_leave, num("x", "y"))
    p.add_argument("--after", type=int, default=300, metavar="MS", help="pause between the tap and going back")
    p.add_argument("--back-at", type=float, nargs=2, metavar=("X", "Y"),
                   help="tap this Back, Cancel or Close button instead of the system back")
    p = add("swipe", with_settle(lambda a: (a_swipe if a.platform == "android" else i_swipe)(a), "swipe"), num("x1", "y1", "x2", "y2"))
    p.add_argument("--ms", type=int, default=400)
    add("scroll", with_settle(lambda a: (a_scroll if a.platform == "android" else i_scroll)(a), "scroll"),
        lambda p: p.add_argument("direction", choices=["down", "up", "left", "right"]))
    add("type", with_settle(lambda a: (a_type if a.platform == "android" else i_type)(a), "type"), positional("text"))
    add("key", with_settle(lambda a: (a_key if a.platform == "android" else i_key)(a), "key"),
        lambda p: p.add_argument("name", choices=["back", "home", "enter", "backspace"]))
    add("network", cmd_network, lambda p: p.add_argument("mode", choices=["off", "on", "slow", "flaky"]))
    add("permission", cmd_permission, positional("app"),
        lambda p: p.add_argument("action", choices=["grant", "revoke"]),
        lambda p: p.add_argument("name", choices=sorted(PERMISSIONS)))
    add("kill", cmd_kill, positional("app"))
    add("open-url", with_settle(cmd_open_url, "open-url"), positional("url"))
    add("rotate", cmd_rotate, lambda p: p.add_argument("orientation", choices=["landscape", "portrait"]))
    add("battery", cmd_battery, lambda p: p.add_argument("level", choices=["low", "normal"]))
    add("timezone", cmd_timezone, positional("zone"))
    return ap


def main():
    args = build_parser().parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
