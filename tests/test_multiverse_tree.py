import os
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")

SHARD_SPECS = [
    ("shard1-linkedin.svg", "0 0 276 205", "LINKEDIN", "BHAVYA JANGID", "linkedin.com/in/bhavya-jangid-329371362"),
    ("shard2-instagram.svg", "276 0 300 205", "INSTAGRAM", "@YOURSEXYBHAVYA", "instagram.com/yoursexybhavya"),
    ("shard3-email.svg", "576 0 420 205", "EMAIL", "KRISHNAJANGID6781@GMAIL.COM", "mailto:Krishnajangid6781@gmail.com"),
    ("shard4-views.svg", "996 0 204 205", "VIEWS", "216", "hits.sh/github.com/yoursexybhavya"),
]


class TestMultiverseProfile(unittest.TestCase):
    def test_tree_svg_valid_and_seamless(self):
        tree_path = os.path.join(ASSETS, "multiverse-tree.svg")
        self.assertTrue(os.path.exists(tree_path))
        content = open(tree_path, encoding="utf-8").read()
        root = ET.fromstring(content)
        self.assertEqual(root.attrib.get("viewBox"), "0 0 1200 875")
        self.assertIn('id="fv"', content)
        self.assertIn('stop-opacity="0"', content)
        # Ensure tree SVG does not contain any contact hrefs or blunt chopstick overlays
        self.assertNotIn("instagram.com", content)
        self.assertNotIn('id="tree-root-alpha"', content)

    def test_master_shards_and_slices_valid(self):
        master_path = os.path.join(ASSETS, "multiverse-shards-master.svg")
        self.assertTrue(os.path.exists(master_path))
        master_xml = open(master_path, encoding="utf-8").read()
        root = ET.fromstring(master_xml)
        self.assertEqual(root.attrib.get("viewBox"), "0 0 1200 205")

        for fname, expected_vb, label, value, _ in SHARD_SPECS:
            p = os.path.join(ASSETS, fname)
            self.assertTrue(os.path.exists(p), f"Missing {fname}")
            raw = open(p, encoding="utf-8").read()
            sroot = ET.fromstring(raw)
            self.assertEqual(sroot.attrib.get("viewBox"), expected_vb)
            self.assertIsNone(sroot.attrib.get("height"))
            self.assertIn(label, raw)
            self.assertIn(value, raw)

    def test_readme_hitbox_isolation_and_row_widths(self):
        readme = open(README, encoding="utf-8").read()
        # Multiverse tree must not be wrapped inside any social link
        self.assertRegex(
            readme,
            r'<p align="center">\s*<img src="https://raw\.githubusercontent\.com/yoursexybhavya/yoursexybhavya/main/assets/multiverse-tree\.svg" width="100%" alt="Multiverse Tree" /><br />',
        )
        # No social anchor wraps multiverse-tree.svg
        self.assertNotRegex(readme, r'<a[^>]*>[^<]*multiverse-tree\.svg')
        # Shard widths sum cleanly without col1..4 leftovers
        self.assertNotIn("col1-linkedin.svg", readme)
        for fname, _, _, _, href in SHARD_SPECS:
            self.assertIn(fname, readme)
            self.assertIn(href, readme)
        widths = [float(w) for w in re.findall(r'shard\d-[^"]+" width="([\d.]+)%"', readme)]
        self.assertEqual(widths, [23.0, 25.0, 35.0, 16.9])
        self.assertAlmostEqual(sum(widths), 99.9, places=2)


if __name__ == "__main__":
    unittest.main()
