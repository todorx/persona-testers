import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTER = os.path.join(ROOT, "skills", "persona-tester", "scripts")


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TESTER, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


device = load("device")
to_maestro = load("to_maestro")


def el(kind, label, x=100, y=100, w=200, h=60):
    return {"kind": kind, "label": label, "x": x, "y": y, "w": w, "h": h, "note": ""}


WELCOME = [el("text", "Welcome to Orth", y=100), el("button", "Get started", y=600), el("button", "Log in", y=700)]
SIGNUP = [el("text", "Create account", y=100), el("field", "Email", y=300), el("button", "Sign up", y=600)]


class ScreenMatching(unittest.TestCase):
    def test_digits_do_not_make_a_screen_new(self):
        a = device.screen_signature(WELCOME + [el("text", "Today 12:41", y=40)])
        b = device.screen_signature(WELCOME + [el("text", "Today 12:42", y=40)])
        self.assertTrue(device.same_screen(a, b))

    def test_different_screens_differ_and_empty_never_matches(self):
        self.assertFalse(device.same_screen(device.screen_signature(WELCOME), device.screen_signature(SIGNUP)))
        self.assertFalse(device.same_screen([], []))

    def test_register_counts_visits(self):
        st = {}
        self.assertEqual(device.register_screen(st, "01", device.screen_signature(WELCOME)), (1, 1, "01"))
        self.assertEqual(device.register_screen(st, "02", device.screen_signature(SIGNUP)), (2, 1, "02"))
        self.assertEqual(device.register_screen(st, "03", device.screen_signature(WELCOME)), (1, 2, "01"))

    def test_hint_warns_about_circles_and_budget(self):
        self.assertIn("new screen (#3)", device.coverage_hint(3, 1, "05", 4, 30))
        self.assertIn("seen before (first in shot 01, visit 3)", device.coverage_hint(1, 3, "01", 4, 30))
        self.assertIn("3 action(s) left", device.coverage_hint(2, 1, "09", 27, 30))
        self.assertIn("budget reached", device.coverage_hint(2, 1, "09", 30, 30))

    def test_element_at_prefers_the_control_over_text_under_it(self):
        elems = [el("text", "Get started", x=300, y=600), el("button", "Get started", x=300, y=600, w=400, h=100)]
        self.assertEqual(device.element_at(elems, 310, 610)["kind"], "button")
        self.assertIsNone(device.element_at(elems, 5, 5))


class Tracing(unittest.TestCase):
    def event(self, name, platform="android", dev="emulator-5554"):
        args = device.build_parser().parse_args(["interrupt", platform, dev, name])
        with mock.patch.object(device, "SETTLE", 0):
            args.fn(args)

    def test_call_and_restore(self):
        device.save_state("android", "emulator-5554", {"trace_dir": self.out, "app": "demo"})
        with mock.patch.object(device, "adb", side_effect=[
                "OK", "OK", "OK", "inbound 5550100 active\nOK", "OK", "OK"]) as adb:
            for name in ["ring", "answer", "restore"]:
                self.event(name)
        self.assertEqual([c.args[3] for c in adb.call_args_list],
                         ["list", "call", "accept", "list", "cancel", "list"])
        self.assertEqual([r["event"] for r in self.trace()], ["ring", "answer", "restore"])
        self.assertNotIn("pending", device.load_state("android", "emulator-5554"))

    def test_reset_after_airplane_timeout(self):
        dev = "emulator-5554"
        device.save_state("android", dev, {"trace_dir": self.out, "app": "demo"})
        with mock.patch.object(device, "adb", side_effect=["disabled", SystemExit(1)]):
            with self.assertRaises(SystemExit):
                self.event("airplane")
        self.assertEqual(device.load_state("android", dev)["pending"], "airplane")
        with mock.patch.object(device, "adb", side_effect=["", "disabled", ""]) as adb:
            device.a_reset(mock.Mock(id=dev))
            adb.assert_any_call(dev, "shell", "cmd", "connectivity", "airplane-mode", "disable")
        self.assertEqual(device.load_state("android", dev), {})

    def test_unsupported_events_never_reach_device(self):
        with mock.patch.object(device, "adb") as adb, mock.patch.object(device, "simctl") as sim:
            for platform in ["ios", "android"]:
                device.save_state(platform, "serial", {"trace_dir": self.out, "app": "demo"})
                for event in ["ring", "airplane"]:
                    with self.assertRaises(SystemExit), mock.patch.object(sys, "stderr"):
                        self.event(event, platform, "serial")
            adb.assert_not_called()
            sim.assert_not_called()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(device.tempfile, "tempdir", os.path.join(self.tmp.name, "state"))
        os.makedirs(os.path.join(self.tmp.name, "state"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.out = os.path.join(self.tmp.name, "run", "ana")
        os.makedirs(self.out)
        device.save_state("android", "emu-1", {"trace_dir": self.out, "budget": 20})

    def trace(self):
        with open(os.path.join(self.out, "trace.jsonl")) as f:
            return [json.loads(line) for line in f]

    def test_taps_are_logged_with_the_label_under_the_finger(self):
        device.note_shot("android", "emu-1", self.out, "01", WELCOME, (1000, 2000))
        device.trace_action("android", "emu-1", "tap", x=100, y=605, long=False)
        device.note_shot("android", "emu-1", self.out, "02", SIGNUP, (1000, 2000))
        device.trace_action("android", "emu-1", "type", text="ana+test@example.com")
        rows = self.trace()
        self.assertEqual([r["action"] for r in rows], ["tap", "type"])
        self.assertEqual(rows[0]["label"], "Get started")
        self.assertEqual(rows[0]["screen"], "01")
        self.assertEqual(rows[0]["at"], "10%,30%")
        self.assertEqual(rows[1]["screen"], "02")
        self.assertEqual([r["step"] for r in rows], [1, 2])

    def test_launch_is_logged_but_not_counted(self):
        device.trace_action("android", "emu-1", "launch", counts=False, app="com.x", fresh=True)
        device.trace_action("android", "emu-1", "key", name="back")
        self.assertEqual([r["step"] for r in self.trace()], [0, 1])

    def test_nothing_is_logged_before_setup(self):
        device.clear_state("android", "emu-1")
        device.trace_action("android", "emu-1", "tap", x=1, y=1)
        self.assertFalse(os.path.exists(os.path.join(self.out, "trace.jsonl")))

    def test_coverage_json_counts_screens_and_repeat_views(self):
        for nn, elems in (("01", WELCOME), ("02", SIGNUP), ("03", WELCOME)):
            line = device.note_shot("android", "emu-1", self.out, nn, elems, (1000, 2000))
        self.assertIn("seen before", line)
        with open(os.path.join(self.out, "coverage.json")) as f:
            cov = json.load(f)
        self.assertEqual((cov["screens"], cov["screenshots"], cov["repeat_views"]), (2, 3, 1))
        self.assertEqual(cov["list"][0]["title"], "Welcome to Orth")

    def test_a_shot_without_elements_gives_no_hint(self):
        self.assertEqual(device.note_shot("android", "emu-1", self.out, "01", [], (1, 1)), "")


TRACE = [
    {"action": "launch", "app": "com.example.app", "fresh": True, "screen": "00", "platform": "android"},
    {"action": "tap", "label": "Get started", "screen": "01", "platform": "android"},
    {"action": "tap", "label": "", "at": "42%,17%", "screen": "02", "platform": "android"},
    {"action": "type", "text": "it's me", "screen": "03", "platform": "android"},
    {"action": "scroll", "direction": "down", "screen": "03", "platform": "android"},
    {"action": "key", "name": "back", "screen": "04", "platform": "android"},
    {"action": "tap", "label": "Pay (now)", "screen": "05", "platform": "android"},
]


class MaestroFlow(unittest.TestCase):
    def test_full_flow_uses_labels_points_and_quotes(self):
        yaml = to_maestro.build_flow(TRACE)
        self.assertIn("appId: 'com.example.app'\n---", yaml)
        self.assertIn("- launchApp:\n    clearState: true", yaml)
        self.assertIn("- tapOn: 'Get started'", yaml)
        self.assertIn("- tapOn:\n    point: '42%,17%'", yaml)
        self.assertIn("- inputText: 'it''s me'", yaml)
        self.assertIn("- scroll", yaml)
        self.assertIn("- back", yaml)
        self.assertIn("- tapOn: 'Pay \\(now\\)'", yaml)  # regex characters are escaped

    def test_to_screen_stops_before_the_screen_where_the_bug_was_seen(self):
        yaml = to_maestro.build_flow(TRACE, to_screen=4, expect="Order total")
        self.assertIn("inputText", yaml)
        self.assertNotIn("- back", yaml)
        self.assertIn("- assertVisible: 'Order total'", yaml)

    def test_without_expect_it_leaves_a_todo(self):
        self.assertIn("TODO: assert", to_maestro.build_flow(TRACE, to_screen=3))

    def test_ios_back_is_an_edge_swipe_and_keys_map(self):
        steps = [{"action": "launch", "app": "a.b", "screen": "00"},
                 {"action": "key", "name": "back", "platform": "ios", "screen": "01"},
                 {"action": "key", "name": "enter", "screen": "02"}]
        yaml = to_maestro.build_flow(steps)
        self.assertIn("start: '1%,50%'", yaml)
        self.assertIn("- pressKey: enter", yaml)

    def test_launch_is_added_when_missing(self):
        yaml = to_maestro.build_flow([{"action": "tap", "label": "OK", "screen": "01"}], app_id="a.b")
        self.assertIn("- launchApp\n- tapOn: 'OK'", yaml)


class MaestroCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(TESTER, "to_maestro.py")] + list(args),
                              capture_output=True, text=True)

    def make(self, tmp, issues):
        with open(os.path.join(tmp, "trace.jsonl"), "w") as f:
            f.write("\n".join(json.dumps(s) for s in TRACE) + "\n")
        with open(os.path.join(tmp, "findings.json"), "w") as f:
            json.dump({"issues": issues}, f)

    def test_issues_mode_writes_one_flow_per_defect_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [
                {"title": "Pay button does nothing", "severity": "blocker", "screens": ["05", "06"], "cause": "defect"},
                {"title": "Got lost on the settings page", "severity": "minor", "screens": ["03"], "cause": "friction"},
                {"title": "Keyboard would not open", "severity": "minor", "screens": ["02"], "cause": "environment"},
                {"title": "No screenshot cited", "severity": "minor"},
            ])
            r = self.run_cli(tmp, "--issues")
            self.assertEqual(r.returncode, 0, r.stderr)
            files = sorted(os.listdir(os.path.join(tmp, "flows")))
            self.assertEqual(files, ["full-path.yaml", "issue-1-pay-button-does-nothing.yaml"])
            with open(os.path.join(tmp, "flows", files[1])) as f:
                text = f.read()
            self.assertIn("# Issue: Pay button does nothing (blocker)", text)
            self.assertIn("- back", text)             # step on screen 04 is before screen 05
            self.assertNotIn("Pay \\(now\\)", text)  # the tap on screen 05 is not part of the path to it

    def test_missing_trace_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.run_cli(tmp)
            self.assertEqual(r.returncode, 1)
            self.assertIn("no trace.jsonl", r.stderr)


class LeaveFlow(unittest.TestCase):
    def test_the_flow_warns_that_the_timing_is_not_replayed(self):
        steps = [{"action": "launch", "app": "demo"}, {"action": "tap", "label": "Save"},
                 {"action": "key", "name": "back", "platform": "android", "after_ms": 300}]
        flow = to_maestro.build_flow(steps)
        self.assertIn("- tapOn: 'Save'\n# TIMING: the tester left 300 ms after", flow)
        self.assertTrue(flow.endswith("- back\n"))


if __name__ == "__main__":
    unittest.main()
