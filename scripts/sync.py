#!/usr/bin/env python3
"""Keep the copies of persona-testers inside your projects up to date. Standard library only.

    python3 scripts/sync.py <project> [<project> ...]    update these projects
    python3 scripts/sync.py                              update the projects listed in .sync-projects
    python3 scripts/sync.py --check                      change nothing; exit 1 if any project is behind
    python3 scripts/sync.py --dry-run                    change nothing; list what would change
    python3 scripts/sync.py --new <project>              wire a project that has no copy yet

It mirrors the two skills into <project>/.claude/skills/ and the commands into <project>/.claude/commands/.
Files that are not ours are left alone: other skills, your own commands, and the project's own
`.persona-testers/` folder (app facts, customer profile). It never commits anything.

.sync-projects (in this repo, ignored by git) is one project path per line; blank lines and # comments are fine.
"""
import argparse
import glob
import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = ("persona-fleet", "persona-tester")
RETIRED_COMMANDS = ("test.md",)          # renamed to test-personas.md; only removed if it is ours (mentions the skill)
LIST_FILE = ".sync-projects"


def skipped(name):
    return name in ("__pycache__", ".DS_Store") or name.endswith(".pyc")


def files_under(base):
    """{relative path: absolute path} of every file below base, without caches."""
    found = {}
    for folder, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if not skipped(d)]
        for name in names:
            if not skipped(name):
                path = os.path.join(folder, name)
                found[os.path.relpath(path, base)] = path
    return found


def source_map(source):
    """{destination relative to a project: absolute source file}."""
    mapping = {}
    for skill in SKILLS:
        for rel, path in files_under(os.path.join(source, "skills", skill)).items():
            mapping[os.path.join(".claude", "skills", skill, rel)] = path
    for path in sorted(glob.glob(os.path.join(source, "commands", "*.md"))):
        mapping[os.path.join(".claude", "commands", os.path.basename(path))] = path
    return mapping


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def same(src, dest):
    return read_bytes(src) == read_bytes(dest) and (os.stat(src).st_mode & 0o111) == (os.stat(dest).st_mode & 0o111)


def is_wired(project):
    return os.path.isdir(os.path.join(project, ".claude", "skills", SKILLS[0]))


def plan(project, mapping):
    add, update, remove = [], [], []
    for dest_rel, src in mapping.items():
        dest = os.path.join(project, dest_rel)
        if not os.path.exists(dest):
            add.append(dest_rel)
        elif not same(src, dest):
            update.append(dest_rel)
    for skill in SKILLS:
        base = os.path.join(project, ".claude", "skills", skill)
        for rel in files_under(base) if os.path.isdir(base) else {}:
            dest_rel = os.path.join(".claude", "skills", skill, rel)
            if dest_rel not in mapping:
                remove.append(dest_rel)
    for name in RETIRED_COMMANDS:
        rel = os.path.join(".claude", "commands", name)
        path = os.path.join(project, rel)
        if rel not in mapping and os.path.isfile(path) and b"persona-fleet" in read_bytes(path):
            remove.append(rel)
    return sorted(add), sorted(update), sorted(remove)


def apply(project, mapping, add, update, remove):
    for rel in add + update:
        dest = os.path.join(project, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(mapping[rel], dest)
    for rel in remove:
        os.remove(os.path.join(project, rel))
    for skill in SKILLS:                     # tidy folders that are now empty
        base = os.path.join(project, ".claude", "skills", skill)
        for folder, _, _ in sorted(os.walk(base), reverse=True):
            if os.path.isdir(folder) and not os.listdir(folder) and folder != base:
                os.rmdir(folder)


def listed_projects(list_file):
    projects = []
    try:
        with open(list_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    projects.append(line)
    except OSError:
        pass
    return projects


def summary(add, update, remove):
    parts = [("%d added" % len(add)) if add else "", ("%d updated" % len(update)) if update else "",
             ("%d removed" % len(remove)) if remove else ""]
    return ", ".join(p for p in parts if p) or "up to date"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projects", nargs="*", help="project folders (default: the ones in .sync-projects)")
    ap.add_argument("--new", action="store_true", help="also wire projects that have no copy yet")
    ap.add_argument("--dry-run", action="store_true", help="change nothing, list what would change")
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if any project is behind")
    ap.add_argument("--list", help="a file of project paths (default: .sync-projects in this repo)")
    ap.add_argument("--source", default=HERE, help=argparse.SUPPRESS)
    ap.add_argument("-v", "--verbose", action="store_true", help="list every file that changes")
    a = ap.parse_args(argv)

    projects = a.projects or listed_projects(a.list or os.path.join(a.source, LIST_FILE))
    if not projects:
        print("No projects given. Pass project folders, or list them in %s (one per line)." % LIST_FILE, file=sys.stderr)
        return 2
    mapping = source_map(a.source)
    if not mapping:
        print("Error: %s holds no skills to copy" % a.source, file=sys.stderr)
        return 2
    read_only = a.dry_run or a.check
    behind = failed = False
    for raw in projects:
        project = os.path.abspath(os.path.expanduser(raw))
        name = os.path.basename(project) or project
        if not os.path.isdir(project):
            print("%-20s not a folder: %s" % (name, project))
            failed = True
            continue
        if not is_wired(project) and not a.new:
            print("%-20s no copy yet (add --new to wire it)" % name)
            continue
        add, update, remove = plan(project, mapping)
        changed = bool(add or update or remove)
        behind = behind or changed
        print("%-20s %s%s" % (name, summary(add, update, remove), " (not written)" if changed and read_only else ""))
        if changed and (a.verbose or read_only):
            for sign, items in (("+", add), ("~", update), ("-", remove)):
                for rel in items:
                    print("    %s %s" % (sign, rel))
        if changed and not read_only:
            apply(project, mapping, add, update, remove)
    if behind and not read_only:
        print("Updated files are not committed. Review them with `git status` in each project.")
    return 1 if (a.check and behind) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
