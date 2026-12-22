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


class Criteria(unittest.TestCase):
    def test_criteria_replace_the_settings_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "save a note", "--criteria", "interruptions")
            self.assertEqual(r.returncode, 0, r.stderr)
            ids = [t["id"] for t in json.loads(r.stdout)["testers"]]
            self.assertEqual(ids, ["criteria-interruptions-ios", "criteria-interruptions-android"])

    def test_quick_or_full_adds_the_settings_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "x", "--platforms", "android", "--criteria", "permissions", "--quick")
            ids = [t["id"] for t in json.loads(r.stdout)["testers"]]
            self.assertEqual(ids, ["baseline", "largest-text", "small-screen", "right-to-left", "criteria-permissions"])

    def test_a_criteria_tester_carries_its_checklist(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("devices", tmp + "/run", "--task", "save a note", "--criteria", "connectivity", "--platforms", "android")
            p = load(tmp + "/run/criteria-connectivity/persona.json")
            self.assertEqual((p["kind"], p["setting"]), ("device", "criteria-connectivity"))
            self.assertEqual([c["id"] for c in p["criteria"]],
                             ["offline-launch", "offline-midtask", "offline-recovery", "slow-and-flaky"])
            for c in p["criteria"]:
                self.assertTrue(c["how"] and c["pass"] and c["label"])
            self.assertEqual(p["criteria_skipped"], [])
            self.assertNotIn("sandbox_payments", p)

    def test_what_the_simulator_cannot_do_is_listed_not_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "x", "--criteria", "connectivity,interruptions")
            out = json.loads(r.stdout)
            ids = [t["id"] for t in out["testers"]]
            self.assertNotIn("criteria-connectivity-ios", ids)          # nothing in it works on iOS
            self.assertTrue(any("connectivity on ios" in s for s in out["skipped"]))
            ios = load(tmp + "/run/criteria-interruptions-ios/persona.json")
            self.assertEqual([c["id"] for c in ios["criteria_skipped"]], ["rotation"])
            self.assertEqual(ios["criteria_skipped"][0]["reason"], "not possible on iOS")
            self.assertNotIn("rotation", [c["id"] for c in ios["criteria"]])

    def test_a_completed_purchase_needs_the_user_to_confirm_test_payments(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("devices", tmp + "/a", "--task", "buy", "--criteria", "purchases", "--platforms", "android")
            p = load(tmp + "/a/criteria-purchases/persona.json")
            self.assertNotIn("purchase-completes", [c["id"] for c in p["criteria"]])
            self.assertIn("purchase-completes", [c["id"] for c in p["criteria_skipped"]])
            self.assertNotIn("sandbox_payments", p)
            self.assertNotIn("test_data", p)
            run("devices", tmp + "/b", "--task", "buy", "--criteria", "purchases", "--platforms", "android", "--sandbox-payments")
            q = load(tmp + "/b/criteria-purchases/persona.json")
            self.assertEqual({"purchase-declined", "purchase-completes"} - {c["id"] for c in q["criteria"]}, set())
            self.assertTrue(q["sandbox_payments"])
            self.assertIn("4242", q["test_data"]["payment"])

    def test_sandbox_payments_never_leak_into_other_bundles(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("devices", tmp + "/run", "--task", "x", "--criteria", "all", "--sandbox-payments", "--platforms", "android")
            for name in os.listdir(tmp + "/run"):
                if name.startswith("criteria-") and name != "criteria-purchases":
                    self.assertNotIn("sandbox_payments", load("%s/run/%s/persona.json" % (tmp, name)))

    def test_all_and_hard_mean_every_bundle(self):
        for word in ("all", "hard"):
            with tempfile.TemporaryDirectory() as tmp:
                r = run("devices", tmp + "/run", "--task", "x", "--criteria", word, "--platforms", "android")
                self.assertEqual(len(json.loads(r.stdout)["testers"]), 5)

    def test_unknown_bundle_is_refused_with_the_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("devices", tmp + "/run", "--task", "x", "--criteria", "connectivty")
            self.assertEqual(r.returncode, 1)
            self.assertIn("connectivity", r.stderr)
            self.assertIn("unknown: connectivty", r.stderr)
            self.assertFalse(os.path.exists(tmp + "/run"))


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
