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


    def test_criteria_table_shows_each_check_per_platform(self):
        crit = lambda i, **kw: dict({"id": i, "bundle": "connectivity", "label": i.replace("-", " ").title(), "how": "h", "pass": "p"}, **kw)
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [
                {"id": "criteria-connectivity-android", "kind": "device", "setting": "criteria-connectivity", "platform": "android",
                 "criteria": [crit("offline-midtask"), crit("offline-recovery"), crit("offline-launch")], "criteria_skipped": []},
                {"id": "criteria-interruptions-ios", "kind": "device", "setting": "criteria-interruptions", "platform": "ios",
                 "criteria": [crit("process-death", bundle="interruptions")],
                 "criteria_skipped": [crit("rotation", bundle="interruptions", reason="not possible on iOS")]},
                {"id": "baseline", "kind": "device", "setting": "baseline", "platform": "android"},
            ])
            write(run + "/criteria-connectivity-android/findings.json", {"goal_reached": True, "criteria": [
                {"id": "offline-midtask", "result": "fail", "screen": "07", "note": "spins forever"},
                {"id": "offline-recovery", "result": "pass"}], "issues": [
                {"title": "Save spins forever with no connection", "severity": "major", "cause": "defect", "screens": ["07"]}]})
            write(run + "/criteria-interruptions-ios/findings.json", {"goal_reached": True, "criteria": [
                {"id": "process-death", "result": "pass"}], "issues": []})
            write(run + "/baseline/findings.json", {"goal_reached": True, "issues": []})
            out, md = self.run_merge(run)
            self.assertIn("## Criteria", md)
            self.assertIn("1 of 3 checks failed.", md)
            self.assertIn("| Criterion | Bundle | iOS | Android |", md)
            self.assertIn("| Offline Midtask | connectivity |  | FAIL (shot 07) |", md)
            self.assertIn("| Offline Recovery | connectivity |  | pass |", md)
            self.assertIn("| Offline Launch | connectivity |  | not tested |", md)       # never reported = not tested
            self.assertIn("| Process Death | interruptions | pass |  |", md)
            self.assertIn("| Rotation | interruptions | n/a: not possible on iOS |  |", md)
            matrix = md[md.index("## Device matrix"):md.index("## Criteria")]
            self.assertIn("baseline", matrix)
            self.assertNotIn("criteria-", matrix)                                        # the settings table stays about settings

    def test_a_criteria_tester_that_did_not_finish_is_not_shown_as_passing(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "criteria-purchases", "kind": "device", "platform": "android",
                "criteria": [{"id": "paywall-clear", "bundle": "purchases", "label": "Paywall clear"}], "criteria_skipped": []}])
            os.makedirs(run + "/criteria-purchases")
            out, md = self.run_merge(run)
            self.assertNotIn("| pass |", md)
            self.assertIn("did not finish:** criteria-purchases", md)

    def test_generated_report_lists_the_criteria(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "c", "kind": "device", "platform": "android",
                "criteria": [{"id": "rotation", "bundle": "interruptions", "label": "Rotation"}], "criteria_skipped": []}])
            write(run + "/c/findings.json", {"goal_reached": True, "criteria": [
                {"id": "rotation", "result": "fail", "screen": "04", "note": "Form is emptied"}], "issues": []})
            self.run_merge(run)
            with open(run + "/c/report.md") as f:
                report = f.read()
            self.assertIn("## Criteria", report)
            self.assertIn("- rotation: FAIL (shot 04). Form is emptied", report)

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
            self.assertIn("| blocker | Pay button does nothing (also reported as: Pay button does nothing when tapped) | bug | everyone (2) | ana 05,06; big 04 |", md)
            self.assertIn("## Friction for these personas", md)
            self.assertIn("## Probably the test setup, not the app", md)
            self.assertNotIn("[major] Free option", out)  # friction is not in the digest

    def merged_pair(self, first, second):
        with tempfile.TemporaryDirectory() as run:
            for pid, extra in (("ana", first), ("big", second)):
                issue = dict({"title": "Sign up button hidden behind keyboard", "severity": "major", "screen": "Sign-up"}, **extra)
                write(run + "/" + pid + "/findings.json", {"score": 5, "issues": [issue]})
            return self.run_merge(run)

    def test_a_merged_issue_keeps_each_testers_reason_and_flags_disagreement(self):
        out, md = self.merged_pair({"cause": "defect", "detail": "The button | stays under the keyboard"},
                                   {"cause": "friction", "detail": "Did not think of closing the keyboard"})
        self.assertIn("1 distinct issue(s)", out)
        self.assertIn("mixed reasons", out)
        self.assertIn("| bug (**mixed reasons**) |", md)
        self.assertIn("- ana (bug): The button / stays under the keyboard", md)
        self.assertIn("- big (friction): Did not think of closing the keyboard", md)

    def test_same_cause_keeps_reasons_without_a_flag(self):
        out, md = self.merged_pair({"cause": "defect", "detail": "Under the keyboard"}, {"cause": "defect"})
        self.assertNotIn("mixed reasons", out)
        self.assertIn("| bug |", md)
        self.assertIn("- ana (bug): Under the keyboard", md)
        self.assertIn("- big (bug): Sign up button hidden behind keyboard", md)     # no detail: its own title

    def test_an_unclear_cause_is_not_a_disagreement(self):
        out, _ = self.merged_pair({"cause": "defect"}, {})
        self.assertNotIn("mixed reasons", out)

    def test_an_issue_only_one_tester_reported_has_no_merged_section(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": [{"title": "Typo on welcome", "cause": "defect"}]})
            self.assertNotIn("Merged issues", self.run_merge(run)[1])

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

    def test_a_missing_report_is_made_from_the_findings(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/personas.json", [{"id": "ana", "kind": "icp", "name": "Ana", "device": {"name": "Pixel 8"}}])
            write(run + "/ana/findings.json", {
                "score": 6, "goal_reached": False, "device": "Pixel 8, 200% text",
                "issues": [
                    {"title": "Price is cut off", "severity": "major", "cause": "defect", "screen": "Pricing",
                     "screens": ["03", "09"], "detail": "The price shows as 4.9 instead of 4.99.", "repro": "Open Pricing"},
                    {"title": "Could not find the free plan", "severity": "minor", "cause": "friction"},
                    {"title": "Keyboard would not open", "severity": "minor", "cause": "environment"}],
                "debrief": {"keep": "maybe", "pay": "no", "keep_why": "Useful.", "most_confusing": "Plans"},
                "not_covered": ["Settings tab"]})
            with open(run + "/ana/03.png", "wb") as f:
                f.write(b"x")
            out, md = self.run_merge(run)
            self.assertIn("made report.md from findings.json for: ana", out)
            self.assertIn("[report](ana/report.md)", md)
            with open(run + "/ana/report.md") as f:
                report = f.read()
            self.assertIn("# ana (Ana)", report)
            self.assertIn("### [major] Price is cut off", report)
            self.assertIn("[03](03.png), 09", report)          # only screenshots that exist become links
            self.assertIn("What happened: The price shows as 4.9 instead of 4.99.", report)
            self.assertLess(report.index("Price is cut off"), report.index("Could not find the free plan"))
            self.assertIn("## Friction (check with real people)", report)
            self.assertIn("## Probably the test setup, not the app", report)
            self.assertIn("Keep the app: maybe. Useful.", report)
            self.assertIn("- Settings tab", report)

    def test_a_report_the_tester_wrote_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": []})
            with open(run + "/ana/report.md", "w") as f:
                f.write("# My own report\n")
            out, md = self.run_merge(run)
            self.assertNotIn("made report.md", out)
            with open(run + "/ana/report.md") as f:
                self.assertEqual(f.read(), "# My own report\n")

    def test_a_generated_report_is_refreshed_when_the_findings_change(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": [{"title": "First problem"}]})
            self.run_merge(run)
            write(run + "/ana/findings.json", {"issues": [{"title": "Second problem"}]})
            self.run_merge(run)
            with open(run + "/ana/report.md") as f:
                report = f.read()
            self.assertIn("Second problem", report)
            self.assertNotIn("First problem", report)

    def test_a_run_with_no_issues_still_gets_a_report(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"score": 9, "goal_reached": True, "issues": []})
            self.run_merge(run)
            with open(run + "/ana/report.md") as f:
                report = f.read()
            self.assertIn("No issues reported.", report)
            self.assertIn("The tester did not list anything it left out.", report)

    def groups_of(self, *titled):
        """Run the grouping on (persona, title[, screen]) tuples and return the titles of each group."""
        from importlib import util
        spec = util.spec_from_file_location("merge_reports", SCRIPT)
        mod = util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        results = {}
        for t in titled:
            issue = {"title": t[1], "severity": "major"}
            if len(t) > 2:
                issue["screen"] = t[2]
            results.setdefault(t[0], {"issues": []})["issues"].append(issue)
        return [g["titles"] for g in mod.group_issues(results, {})]

    def test_the_same_problem_worded_differently_is_one_issue(self):
        groups = self.groups_of(
            ("ana", "Checkout button is cut off at the bottom edge"),
            ("big", "Checkout button clipped by the bottom of the screen"),
            ("sam", "Pricing card: the price is clipped at the right edge"),
            ("kim", "Price text cut off on the pricing card"))
        self.assertEqual(sorted(len(g) for g in groups), [2, 2])

    def test_stemming_and_synonyms_work_in_any_alphabet(self):
        groups = self.groups_of(
            ("ana", "Крупните наслови се кршат на средина од зборот"),
            ("big", "Насловот се крши на средина од зборот на картичката"))
        self.assertEqual(len(groups), 1)

    def test_different_problems_that_share_one_word_stay_apart(self):
        groups = self.groups_of(
            ("ana", "Typo on welcome screen"), ("ana", "Crash on welcome screen"),
            ("big", "Crash on launch"), ("big", "Crash on login"),
            ("sam", "Dark mode chart labels unreadable"), ("sam", "Settings screen is empty"))
        self.assertEqual(len(groups), 6)

    def test_a_chain_of_loosely_related_titles_does_not_become_one_issue(self):
        # the first two are alike and the second two are alike, but the first and last share nothing:
        # judging against the whole group (not just its closest member) keeps the last one apart
        groups = self.groups_of(
            ("p1", "Onboarding logo overlaps heading text"),
            ("p2", "Heading text overlaps cross logo bell icon"),
            ("p3", "Cross logo bell icon disc hidden behind keyboard on payment form"))
        self.assertEqual(sorted(len(g) for g in groups), [1, 2])

    def test_a_merged_issue_shows_how_the_others_worded_it(self):
        with tempfile.TemporaryDirectory() as run:
            write(run + "/ana/findings.json", {"issues": [{"title": "Checkout button is cut off at the bottom edge", "severity": "major"}]})
            write(run + "/big/findings.json", {"issues": [{"title": "Checkout button clipped by the bottom of the screen", "severity": "minor"}]})
            out, md = self.run_merge(run)
            self.assertIn("1 distinct issue(s)", out)
            self.assertIn("(also reported as: Checkout button clipped by the bottom of the screen)", md)

    def test_the_same_screen_name_makes_a_close_match_easier(self):
        a = "Receipt total wrong rounding discount coupon applied"
        b = "Receipt total wrong currency symbol missing tax line"      # alike, but only just
        self.assertEqual(len(self.groups_of(("ana", a, "Receipt"), ("big", b, "Receipt"))), 1)
        self.assertEqual(len(self.groups_of(("ana", a, "Receipt"), ("big", b, "Cart"))), 2)
        self.assertEqual(len(self.groups_of(("ana", a), ("big", b))), 2)


if __name__ == "__main__":
    unittest.main()
