#!/usr/bin/env python3
"""The deterministic half of the one-time project setup (/test-init). Standard library only.

    python3 init_project.py status    [--project DIR]   is this project set up?
    python3 init_project.py detect    [--project DIR]   facts read from the project files
    python3 init_project.py gitignore [--project DIR]   keep run output out of git

A project counts as set up when `.persona-testers/app.md` exists in it. Every command prints one JSON
object. The model reads the README and writes app.md from `detect`; this script only reads files that
state facts (pubspec, Gradle, Xcode, package.json, app.json, l10n files) and never guesses.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

MARKER_DIR = ".persona-testers"
APP_FILE = "app.md"
ICP_FILE = "icp.md"
IGNORE_LINE = "persona-results/"
ROOT_MARKERS = (MARKER_DIR, ".git", "pubspec.yaml", "package.json")


def project_root(start):
    """The folder the project lives in: the nearest parent with a persona-testers folder, git, pubspec or
    package.json. The walk never reaches the home folder: a dotfiles repo there is not this project."""
    here = os.path.abspath(start)
    home = os.path.realpath(os.path.expanduser("~"))
    cur = here
    while True:
        if os.path.realpath(cur) == home:
            return here
        if any(os.path.exists(os.path.join(cur, m)) for m in ROOT_MARKERS):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return here
        cur = parent


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def status(root):
    app = os.path.join(root, MARKER_DIR, APP_FILE)
    return {"project": root, "initialized": os.path.isfile(app), "app_md": app,
            "icp_saved": os.path.isfile(os.path.join(root, MARKER_DIR, ICP_FILE))}


def pubspec_value(text, key):
    m = re.search(r"^%s:\s*(.+?)\s*$" % re.escape(key), text, re.M)
    return m.group(1).strip().strip("\"'") if m else ""


VENDORED = ("/Pods/", "/.symlinks/", "/build/", "/node_modules/", "/DerivedData/", "/Carthage/")


def ios_bundle_id(root):
    """The app's own bundle id: the most common literal id that is not a test, extension or vendored target."""
    counts = {}
    projects = glob.glob(os.path.join(root, "ios", "**", "project.pbxproj"), recursive=True) + \
        glob.glob(os.path.join(root, "*.xcodeproj", "project.pbxproj"))
    for pbx in projects:
        if any(v in pbx for v in VENDORED):
            continue
        for ident in re.findall(r"PRODUCT_BUNDLE_IDENTIFIER\s*=\s*\"?([^\";\s]+)\"?;", read(pbx)):
            if "$(" in ident or "${" in ident or re.search(r"(Tests|UITests)$", ident):
                continue
            counts[ident] = counts.get(ident, 0) + 1
    if not counts:
        return ""
    return sorted(counts, key=lambda i: (-counts[i], len(i), i))[0]


def android_app_id(root):
    for path in glob.glob(os.path.join(root, "android", "app", "build.gradle*")) + \
            glob.glob(os.path.join(root, "app", "build.gradle*")):
        m = re.search(r"applicationId\s*=?\s*[\"']([^\"']+)[\"']", read(path))
        if m:
            return m.group(1)
    for path in glob.glob(os.path.join(root, "android", "app", "src", "main", "AndroidManifest.xml")):
        m = re.search(r"package\s*=\s*\"([^\"]+)\"", read(path))
        if m:
            return m.group(1)
    return ""


def flutter_locales(root):
    """Languages the app ships, from its .arb files (app_mk.arb -> mk)."""
    folder = "lib/l10n"
    cfg = read(os.path.join(root, "l10n.yaml"))
    m = re.search(r"^arb-dir:\s*(\S+)", cfg, re.M)
    if m:
        folder = m.group(1)
    found = []
    for path in sorted(glob.glob(os.path.join(root, folder, "*.arb"))):
        m = re.search(r"_([A-Za-z]{2,3}(?:[_-][A-Za-z]{2,4})?)\.arb$", os.path.basename(path))
        if m:
            found.append(m.group(1))
    return found


def build_entry(root, rel, note):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return None
    return {"path": rel, "built": datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat(), "for": note}


def last_commit(root):
    try:
        out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%cs"], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def detect(root):
    facts = {"project": root, "type": "unknown", "name": "", "description": "", "version": "", "platforms": [],
             "ios_bundle_id": "", "android_application_id": "", "locales": [], "build_commands": [],
             "existing_builds": [], "docs": [d for d in ("README.md", "CLAUDE.md", "AGENTS.md", "STORE_LISTING.md")
                                             if os.path.isfile(os.path.join(root, d))],
             "last_commit": last_commit(root)}
    pub = read(os.path.join(root, "pubspec.yaml"))
    pkg = {}
    try:
        pkg = json.loads(read(os.path.join(root, "package.json")) or "{}")
    except ValueError:
        pass
    app_json = {}
    try:
        app_json = json.loads(read(os.path.join(root, "app.json")) or "{}")
    except ValueError:
        pass
    expo = app_json.get("expo", app_json) if isinstance(app_json, dict) else {}
    deps = {}
    for key in ("dependencies", "devDependencies"):
        if isinstance(pkg.get(key), dict):
            deps.update(pkg[key])

    if "flutter" in pub:
        facts["type"] = "flutter"
        facts.update(name=pubspec_value(pub, "name"), description=pubspec_value(pub, "description"),
                     version=pubspec_value(pub, "version"), locales=flutter_locales(root))
        facts["build_commands"] = ["flutter build ios --simulator --debug", "flutter build apk --debug"]
        for rel, note in (("build/ios/iphonesimulator/Runner.app", "iOS simulator"),
                          ("build/app/outputs/flutter-apk/app-debug.apk", "Android emulator")):
            entry = build_entry(root, rel, note)
            if entry:
                facts["existing_builds"].append(entry)
    elif "expo" in deps or "react-native" in deps:
        facts["type"] = "expo" if "expo" in deps else "react-native"
        facts.update(name=expo.get("name") or pkg.get("name", ""), version=expo.get("version") or pkg.get("version", ""))
    elif glob.glob(os.path.join(root, "*.xcodeproj")) or os.path.isdir(os.path.join(root, "ios")):
        facts["type"] = "native-ios"
    elif glob.glob(os.path.join(root, "app", "build.gradle*")):
        facts["type"] = "native-android"

    facts["ios_bundle_id"] = ios_bundle_id(root) or (expo.get("ios", {}) or {}).get("bundleIdentifier", "")
    facts["android_application_id"] = android_app_id(root) or (expo.get("android", {}) or {}).get("package", "")
    if facts["ios_bundle_id"] or os.path.isdir(os.path.join(root, "ios")):
        facts["platforms"].append("ios")
    if facts["android_application_id"] or os.path.isdir(os.path.join(root, "android")):
        facts["platforms"].append("android")
    facts.update(status(root))
    return facts


def gitignore(root):
    """Add persona-results/ (screenshots can hold private data) to .gitignore, once, only in a git project."""
    path = os.path.join(root, ".gitignore")
    if not (os.path.isdir(os.path.join(root, ".git")) or os.path.isfile(path)):
        return {"project": root, "result": "not a git project"}
    text = read(path)
    if any(line.strip().rstrip("/") == IGNORE_LINE.rstrip("/") for line in text.splitlines()):
        return {"project": root, "result": "already there"}
    with open(path, "a") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        f.write("\n# persona-testers run output (screenshots can contain private data)\n%s\n" % IGNORE_LINE)
    return {"project": root, "result": "added"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("status", "detect", "gitignore"))
    ap.add_argument("--project", default=".")
    a = ap.parse_args()
    if not os.path.isdir(a.project):
        print("Error: %s is not a folder" % a.project, file=sys.stderr)
        sys.exit(1)
    root = project_root(a.project)
    print(json.dumps({"status": status, "detect": detect, "gitignore": gitignore}[a.command](root), indent=2))


if __name__ == "__main__":
    main()
