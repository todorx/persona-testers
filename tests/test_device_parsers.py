import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("device", os.path.join(ROOT, "skills", "persona-tester", "scripts", "device.py"))
device = importlib.util.module_from_spec(spec)
spec.loader.exec_module(device)

ANDROID_XML = """<?xml version='1.0' encoding='UTF-8'?>
<hierarchy rotation="0">
 <node class="android.widget.FrameLayout" bounds="[0,0][1080,2400]" clickable="false" enabled="true">
  <node class="android.widget.TextView" text="Welcome" bounds="[100,200][500,260]" clickable="false" enabled="true"/>
  <node class="android.widget.EditText" text="" content-desc="Email" bounds="[100,400][980,520]" clickable="true" enabled="true" focused="true"/>
  <node class="android.widget.Button" text="Sign up" bounds="[100,600][980,720]" clickable="true" enabled="true">
    <node class="android.widget.TextView" text="Sign up" bounds="[400,630][700,690]" clickable="false" enabled="true"/>
  </node>
  <node class="android.widget.ImageButton" text="" content-desc="" resource-id="app:id/close" bounds="[1000,50][1060,110]" clickable="true" enabled="true"/>
  <node class="android.widget.Button" text="Skip" bounds="[100,2300][400,2500]" clickable="true" enabled="false"/>
 </node>
</hierarchy>"""

IOS_TREE = [{
    "type": "Application", "AXLabel": "Demo", "frame": {"x": 0, "y": 0, "width": 400, "height": 800},
    "children": [
        {"type": "StaticText", "AXLabel": "Welcome", "frame": {"x": 20, "y": 100, "width": 200, "height": 30}, "children": []},
        {"type": "TextField", "AXLabel": "", "AXValue": "Email", "frame": {"x": 20, "y": 200, "width": 360, "height": 44}, "children": []},
        {"type": "Button", "AXLabel": "Continue", "frame": {"x": 20, "y": 300, "width": 360, "height": 50}, "children": [
            {"type": "StaticText", "AXLabel": "Continue", "frame": {"x": 150, "y": 310, "width": 100, "height": 30}, "children": []}]},
        {"type": "Button", "AXLabel": "", "AXUniqueId": "closeBtn", "frame": {"x": 350, "y": 40, "width": 24, "height": 24}, "children": []},
        {"type": "Button", "AXLabel": "Offscreen", "frame": {"x": 20, "y": 2000, "width": 100, "height": 44}, "children": []},
        {"type": "Slider", "AXLabel": "Vertical scroll bar", "AXValue": "0%", "frame": {"x": 385, "y": 100, "width": 15, "height": 600}, "children": []},
    ]}]


class AndroidParse(unittest.TestCase):
    def setUp(self):
        self.w, self.h, self.elems, self.unlabeled, self.small = device.parse_android_xml(ANDROID_XML, density=420)

    def test_screen_size_and_kinds(self):
        self.assertEqual((self.w, self.h), (1080, 2400))
        kinds = {(e["kind"], e["label"]) for e in self.elems}
        self.assertIn(("field", "Email"), kinds)
        self.assertIn(("button", "Sign up"), kinds)
        self.assertIn(("text", "Welcome"), kinds)

    def test_text_inside_same_label_button_is_dropped(self):
        self.assertEqual(sum(1 for e in self.elems if e["label"] == "Sign up"), 1)

    def test_unlabeled_and_small_targets(self):
        self.assertEqual(len(self.unlabeled), 1)
        self.assertIn("close", self.unlabeled[0])
        self.assertTrue(any("(no name)" in s for s in self.small))  # 60px < 48dp at 420dpi

    def test_tap_points_are_on_screen_even_for_clipped_elements(self):
        for e in self.elems:
            self.assertTrue(0 <= e["x"] <= self.w and 0 <= e["y"] <= self.h, e)

    def test_disabled_flag(self):
        skip = [e for e in self.elems if e["label"] == "Skip"]
        self.assertTrue(skip == [] or "disabled" in skip[0]["note"])


class IosParse(unittest.TestCase):
    def setUp(self):
        self.w, self.h, self.elems, self.unlabeled, self.small = device.parse_ios_tree(IOS_TREE)

    def test_size_and_offscreen_dropped(self):
        self.assertEqual((self.w, self.h), (400, 800))
        self.assertFalse(any(e["label"] == "Offscreen" for e in self.elems))

    def test_field_uses_placeholder_value_as_name(self):
        self.assertTrue(any(e["kind"] == "field" and e["label"] == "Email" for e in self.elems))

    def test_unlabeled_button_and_small_target(self):
        self.assertEqual(len(self.unlabeled), 1)
        self.assertTrue(any("24x24" in s for s in self.small))

    def test_scroll_bar_is_not_a_button(self):
        scroll = [e for e in self.elems if e["kind"] == "scroll"]
        self.assertEqual(len(scroll), 1)

    def test_text_size_mapping(self):
        self.assertEqual(device.text_size_for(1.0), "large")
        self.assertEqual(device.text_size_for(2.0), "accessibility-extra-extra-large")
        self.assertEqual(device.text_size_for(3.0), "accessibility-extra-extra-extra-large")


if __name__ == "__main__":
    unittest.main()
