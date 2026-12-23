import argparse
import contextlib
import importlib.util
import io
import os
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("device", os.path.join(ROOT, "skills", "persona-tester", "scripts", "device.py"))
device = importlib.util.module_from_spec(spec)
spec.loader.exec_module(device)

APP = "com.example.app"
DUMP = """
    requested permissions:
      android.permission.INTERNET
    install permissions:
      android.permission.INTERNET: granted=true
    runtime permissions:
      android.permission.CAMERA: granted=true, flags=[ USER_SET]
      android.permission.ACCESS_FINE_LOCATION: granted=false, flags=[ ]
"""


class Fake:
    """Stands in for adb, simctl and the state file."""

    def __init__(self, state=None, dump=""):
        self.calls, self.state, self.dump = [], dict(state or {}), dump

    def adb(self, dev, *a, **kw):
        self.calls.append("adb " + " ".join(str(x) for x in a))
        if a[:3] == ("shell", "dumpsys", "package"):
            return self.dump
        return ""

    def simctl(self, *a, **kw):
        self.calls.append("simctl " + " ".join(str(x) for x in a))
        return ""

    def run(self, fn, **kw):
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(device, "adb", self.adb))
            stack.enter_context(mock.patch.object(device, "simctl", self.simctl))
            stack.enter_context(mock.patch.object(device, "load_state", lambda p, d: self.state))
            stack.enter_context(mock.patch.object(device, "save_state", lambda p, d, st: self.state.update(st)))
            stack.enter_context(mock.patch.object(device, "trace_action"))
            stack.enter_context(mock.patch.object(device.time, "sleep"))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            fn(argparse.Namespace(**kw))

    def undo(self, platform, dev):
        with mock.patch.object(device, "adb", self.adb), mock.patch.object(device, "simctl", self.simctl):
            device.restore_conditions(platform, dev, self.state)


def refused(fake, fn, **kw):
    """Run a command that must stop with an error; return what it said."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err), unittest.TestCase().assertRaises(SystemExit):
        fake.run(fn, **kw)
    return err.getvalue()


class Network(unittest.TestCase):
    def test_off_is_airplane_mode_and_on_puts_everything_back(self):
        f = Fake()
        f.run(device.cmd_network, platform="android", id="emulator-5554", mode="off")
        self.assertIn("adb shell cmd connectivity airplane-mode enable", f.calls)
        self.assertIn("adb shell svc wifi disable", f.calls)
        self.assertIn("adb shell svc data disable", f.calls)
        self.assertTrue(f.state["conditions"]["network"])
        f.calls.clear()
        f.run(device.cmd_network, platform="android", id="emulator-5554", mode="on")
        self.assertIn("adb shell cmd connectivity airplane-mode disable", f.calls)
        self.assertIn("adb shell svc wifi enable", f.calls)
        self.assertIn("adb emu network speed full", f.calls)

    def test_slow_turns_the_connection_back_on_first(self):
        f = Fake()
        f.run(device.cmd_network, platform="android", id="e", mode="slow")
        self.assertLess(f.calls.index("adb shell svc wifi enable"), f.calls.index("adb emu network speed edge"))

    def test_reset_restores_a_connection_the_tester_left_off(self):
        f = Fake()
        f.run(device.cmd_network, platform="android", id="e", mode="off")
        f.calls.clear()
        f.undo("android", "e")
        self.assertIn("adb shell svc wifi enable", f.calls)
        self.assertIn("adb shell cmd connectivity airplane-mode disable", f.calls)

    def test_ios_cannot_do_it_and_says_so(self):
        f = Fake()
        self.assertIn("not possible on iOS", refused(f, device.cmd_network, platform="ios", id="U", mode="off"))
        self.assertEqual(f.calls, [])


class Leave(unittest.TestCase):
    def leave(self, platform, *extra):
        args = device.build_parser().parse_args(["leave", platform, "e", "100", "200"] + list(extra))
        with mock.patch.object(device, "adb") as adb, mock.patch.object(device, "axe") as axe, \
                mock.patch.object(device, "i_size", return_value=(400, 800)), \
                mock.patch.object(device, "trace_action") as trace, mock.patch.object(device.time, "sleep"), \
                contextlib.redirect_stdout(io.StringIO()):
            args.fn(args)
        return adb, axe, trace

    def test_android_taps_and_goes_back_in_one_call(self):
        adb, _, _ = self.leave("android")
        adb.assert_called_once_with("e", "shell", "input tap 100 200 && sleep 0.300 && input keyevent 4")

    def test_ios_taps_and_swipes_back_in_one_batch(self):
        _, axe, _ = self.leave("ios", "--after", "150")
        axe.assert_called_once_with(
            "e", "batch", "--step", "tap -x 100 -y 200", "--step", "sleep 0.150", "--step",
            "swipe --start-x 2 --start-y 400 --end-x 280 --end-y 400 --duration 0.3")

    def test_a_back_button_can_replace_the_system_back(self):
        adb, _, _ = self.leave("android", "--back-at", "30", "60")
        self.assertTrue(adb.call_args.args[2].endswith("&& input tap 30 60"))
        _, axe, trace = self.leave("ios", "--back-at", "30", "60")
        self.assertEqual(axe.call_args.args[-1], "tap -x 30 -y 60")
        self.assertEqual([c.args[2] for c in trace.call_args_list], ["tap", "tap"])

    def test_both_actions_are_traced_with_the_pause(self):
        _, _, trace = self.leave("android")
        self.assertEqual([c.args[2] for c in trace.call_args_list], ["tap", "key"])
        self.assertEqual(trace.call_args.kwargs, {"name": "back", "after_ms": 300})

    def test_a_senseless_pause_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.leave("android", "--after", "-1")


class Permissions(unittest.TestCase):
    def test_parse_reads_granted_and_denied(self):
        self.assertEqual(device.parse_permissions(DUMP), {
            "android.permission.INTERNET": True, "android.permission.CAMERA": True,
            "android.permission.ACCESS_FINE_LOCATION": False})

    def test_android_revoke_remembers_what_was_granted_and_reset_gives_it_back(self):
        f = Fake(dump=DUMP)
        f.run(device.cmd_permission, platform="android", id="e", app=APP, action="revoke", name="camera")
        self.assertIn("adb shell pm revoke %s android.permission.CAMERA" % APP, f.calls)
        self.assertEqual(f.state["conditions"]["regrant"], ["android.permission.CAMERA"])
        f.calls.clear()
        f.undo("android", "e")
        self.assertIn("adb shell pm grant %s android.permission.CAMERA" % APP, f.calls)

    def test_a_permission_that_was_never_granted_is_not_granted_by_reset(self):
        f = Fake(dump=DUMP)
        f.run(device.cmd_permission, platform="android", id="e", app=APP, action="revoke", name="location")
        self.assertEqual(f.state["conditions"]["regrant"], [])
        f.calls.clear()
        f.undo("android", "e")
        self.assertFalse(any(" pm grant " in c for c in f.calls))

    def test_an_app_that_never_asks_for_it_is_an_error_not_a_pass(self):
        f = Fake(dump=DUMP)
        said = refused(f, device.cmd_permission, platform="android", id="e", app=APP, action="revoke", name="contacts")
        self.assertIn("does not ask for the contacts permission", said)

    def test_ios_location_uses_simctl_privacy_and_reset_clears_it(self):
        f = Fake()
        f.run(device.cmd_permission, platform="ios", id="U", app=APP, action="revoke", name="location")
        self.assertEqual(f.calls, ["simctl privacy U revoke location %s" % APP])
        f.calls.clear()
        f.undo("ios", "U")
        self.assertEqual(f.calls, ["simctl privacy U reset location %s" % APP])

    def test_ios_camera_and_notifications_point_to_the_system_prompt(self):
        for name in ("camera", "notifications"):
            said = refused(Fake(), device.cmd_permission, platform="ios", id="U", app=APP, action="revoke", name=name)
            self.assertIn("system prompt", said)
            self.assertIn("not possible on iOS", said)


class Other(unittest.TestCase):
    def test_kill_stops_the_process_on_both_platforms(self):
        a, i = Fake(), Fake()
        a.run(device.cmd_kill, platform="android", id="e", app=APP)
        i.run(device.cmd_kill, platform="ios", id="U", app=APP)
        self.assertEqual(a.calls, ["adb shell am force-stop %s" % APP])
        self.assertEqual(i.calls, ["simctl terminate U %s" % APP])

    def test_open_url_goes_through_the_platforms_own_door(self):
        a, i = Fake(), Fake()
        a.run(device.cmd_open_url, platform="android", id="e", url="myapp://item/1")
        i.run(device.cmd_open_url, platform="ios", id="U", url="myapp://item/1")
        self.assertTrue(a.calls[0].startswith("adb shell am start -a android.intent.action.VIEW -d"))
        self.assertEqual(i.calls, ["simctl openurl U myapp://item/1"])

    def test_rotate_battery_and_timezone_are_android_only(self):
        for fn, kw in ((device.cmd_rotate, {"orientation": "landscape"}), (device.cmd_battery, {"level": "low"}),
                       (device.cmd_timezone, {"zone": "Asia/Tokyo"})):
            self.assertIn("not possible on iOS", refused(Fake(), fn, platform="ios", id="U", **kw))

    def test_reset_undoes_rotation_battery_and_timezone(self):
        f = Fake()
        f.run(device.cmd_rotate, platform="android", id="e", orientation="landscape")
        f.run(device.cmd_battery, platform="android", id="e", level="low")
        f.run(device.cmd_timezone, platform="android", id="e", zone="Pacific/Kiritimati")
        f.calls.clear()
        f.undo("android", "e")
        self.assertIn("adb shell settings put system user_rotation 0", f.calls)
        self.assertIn("adb shell dumpsys battery reset", f.calls)
        back = [c for c in f.calls if c.startswith("adb shell cmd alarm set-timezone")]
        self.assertEqual(len(back), 1)
        self.assertNotIn("Kiritimati", back[0])      # the zone the phone had before, not the test one

    def test_a_bad_time_zone_is_refused(self):
        f = Fake()
        refused(f, device.cmd_timezone, platform="android", id="e", zone="tomorrow; rm -rf /")
        self.assertEqual(f.calls, [])

    def test_a_checklist_gets_a_budget_that_grows_with_it(self):
        self.assertEqual(device.budget_for({"kind": "device"}), 20)
        self.assertEqual(device.budget_for({"kind": "device", "criteria": [{}] * 4}), 6 + 8 * 4)
        self.assertEqual(device.budget_for({"kind": "feature"}), 25)

    def test_the_new_commands_are_in_the_parser(self):
        parser = device.build_parser()
        for argv in (["network", "android", "e", "off"], ["permission", "ios", "U", APP, "revoke", "location"],
                     ["kill", "ios", "U", APP], ["open-url", "android", "e", "myapp://x"],
                     ["rotate", "android", "e", "landscape"], ["battery", "android", "e", "low"],
                     ["timezone", "android", "e", "Asia/Tokyo"]):
            self.assertTrue(callable(parser.parse_args(argv).fn), argv)


if __name__ == "__main__":
    unittest.main()
