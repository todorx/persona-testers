import importlib.util
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "persona-fleet", "scripts", "preflight.py")
spec = importlib.util.spec_from_file_location("preflight", SCRIPT)
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)


class Slots(unittest.TestCase):
    def slots(self, cost, avail, pressure="normal", swap=0.0, cores=12, cap=4, reserve=3.0):
        return pf.slots_for(cost, avail, reserve, pressure, swap, cores, cap)

    def test_plenty_of_ram_is_capped(self):
        self.assertEqual(self.slots(1.0, 30), 4)

    def test_never_exceeds_ram_budget(self):
        self.assertEqual(self.slots(3.0, 9.5), 2)   # (9.5-3)/3 = 2.16
        self.assertEqual(self.slots(3.0, 5.9), 0)   # (5.9-3)/3 < 1

    def test_critical_pressure_blocks_everything(self):
        self.assertEqual(self.slots(1.0, 30, pressure="critical"), 0)

    def test_warning_or_full_swap_limits_to_one(self):
        self.assertEqual(self.slots(1.0, 30, pressure="warning"), 1)
        self.assertEqual(self.slots(1.0, 30, swap=0.9), 1)

    def test_few_cores_limit_parallelism(self):
        self.assertEqual(self.slots(1.0, 30, cores=4), 1)


class Cli(unittest.TestCase):
    def test_json_output_shape(self):
        r = subprocess.run([sys.executable, SCRIPT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        for key in ("ram_gb", "available_gb", "slots", "warnings", "summary", "tools", "top_memory"):
            self.assertIn(key, d)
        self.assertTrue(set(d["slots"]) == {"ios", "android", "mixed"})

    def test_human_output_is_short(self):
        r = subprocess.run([sys.executable, SCRIPT, "--human"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertLess(len(r.stdout.splitlines()), 8)


if __name__ == "__main__":
    unittest.main()
