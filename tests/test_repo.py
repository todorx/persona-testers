import glob
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def frontmatter(path):
    text = open(path).read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "no frontmatter in %s" % path
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


class Layout(unittest.TestCase):
    def test_plugin_and_marketplace_json(self):
        plugin = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        market = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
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

    def test_command_has_description(self):
        fm = frontmatter(os.path.join(ROOT, "commands", "test.md"))
        self.assertIn("description", fm)

    def test_stress_personas_are_valid(self):
        data = json.load(open(os.path.join(ROOT, "skills", "persona-fleet", "references", "stress-personas.json")))
        ids = [p["id"] for p in data]
        self.assertEqual(len(ids), len(set(ids)))
        for p in data:
            for key in ("id", "kind", "profile", "goal", "locale", "device"):
                self.assertIn(key, p)
            self.assertEqual(p["kind"], "stress")
            self.assertIn("{main_task}", p["goal"])
            self.assertIn(p["device"]["form"], ("small-phone", "phone", "tablet"))

    def test_skill_docs_reference_files_that_exist(self):
        for skill in ("persona-fleet", "persona-tester"):
            base = os.path.join(ROOT, "skills", skill)
            text = open(os.path.join(base, "SKILL.md")).read()
            for ref in re.findall(r"`((?:references|scripts)/[\w.\-]+)`", text):
                self.assertTrue(os.path.exists(os.path.join(base, ref)), "%s mentions missing %s" % (skill, ref))


if __name__ == "__main__":
    unittest.main()
