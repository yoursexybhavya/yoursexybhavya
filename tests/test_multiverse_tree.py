import os
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SVG_PATH = os.path.join(ROOT, "assets", "multiverse-tree.svg")
README_PATH = os.path.join(ROOT, "README.md")


class TestMultiverseTree(unittest.TestCase):
    def test_valid_svg_and_dimensions(self):
        self.assertTrue(os.path.exists(SVG_PATH))
        with open(SVG_PATH, encoding="utf-8") as fh:
            raw = fh.read()
        root = ET.fromstring(raw)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertEqual(root.attrib.get("viewBox"), "0 0 1200 1040")
        self.assertEqual(root.attrib.get("width"), "100%")
        self.assertIn("background:transparent", root.attrib.get("style", ""))
        self.assertIn("<mask", raw.lower())
        for nerve_tok in ("g-nerve-br", "@keyframes rfl", "@keyframes brn", "@keyframes vpl"):
            self.assertIn(nerve_tok, raw.lower())
        self.assertNotIn("M596,158Q602,120", raw)

    def test_camo_safe_no_scripts_or_foreign_objects(self):
        with open(SVG_PATH, encoding="utf-8") as fh:
            raw = fh.read().lower()
        self.assertNotIn("<script", raw)
        self.assertNotIn("<foreignobject", raw)
        self.assertNotIn("javascript:", raw)

    def test_reference_palette_no_orange(self):
        with open(SVG_PATH, encoding="utf-8") as fh:
            raw = fh.read().lower()
        # Confirm strictly no orange/gold hues from the rejected collector card
        for forbidden in ("#b07d37", "#fbbf24", "#f4641b", "#f9a41a", "#d24c29"):
            self.assertNotIn(forbidden, raw)
        for required in ("#007830", "#004860", "#007878", "#009090", "#d4f8a7", "#baf6c3", "#7e76c4", "#c7b8f5"):
            self.assertIn(required, raw)

    def test_readme_places_root_connected_contacts_under_tree(self):
        with open(README_PATH, encoding="utf-8") as fh:
            readme = fh.read()
        self.assertIn("assets/multiverse-tree.svg", readme)
        self.assertNotIn("assets/multiverse-collector.svg", readme)
        self.assertNotIn("label=VIEWS", readme)
        self.assertNotIn("PROTOCOL-DOOMSDAY", readme)
        idx_tree = readme.index("assets/multiverse-tree.svg")
        expected_contacts = [
            ("contact-linkedin.svg", "0 0 276 148"),
            ("contact-instagram.svg", "0 0 300 148"),
            ("contact-email.svg", "0 0 420 148"),
            ("contact-views.svg", "0 0 204 148"),
        ]
        prev_idx = idx_tree
        for filename, expected_vb in expected_contacts:
            svg_file = os.path.join(ROOT, "assets", filename)
            self.assertTrue(os.path.exists(svg_file), f"Missing {filename}")
            with open(svg_file, encoding="utf-8") as sf:
                raw = sf.read()
            root = ET.fromstring(raw)
            self.assertEqual(root.attrib.get("viewBox"), expected_vb)
            self.assertNotIn("<script", raw.lower())
            idx = readme.index(f"assets/{filename}")
            self.assertGreater(idx, prev_idx)
            prev_idx = idx


if __name__ == "__main__":
    unittest.main()
