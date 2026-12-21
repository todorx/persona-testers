import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "persona-fleet", "scripts", "make_run.py")


def read(path):
    with open(path) as f:
        return f.read()


def load(path):
    with open(path) as f:
        return json.load(f)


def run(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, text=True)


class Devices(unittest.TestCase):
    def test_standard_set_on_both_platforms(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "open the calendar")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual(out["count"], 12)  # 6 settings x 2 platforms
            ids = {t["id"] for t in out["testers"]}
            self.assertIn("largest-text-ios", ids)
            self.assertIn("tablet-android", ids)
            self.assertEqual(out["skipped"], [])

    def test_persona_files_are_written_and_neutral(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("devices", tmp + "/run", "--task", "open the calendar", "--platforms", "android", "--quick")
            personas = load(tmp + "/run/personas.json")
            self.assertEqual([p["id"] for p in personas], ["baseline", "largest-text", "small-screen", "right-to-left"])
            p = load(tmp + "/run/largest-text/persona.json")
            self.assertEqual(p["kind"], "device")
            self.assertEqual(p["goal"], "open the calendar")
            self.assertEqual(p["device"]["font_scale"], 2.0)
            self.assertTrue(p["device"]["increase_contrast"])
            rtl = load(tmp + "/run/right-to-left/persona.json")
            self.assertEqual(rtl["locale"], "ar-EG")

    def test_network_settings_are_android_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "x", "--full")
            out = json.loads(r.stdout)
            ids = {t["id"] for t in out["testers"]}
            self.assertIn("offline-android", ids)
            self.assertNotIn("offline-ios", ids)
            self.assertEqual(len(out["skipped"]), 2)  # flaky + offline on iOS

    def test_refuses_to_overwrite_a_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run("devices", tmp + "/run", "--task", "x").returncode, 0)
            again = run("devices", tmp + "/run", "--task", "x")
            self.assertEqual(again.returncode, 1)
            self.assertIn("already has a run", again.stderr)

    def test_requires_a_task_and_valid_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertNotEqual(run("devices", tmp + "/a", "--task", "  ").returncode, 0)
            self.assertNotEqual(run("devices", tmp + "/b", "--task", "x", "--platforms", "windows").returncode, 0)


class Feature(unittest.TestCase):
    def test_deep_feature(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("feature", tmp + "/run", "--brief", "edit draft", "--deep")
            self.assertEqual(r.returncode, 0, r.stderr)
            for platform in ("ios", "android"):
                self.assertTrue(load(tmp + "/run/check-" + platform + "/persona.json")["deep"])

    def test_feature_check_one_tester_per_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("feature", tmp + "/run", "--brief", "Add a bookmark in the Bible tab")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout)
            self.assertEqual([t["id"] for t in out["testers"]], ["check-ios", "check-android"])
            p = load(tmp + "/run/check-ios/persona.json")
            self.assertEqual((p["kind"], p["mode"]), ("feature", "feature"))
            self.assertIn("Add a bookmark", p["goal"])

    def test_bug_mode_asks_for_a_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("feature", tmp + "/run", "--brief", "Open Prayers, tap Evening, app crashes", "--bug", "--platforms", "ios")
            p = load(tmp + "/run/check-ios/persona.json")
            self.assertEqual(p["mode"], "bug")
            self.assertIn("not_reproduced", p["goal"])
            self.assertEqual(p["brief"], "Open Prayers, tap Evening, app crashes")

    def test_bug_report_steps_are_numbered_and_kept_as_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("feature", tmp + "/run", "--brief", "Evening prayer crashes", "--bug", "--platforms", "android",
                    "--step", "Open the Prayers tab", "--step", "Tap Evening prayer.", "--expected", "The prayer text opens",
                    "--actual", "The app closes")
            self.assertEqual(r.returncode, 0, r.stderr)
            p = load(tmp + "/run/check-android/persona.json")
            self.assertEqual(p["steps"], [{"n": 1, "do": "Open the Prayers tab"}, {"n": 2, "do": "Tap Evening prayer."}])
            self.assertEqual((p["expected"], p["actual"]), ("The prayer text opens", "The app closes"))
            self.assertIn("1) Open the Prayers tab. 2) Tap Evening prayer.", p["goal"])
            self.assertIn("Expected: The prayer text opens.", p["goal"])
            self.assertIn("Reported instead: The app closes.", p["goal"])
            self.assertTrue(any("missing" in b for b in p["behaviors"]))  # the replay-with-fallback rule

    def test_without_steps_nothing_extra_is_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("feature", tmp + "/run", "--brief", "Crash on start", "--bug", "--platforms", "ios")
            p = load(tmp + "/run/check-ios/persona.json")
            self.assertNotIn("steps", p)
            self.assertNotIn("expected", p)


if __name__ == "__main__":
    unittest.main()
