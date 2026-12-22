import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "sync.py")


def put(base, rel, text="", mode=None):
    path = os.path.join(base, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)
    return path


def get(base, rel):
    with open(os.path.join(base, rel)) as f:
        return f.read()


def make_source(base):
    put(base, "skills/persona-fleet/SKILL.md", "fleet v1")
    put(base, "skills/persona-fleet/references/mode-init.md", "init v1")
    put(base, "skills/persona-tester/SKILL.md", "tester v1")
    put(base, "skills/persona-tester/scripts/device.py", "print('hi')", 0o755)
    put(base, "skills/persona-tester/scripts/__pycache__/device.cpython-313.pyc", "junk")
    put(base, "commands/test-init.md", "use the persona-fleet skill, init")
    put(base, "commands/test-personas.md", "use the persona-fleet skill, personas")


def sync(source, *args, cwd=None):
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--source", source] + list(args), capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout, r.stderr


class Sync(unittest.TestCase):
    def setUp(self):
        self._tmp = [tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()]
        self.src, self.proj = (t.name for t in self._tmp)
        make_source(self.src)
        for t in self._tmp:
            self.addCleanup(t.cleanup)

    def wire(self):
        code, out, err = sync(self.src, "--new", self.proj)
        self.assertEqual(code, 0, err)
        return out

    def test_a_project_with_no_copy_is_skipped_unless_asked(self):
        code, out, _ = sync(self.src, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("no copy yet", out)
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude")))

    def test_new_wires_skills_and_commands(self):
        out = self.wire()
        self.assertIn("6 added", out)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v1")
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/references/mode-init.md"), "init v1")
        self.assertEqual(get(self.proj, ".claude/commands/test-init.md"), "use the persona-fleet skill, init")
        self.assertTrue(os.access(os.path.join(self.proj, ".claude/skills/persona-tester/scripts/device.py"), os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude/skills/persona-tester/scripts/__pycache__")))

    def test_a_second_run_changes_nothing(self):
        self.wire()
        code, out, _ = sync(self.src, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("up to date", out)

    def test_changed_added_and_removed_source_files_follow(self):
        self.wire()
        put(self.src, "skills/persona-fleet/SKILL.md", "fleet v2")
        put(self.src, "skills/persona-fleet/references/new.md", "new")
        os.remove(os.path.join(self.src, "skills/persona-fleet/references/mode-init.md"))
        code, out, _ = sync(self.src, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("1 added, 1 updated, 1 removed", out)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v2")
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/references/new.md"), "new")
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude/skills/persona-fleet/references/mode-init.md")))

    def test_a_lost_executable_bit_is_restored(self):
        self.wire()
        dev = os.path.join(self.proj, ".claude/skills/persona-tester/scripts/device.py")
        os.chmod(dev, 0o644)
        self.assertIn("1 updated", sync(self.src, self.proj)[1])
        self.assertTrue(os.access(dev, os.X_OK))

    def test_files_that_are_not_ours_are_left_alone(self):
        self.wire()
        put(self.proj, ".claude/skills/graphify/SKILL.md", "graphify")
        put(self.proj, ".claude/commands/mine.md", "my own command")
        put(self.proj, ".claude/settings.json", "{}")
        put(self.proj, ".persona-testers/app.md", "facts")
        put(self.proj, ".persona-testers/icp.md", "customer")
        put(self.src, "skills/persona-fleet/SKILL.md", "fleet v2")
        sync(self.src, self.proj)
        for rel, text in ((".claude/skills/graphify/SKILL.md", "graphify"), (".claude/commands/mine.md", "my own command"),
                          (".claude/settings.json", "{}"), (".persona-testers/app.md", "facts"),
                          (".persona-testers/icp.md", "customer")):
            self.assertEqual(get(self.proj, rel), text)

    def test_the_retired_test_command_goes_only_if_it_is_ours(self):
        self.wire()
        put(self.proj, ".claude/commands/test.md", "Use the `persona-fleet` skill in **personas** mode")
        self.assertIn("1 removed", sync(self.src, self.proj)[1])
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".claude/commands/test.md")))
        put(self.proj, ".claude/commands/test.md", "Run the unit tests of my app")      # someone's own /test
        self.assertIn("up to date", sync(self.src, self.proj)[1])
        self.assertEqual(get(self.proj, ".claude/commands/test.md"), "Run the unit tests of my app")

    def test_dry_run_lists_changes_and_writes_nothing(self):
        self.wire()
        put(self.src, "skills/persona-fleet/SKILL.md", "fleet v2")
        code, out, _ = sync(self.src, "--dry-run", self.proj)
        self.assertEqual(code, 0)
        self.assertIn("1 updated (not written)", out)
        self.assertIn("~ .claude/skills/persona-fleet/SKILL.md", out)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v1")

    def test_check_exits_1_only_when_a_project_is_behind(self):
        self.wire()
        self.assertEqual(sync(self.src, "--check", self.proj)[0], 0)
        put(self.src, "skills/persona-fleet/SKILL.md", "fleet v2")
        code, out, _ = sync(self.src, "--check", self.proj)
        self.assertEqual(code, 1)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v1")

    def test_with_no_projects_given_it_reads_the_list_file(self):
        self.wire()
        put(self.src, "skills/persona-fleet/SKILL.md", "fleet v2")
        put(self.src, ".sync-projects", "# my apps\n\n%s\n" % self.proj)
        code, out, _ = sync(self.src)
        self.assertEqual(code, 0)
        self.assertIn("1 updated", out)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v2")

    def test_no_projects_at_all_is_a_usage_error(self):
        code, out, err = sync(self.src)
        self.assertEqual(code, 2)
        self.assertIn(".sync-projects", err)

    def test_a_missing_folder_is_reported_and_the_others_still_run(self):
        code, out, _ = sync(self.src, "--new", "/no/such/folder", self.proj)
        self.assertEqual(code, 1)
        self.assertIn("not a folder", out)
        self.assertEqual(get(self.proj, ".claude/skills/persona-fleet/SKILL.md"), "fleet v1")

    def test_it_reminds_you_that_nothing_is_committed(self):
        self.assertIn("not committed", self.wire())


class RealRepo(unittest.TestCase):
    def test_the_real_skills_and_commands_copy_cleanly(self):
        with tempfile.TemporaryDirectory() as proj:
            code, out, err = sync(ROOT, "--new", proj)
            self.assertEqual(code, 0, err)
            for rel in (".claude/skills/persona-fleet/SKILL.md", ".claude/skills/persona-tester/SKILL.md",
                        ".claude/skills/persona-fleet/scripts/init_project.py", ".claude/commands/test-init.md",
                        ".claude/commands/test-personas.md", ".claude/commands/test-devices.md",
                        ".claude/commands/test-feature.md"):
                self.assertTrue(os.path.isfile(os.path.join(proj, rel)), rel)
            self.assertEqual(sync(ROOT, "--check", proj)[0], 0)


if __name__ == "__main__":
    unittest.main()
