import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "persona-fleet", "scripts", "merge_reports.py")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f)


class MergeTest(unittest.TestCase):
    def test_launch_verdict_tracks_planned_checks(self):
        with tempfile.TemporaryDirectory() as run:
            planner = os.path.join(os.path.dirname(SCRIPT), "make_run.py")
            subprocess.run([sys.executable, planner, "launch", run, "--platforms", "android",
                            "--journey", "Save draft"], check=True, capture_output=True)
            with open(run + "/personas.json") as f:
                plans = json.load(f)
            self.assertEqual(len(plans), 5)
            self.assertTrue(any("Save draft" in p["checks"] for p in plans))
            self.assertIn("INCOMPLETE", self.run_merge(run)[1])
            for p in plans:
                checks = {k: {"result": "pass", "evidence": "shot 03"} for k in p["checks"]}
                write(run + "/" + p["id"] + "/findings.json", {"checks": checks})
            self.assertIn("PLANNED CHECKS PASSED", self.run_merge(run)[1])
            path = run + "/billing-android/findings.json"
            with open(path) as f:
                data = json.load(f)
            check = data["checks"]["successful purchase and entitlement"]
            for result, evidence, verdict in [
                ("pass", "", "INCOMPLETE"), ("blocked", "no sandbox", "INCOMPLETE"),
                ("fail", "still locked", "HOLD")]:
                check.update(result=result, evidence=evidence)
                write(path, data)
                self.assertIn(verdict, self.run_merge(run)[1])

    def test_interruptions(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ios/findings.json", {"interruptions": [
                {"event": "ring", "checkpoint": "draft", "result": "unsupported", "evidence": "no modem"}]})
            _, report = self.run_merge(run)
            self.assertIn("ring during draft", report)
            self.assertIn("unsupported", report)
            self.assertIn("no modem", report)

    def run_merge(self, run):
        r = subprocess.run([sys.executable, SCRIPT, run], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(run, "SUMMARY.md")) as f:
            return r.stdout, f.read()

    def test_groups_similar_issues_and_ranks_by_severity(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [
                {"id": "ana", "kind": "icp", "device": {"name": "Pixel 8"}},
                {"id": "big", "kind": "stress"},
                {"id": "sam", "kind": "icp"},
            ])
            write(run + "/ana/findings.json", {"score": 7, "goal_reached": True, "issues": [
                {"title": "Sign up button hidden behind keyboard", "severity": "major", "screen": "Sign-up"},
                {"title": "Typo on welcome screen", "severity": "cosmetic", "screen": "Welcome"}]})
            write(run + "/big/findings.json", {"score": 3, "goal_reached": False, "issues": [
                {"title": "Sign-up button is hidden by the keyboard", "severity": "blocker", "screen": "Sign-up"}]})
            write(run + "/sam/findings.json", {"score": 8, "issues": []})
            out, md = self.run_merge(run)
            self.assertIn("3 persona(s), 2 distinct issue(s)", out)
            self.assertLess(md.index("hidden"), md.index("Typo"))  # blocker group first
            self.assertIn("| blocker |", md)  # group takes the highest severity
            self.assertIn("ana, big", md)
            self.assertIn("Pixel 8", md)

    def test_incomplete_persona_is_reported_not_fatal(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "a"}, {"id": "b"}])
            write(run + "/a/findings.json", {"score": 5, "issues": []})
            os.makedirs(run + "/b")
            with open(run + "/b/report.md", "w") as f:
                f.write("crashed early")
            out, md = self.run_merge(run)
            self.assertIn("1 did not finish", out)
            self.assertIn("did not finish:** b", md)

    def test_unknown_severity_and_bad_json(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/a/findings.json", {"issues": [{"title": "Crash on launch", "severity": "critical"}]})
            os.makedirs(run + "/b")
            with open(run + "/b/findings.json", "w") as f:
                f.write("{not json")
            out, md = self.run_merge(run)
            self.assertIn("| blocker |", md)  # "critical" maps to blocker


    def test_device_matrix_section(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [
                {"id": "baseline-ios", "kind": "device", "setting": "baseline", "platform": "ios"},
                {"id": "largest-text-ios", "kind": "device", "setting": "largest-text", "platform": "ios"},
            ])
            write(run + "/baseline-ios/findings.json", {"score": 9, "goal_reached": True, "issues": []})
            write(run + "/largest-text-ios/findings.json", {"score": 4, "goal_reached": False, "issues": [
                {"title": "Save button cut off at largest text", "severity": "major", "screen": "Edit"},
                {"title": "Heading overlaps icon", "severity": "minor", "screen": "Edit"}]})
            out, md = self.run_merge(run)
            self.assertIn("## Device matrix", md)
            self.assertIn("| baseline | ios |", md)
            self.assertIn("| largest-text | ios |  | FAIL | 2 | Save button cut off at largest text |", md)
            self.assertIn("phone settings", md)

    def test_bug_verdict_section(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [
                {"id": "check-ios", "kind": "feature", "platform": "ios"},
                {"id": "check-android", "kind": "feature", "platform": "android"},
            ])
            write(run + "/check-ios/findings.json", {"score": 2, "verdict": "reproduced", "issues": [
                {"title": "App crashes on Evening prayer", "severity": "blocker", "screen": "Prayers", "screens": ["04", "05"]}]})
            write(run + "/check-android/findings.json", {"score": 8, "verdict": "not_reproduced", "issues": []})
            out, md = self.run_merge(run)
            self.assertIn("## Bug reproduction", md)
            self.assertIn("| check-ios | ios | REPRODUCED | App crashes on Evening prayer (screens 04, 05) |", md)
            self.assertIn("| check-android | android | not reproduced |", md)
            self.assertIn("verdict check-ios: REPRODUCED", out)

    def test_bug_replay_shows_step_results(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "check-ios", "kind": "feature", "platform": "ios"}])
            write(run + "/check-ios/findings.json", {"verdict": "unclear", "issues": [], "steps": [
                {"n": 1, "result": "ok"}, {"n": 2, "result": "ok"}, {"n": 3, "result": "missing"}, {"n": 4, "result": "ok"}]})
            out, md = self.run_merge(run)
            self.assertIn("| Tester | Platform | Verdict | Steps | Evidence |", md)
            self.assertIn("3 of 4 steps done; first problem: step 3 (missing)", md)

    def test_cause_splits_bugs_from_friction_and_test_setup_problems(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "ana", "kind": "icp"}, {"id": "big", "kind": "stress"}])
            write(run + "/ana/findings.json", {"issues": [
                {"title": "Free option is hard to find", "severity": "major", "cause": "friction", "screens": ["03"]},
                {"title": "Email field would not take Cyrillic", "severity": "minor", "cause": "environment"},
                {"title": "Pay button does nothing", "severity": "blocker", "cause": "app", "screens": ["05", "06"]}]})
            write(run + "/big/findings.json", {"issues": [
                {"title": "Pay button does nothing when tapped", "severity": "major", "cause": "defect", "screens": ["04"]}]})
            out, md = self.run_merge(run)
            self.assertIn("2 persona(s), 1 distinct issue(s)", out)  # only the bug is counted
            self.assertIn("1 friction note(s) and 1 test-setup problem(s)", md)
            self.assertIn("| blocker | Pay button does nothing | bug | everyone (2) | ana 05,06; big 04 |", md)
            self.assertIn("## Friction for these personas", md)
            self.assertIn("## Probably the test setup, not the app", md)
            self.assertNotIn("[major] Free option", out)  # friction is not in the digest

    def test_missing_cause_is_unclear_and_missing_screens_are_flagged(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/a/findings.json", {"issues": [{"title": "Strange spacing", "severity": "minor"}]})
            out, md = self.run_merge(run)
            self.assertIn("| minor | Strange spacing | unclear | a | none cited |", md)

    def test_debrief_table_and_tally_for_customer_personas_only(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "marija", "kind": "icp"}, {"id": "goran", "kind": "icp"},
                                           {"id": "check-ios", "kind": "feature"}])
            write(run + "/marija/findings.json", {"issues": [], "debrief": {
                "keep": "maybe", "pay": "no", "keep_why": "Useful calendar.", "pay_why": "Wants the free tier first.",
                "most_confusing": "Where the fasting rules are"}})
            write(run + "/goran/findings.json", {"issues": [], "debrief": {"keep": "yes", "pay": "never_seen_a_price"}})
            write(run + "/check-ios/findings.json", {"issues": [], "debrief": {"keep": "no", "pay": "no"}})
            out, md = self.run_merge(run)
            self.assertIn("## Would they keep it? Would they pay?", md)
            self.assertIn("Keep the app: 1 yes, 1 maybe.", md)  # the feature checker has no opinion
            self.assertIn("Pay: 1 no, 1 no price seen.", md)
            self.assertIn("hypotheses to check with real people", md)
            self.assertIn("| marija | maybe | no | Useful calendar. Wants the free tier first. Most confusing: Where the fasting rules are |", md)
            self.assertNotIn("| check-ios | no | no |", md)

    def test_coverage_column_comes_from_coverage_json(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": []})
            write(run + "/ana/coverage.json", {"screens": 7, "actions": 24, "repeat_views": 5})
            write(run + "/sam/findings.json", {"issues": []})
            out, md = self.run_merge(run)
            self.assertIn("| Covered |", md)
            self.assertIn("7 screens / 24 actions (5 repeat views)", md)

    def test_no_coverage_column_without_coverage(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": []})
            out, md = self.run_merge(run)
            self.assertNotIn("Covered", md)


if __name__ == "__main__":
    unittest.main()
