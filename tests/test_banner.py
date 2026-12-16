import os
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BANNER_PATH = os.path.join(ROOT, "assets", "yoursexybhavya-banner.svg")


class TestBannerSvg(unittest.TestCase):
    def test_valid_camo_safe_banner_with_entrance_and_loop_wave(self):
        with open(BANNER_PATH, encoding="utf-8") as fh:
            raw = fh.read()
        root = ET.fromstring(raw)
        self.assertEqual(root.attrib.get("viewBox"), "0 0 960 208")
        low = raw.lower()
        self.assertNotIn("<script", low)
        self.assertNotIn("<foreignobject", low)
        for token in ("fly0", "fly3", "waver", "wavew", "translate:-1.5px -5.5px", ".d144{animation-delay:2.880s,6.880s}"):
            self.assertIn(token, low)
        self.assertIn("#1d761c", low)


if __name__ == "__main__":
    unittest.main()
