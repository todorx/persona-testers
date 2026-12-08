import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "persona-fleet", "scripts", "init_project.py")


def put(base, rel, text=""):
    path = os.path.join(base, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def run(command, project, home=None):
    env = dict(os.environ, HOME=home) if home else None
    r = subprocess.run([sys.executable, "-B", SCRIPT, command, "--project", project], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


PBX = """
    buildSettings = { PRODUCT_BUNDLE_IDENTIFIER = com.example.shop; };
    buildSettings = { PRODUCT_BUNDLE_IDENTIFIER = com.example.shop; };
    buildSettings = { PRODUCT_BUNDLE_IDENTIFIER = com.example.shop.RunnerTests; };
    buildSettings = { PRODUCT_BUNDLE_IDENTIFIER = "$(APP_ID)"; };
"""
PODS = "buildSettings = { PRODUCT_BUNDLE_IDENTIFIER = org.cocoapods.${PRODUCT_NAME:rfc1034identifier}; };\n" * 5


def flutter_project(base):
    put(base, "pubspec.yaml", 'name: shop_app\ndescription: "Order from the shop"\nversion: 2.1.0+9\n'
                              'dependencies:\n  flutter:\n    sdk: flutter\n')
    put(base, "ios/Runner.xcodeproj/project.pbxproj", PBX)
    put(base, "ios/Pods/Pods.xcodeproj/project.pbxproj", PODS)       # the vendored one must not win
    put(base, "android/app/build.gradle.kts", 'android {\n    defaultConfig {\n        applicationId = "com.example.shop"\n    }\n}\n')
    put(base, "l10n.yaml", "arb-dir: lib/l10n\n")
    put(base, "lib/l10n/app_mk.arb", "{}")
    put(base, "lib/l10n/app_en.arb", "{}")
    put(base, "build/app/outputs/flutter-apk/app-debug.apk", "x")


class Status(unittest.TestCase):
    def test_a_project_without_app_md_is_not_set_up(self):
        with tempfile.TemporaryDirectory() as p:
            s = run("status", p)
            self.assertFalse(s["initialized"])
            self.assertFalse(s["icp_saved"])

    def test_app_md_marks_a_project_as_set_up(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, ".persona-testers/app.md", "# facts")
            self.assertTrue(run("status", p)["initialized"])

    def test_the_customer_profile_is_reported_separately(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, ".persona-testers/app.md", "x")
            put(p, ".persona-testers/icp.md", "shop owners")
            self.assertTrue(run("status", p)["icp_saved"])

    def test_it_finds_the_project_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as p:
            p = os.path.realpath(p)
            put(p, "pubspec.yaml", "name: x\n")
            put(p, ".persona-testers/app.md", "x")
            sub = os.path.join(p, "lib", "screens")
            os.makedirs(sub)
            s = run("status", sub)
            self.assertEqual(s["project"], p)
            self.assertTrue(s["initialized"])

    def test_the_search_for_the_project_stops_at_the_home_folder(self):
        with tempfile.TemporaryDirectory() as home:
            home = os.path.realpath(home)
            os.makedirs(os.path.join(home, ".git"))                    # a dotfiles repo
            work = os.path.join(home, "work", "app")
            os.makedirs(work)
            self.assertEqual(run("status", work, home=home)["project"], work)

    def test_a_marker_below_home_is_still_found(self):
        with tempfile.TemporaryDirectory() as home:
            home = os.path.realpath(home)
            app = os.path.join(home, "work", "app")
            put(app, "pubspec.yaml", "name: x\n")
            sub = os.path.join(app, "lib")
            os.makedirs(sub)
            self.assertEqual(run("status", sub, home=home)["project"], app)

    def test_a_missing_folder_is_an_error_not_a_crash(self):
        r = subprocess.run([sys.executable, "-B", SCRIPT, "status", "--project", "/no/such/folder"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a folder", r.stderr)


class Detect(unittest.TestCase):
    def test_a_flutter_project(self):
        with tempfile.TemporaryDirectory() as p:
            flutter_project(p)
            d = run("detect", p)
            self.assertEqual(d["type"], "flutter")
            self.assertEqual((d["name"], d["version"], d["description"]), ("shop_app", "2.1.0+9", "Order from the shop"))
            self.assertEqual(d["ios_bundle_id"], "com.example.shop")          # not the tests, the template or CocoaPods
            self.assertEqual(d["android_application_id"], "com.example.shop")
            self.assertEqual(d["platforms"], ["ios", "android"])
            self.assertEqual(d["locales"], ["en", "mk"])
            self.assertIn("flutter build apk --debug", d["build_commands"])
            self.assertEqual([b["for"] for b in d["existing_builds"]], ["Android emulator"])   # only builds that exist
            self.assertRegex(d["existing_builds"][0]["built"], r"^\d{4}-\d{2}-\d{2}$")

    def test_an_expo_project_reads_its_ids_from_app_json(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, "package.json", json.dumps({"name": "shop", "dependencies": {"expo": "~51", "react-native": "0.74"}}))
            put(p, "app.json", json.dumps({"expo": {"name": "Shop", "version": "1.2.3",
                                                    "ios": {"bundleIdentifier": "com.example.expo"},
                                                    "android": {"package": "com.example.expo.android"}}}))
            d = run("detect", p)
            self.assertEqual(d["type"], "expo")
            self.assertEqual((d["name"], d["version"]), ("Shop", "1.2.3"))
            self.assertEqual((d["ios_bundle_id"], d["android_application_id"]), ("com.example.expo", "com.example.expo.android"))
            self.assertEqual(d["platforms"], ["ios", "android"])

    def test_gradle_groovy_syntax_and_a_manifest_fallback(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, "android/app/build.gradle", "defaultConfig {\n  applicationId 'com.example.groovy'\n}\n")
            self.assertEqual(run("detect", p)["android_application_id"], "com.example.groovy")
        with tempfile.TemporaryDirectory() as p:
            put(p, "android/app/src/main/AndroidManifest.xml", '<manifest package="com.example.manifest"/>')
            self.assertEqual(run("detect", p)["android_application_id"], "com.example.manifest")

    def test_an_unknown_project_gives_empty_facts_not_a_crash(self):
        with tempfile.TemporaryDirectory() as p:
            d = run("detect", p)
            self.assertEqual(d["type"], "unknown")
            self.assertEqual((d["ios_bundle_id"], d["android_application_id"], d["platforms"], d["locales"]), ("", "", [], []))
            self.assertFalse(d["initialized"])

    def test_broken_json_files_are_ignored(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, "package.json", "{not json")
            put(p, "app.json", "[1, 2")
            self.assertEqual(run("detect", p)["type"], "unknown")

    def test_it_lists_the_docs_the_model_should_read(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, "README.md", "x")
            put(p, "CLAUDE.md", "x")
            self.assertEqual(run("detect", p)["docs"], ["README.md", "CLAUDE.md"])


class Gitignore(unittest.TestCase):
    def test_adds_the_line_once(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, ".gitignore", "build/\n")
            self.assertEqual(run("gitignore", p)["result"], "added")
            self.assertEqual(run("gitignore", p)["result"], "already there")
            with open(os.path.join(p, ".gitignore")) as f:
                text = f.read()
            self.assertEqual(text.count("persona-results/"), 1)
            self.assertTrue(text.startswith("build/\n"))

    def test_a_file_without_a_final_newline_is_not_glued_to_the_new_line(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, ".gitignore", "build/")
            run("gitignore", p)
            with open(os.path.join(p, ".gitignore")) as f:
                lines = f.read().splitlines()
            self.assertIn("build/", lines)
            self.assertIn("persona-results/", lines)

    def test_an_existing_entry_without_the_slash_counts(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, ".gitignore", "persona-results\n")
            self.assertEqual(run("gitignore", p)["result"], "already there")

    def test_a_git_project_without_a_gitignore_gets_one(self):
        with tempfile.TemporaryDirectory() as p:
            os.makedirs(os.path.join(p, ".git"))
            self.assertEqual(run("gitignore", p)["result"], "added")
            self.assertTrue(os.path.isfile(os.path.join(p, ".gitignore")))

    def test_a_folder_that_is_not_a_git_project_is_left_alone(self):
        with tempfile.TemporaryDirectory() as p:
            put(p, "pubspec.yaml", "name: x\n")
            self.assertEqual(run("gitignore", p)["result"], "not a git project")
            self.assertFalse(os.path.exists(os.path.join(p, ".gitignore")))


if __name__ == "__main__":
    unittest.main()
