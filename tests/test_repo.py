import glob
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
    with open(path) as f:
        return f.read()


def load(path):
    with open(path) as f:
        return json.load(f)


def frontmatter(path):
    text = read(path)
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "no frontmatter in %s" % path
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


class Layout(unittest.TestCase):
    def test_plugin_and_marketplace_json(self):
        plugin = load(os.path.join(ROOT, ".claude-plugin", "plugin.json"))
        market = load(os.path.join(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertEqual(plugin["name"], "persona-testers")
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertEqual(market["plugins"][0]["source"], "./")

    def test_each_skill_has_matching_name_and_description(self):
        dirs = glob.glob(os.path.join(ROOT, "skills", "*"))
        self.assertEqual(sorted(os.path.basename(d) for d in dirs), ["persona-fleet", "persona-tester"])
        for d in dirs:
            fm = frontmatter(os.path.join(d, "SKILL.md"))
            self.assertEqual(fm["name"].strip(), os.path.basename(d))
            self.assertTrue(20 < len(fm["description"].strip()) < 1024)

    def test_commands_have_descriptions_and_name_a_mode(self):
        names = sorted(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(ROOT, "commands", "*.md")))
        self.assertEqual(names, ["test-devices", "test-feature", "test-init", "test-personas"])
        for name, mode in (("test-init", "init"), ("test-personas", "personas"), ("test-devices", "devices"),
                           ("test-feature", "feature")):
            path = os.path.join(ROOT, "commands", name + ".md")
            self.assertIn("description", frontmatter(path))
            self.assertIn("**%s** mode" % mode, read(path))

    def test_every_mode_has_a_reference_file(self):
        text = read(os.path.join(ROOT, "skills", "persona-fleet", "SKILL.md"))
        for mode in ("init", "personas", "devices", "feature"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", "persona-fleet", "references", "mode-%s.md" % mode)))
            self.assertIn("references/mode-%s.md" % mode, text)

    def test_every_mode_runs_behind_the_setup_gate(self):
        text = read(os.path.join(ROOT, "skills", "persona-fleet", "SKILL.md"))
        gate = text.index("## 0. Is this project set up?")
        self.assertLess(gate, text.index("## 1. Check the machine first"))
        self.assertIn("init_project.py", text[gate:text.index("## 1. Check the machine first")])
        self.assertIn("run init first", text[gate:])
        self.assertIn("original", text[gate:text.index("## 1. Check the machine first")])   # keeps what they asked for
        # the old short name is gone from the docs the model reads
        for path in glob.glob(os.path.join(ROOT, "skills", "persona-fleet", "**", "*.md"), recursive=True) + \
                [os.path.join(ROOT, "README.md")]:
            self.assertNotRegex(read(path), r"/test\b(?!-)", "%s still mentions /test" % path)
            self.assertNotIn("persona-testers:test`", read(path))

    def test_device_matrix_is_valid(self):
        data = load(os.path.join(ROOT, "skills", "persona-fleet", "references", "device-matrix.json"))
        ids = [c["id"] for c in data]
        self.assertEqual(len(ids), len(set(ids)))
        sizes = {"standard": 0, "quick": 0, "full": 0}
        for c in data:
            self.assertIn(c["device"]["form"], ("small-phone", "phone", "tablet"))
            for s in c["sets"]:
                sizes[s] += 1
        self.assertEqual(sizes, {"standard": 6, "quick": 4, "full": 8})

    def test_stress_personas_are_valid(self):
        data = load(os.path.join(ROOT, "skills", "persona-fleet", "references", "stress-personas.json"))
        ids = [p["id"] for p in data]
        self.assertEqual(len(ids), len(set(ids)))
        for p in data:
            for key in ("id", "kind", "profile", "goal", "locale", "device"):
                self.assertIn(key, p)
            self.assertEqual(p["kind"], "stress")
            self.assertIn("{main_task}", p["goal"])
            self.assertIn(p["device"]["form"], ("small-phone", "phone", "tablet"))

    def test_stress_personas_explore_differently(self):
        data = load(os.path.join(ROOT, "skills", "persona-fleet", "references", "stress-personas.json"))
        for p in data:
            self.assertEqual(sorted(p["traits"]), ["exploration", "habit", "mindset"], p["id"])
        for key in ("mindset", "exploration", "habit"):
            values = [p["traits"][key] for p in data]
            self.assertEqual(len(values), len(set(values)), "two stress personas share the same %s" % key)

    def test_report_format_documents_what_the_merge_script_reads(self):
        text = read(os.path.join(ROOT, "skills", "persona-tester", "references", "report-format.md"))
        for word in ("cause", "defect", "friction", "environment", "debrief", "never_seen_a_price", "steps", "missing"):
            self.assertIn(word, text)

    def test_worker_skill_covers_the_new_duties(self):
        text = read(os.path.join(ROOT, "skills", "persona-tester", "SKILL.md"))
        for phrase in ("Debrief", "Replaying a bug report", "to_maestro.py", "coverage:", "trace.jsonl"):
            self.assertIn(phrase, text)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", "persona-tester", "scripts", "to_maestro.py")))

    def test_follow_up_questions_are_wired_in_and_grounded(self):
        fleet = os.path.join(ROOT, "skills", "persona-fleet")
        self.assertIn("references/follow-up.md", read(os.path.join(fleet, "SKILL.md")))
        text = read(os.path.join(fleet, "references", "follow-up.md"))
        for phrase in ("Simulated answer", "I never got that far", "trace.jsonl", "findings.json", "Never invent"):
            self.assertIn(phrase, text)

    def test_skill_docs_reference_files_that_exist(self):
        for skill in ("persona-fleet", "persona-tester"):
            base = os.path.join(ROOT, "skills", skill)
            text = read(os.path.join(base, "SKILL.md"))
            for ref in re.findall(r"`((?:references|scripts)/[\w.\-]+)`", text):
                self.assertTrue(os.path.exists(os.path.join(base, ref)), "%s mentions missing %s" % (skill, ref))


if __name__ == "__main__":
    unittest.main()
