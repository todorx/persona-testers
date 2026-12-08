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


if __name__ == "__main__":
    unittest.main()
