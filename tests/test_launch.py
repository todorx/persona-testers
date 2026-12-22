import argparse
import contextlib
import importlib.util
import io
import os
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("device", os.path.join(ROOT, "skills", "persona-tester", "scripts", "device.py"))
device = importlib.util.module_from_spec(spec)
spec.loader.exec_module(device)


def args(fresh=True):
    return argparse.Namespace(id="DEV-1", app="com.example.app", fresh=fresh)


class IosFreshStart(unittest.TestCase):
    def run_launch(self, fresh):
        calls = []
        with tempfile.TemporaryDirectory() as container:
            with open(os.path.join(container, "prefs.plist"), "w") as f:
                f.write("onboarded")

            def fake_simctl(*a, **kw):
                calls.append(a[0] if a[0] != "spawn" else "spawn " + " ".join(a[2:5]))
                return container if a[0] == "get_app_container" else ""

            with mock.patch.object(device, "simctl", fake_simctl), mock.patch.object(device.time, "sleep"), \
                    mock.patch.object(device, "load_state", return_value={}):
                device.i_launch(args(fresh))
            left = os.listdir(container)
        return calls, left

    def test_fresh_wipes_then_restarts_the_preferences_daemon_before_launching(self):
        calls, left = self.run_launch(True)
        self.assertEqual(left, [])
        kick = [c for c in calls if c.startswith("spawn launchctl kickstart")]
        self.assertEqual(len(kick), 1)
        self.assertLess(calls.index("get_app_container"), calls.index(kick[0]))
        self.assertLess(calls.index(kick[0]), calls.index("launch"))

    def test_a_normal_launch_leaves_the_daemon_and_the_files_alone(self):
        calls, left = self.run_launch(False)
        self.assertEqual(left, ["prefs.plist"])
        self.assertFalse(any(c.startswith("spawn") for c in calls))
        self.assertEqual(calls, ["terminate", "launch"])


class AndroidFreshStart(unittest.TestCase):
    def run_launch(self, fresh, state):
        calls = []

        def fake_adb(dev, *a, **kw):
            calls.append(" ".join(str(x) for x in a))
            return "Events injected: 1" if "monkey" in a else ""

        with mock.patch.object(device, "adb", fake_adb), mock.patch.object(device, "load_state", return_value=state):
            device.a_launch(args(fresh))
        return calls

    STATE = {"app": "com.example.app", "locale": "ar-EG", "saved": {"locale": True}}

    def test_fresh_puts_the_apps_language_back_after_clearing(self):
        calls = self.run_launch(True, self.STATE)
        clear = next(i for i, c in enumerate(calls) if "pm clear" in c)
        locale = next(i for i, c in enumerate(calls) if "set-app-locales com.example.app --locales ar-EG" in c)
        launch = next(i for i, c in enumerate(calls) if "monkey" in c)
        self.assertLess(clear, locale)
        self.assertLess(locale, launch)

    def test_no_language_was_set_so_none_is_restored(self):
        calls = self.run_launch(True, {"app": "com.example.app", "saved": {}})
        self.assertTrue(any("pm clear" in c for c in calls))
        self.assertFalse(any("set-app-locales" in c for c in calls))

    def test_a_normal_launch_does_not_clear_or_touch_the_language(self):
        calls = self.run_launch(False, self.STATE)
        self.assertFalse(any("pm clear" in c or "set-app-locales" in c for c in calls))

    def test_setup_remembers_the_language_value(self):
        saved_state = {}

        def fake_adb(dev, *a, **kw):
            return "33" if "ro.build.version.sdk" in a else ""

        a = argparse.Namespace(id="emulator-5554", app_id="com.example.app")
        persona = {"locale": "ar-EG", "device": {}}
        with mock.patch.object(device, "adb", fake_adb), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(device, "save_state", lambda p, d, st: saved_state.update(st)):
            device.a_setup(a, persona)
        self.assertEqual(saved_state.get("locale"), "ar-EG")
        self.assertTrue(saved_state["saved"].get("locale"))


if __name__ == "__main__":
    unittest.main()
