import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import app_discovery as ad

FAKE_APPS = {
    "facetime": "FaceTime",
    "app store": "App Store",
    "photos": "Photos",
    "photo booth": "Photo Booth",
    "codex": "Codex",
    "discord": "Discord",
    "whatsapp": "WhatsApp",
    "calculator": "Calculator",
}


class AppDiscoveryTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("astra.services.app_discovery.list_installed_apps", return_value=FAKE_APPS)
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_exact_match(self):
        self.assertEqual(ad.find_app("facetime"), "FaceTime")
        self.assertEqual(ad.find_app("app store"), "App Store")

    def test_case_insensitive_and_whitespace_tolerant(self):
        self.assertEqual(ad.find_app("  FaceTime  "), "FaceTime")

    def test_typo_tolerant_match(self):
        self.assertEqual(ad.find_app("calculater"), "Calculator")
        self.assertEqual(ad.find_app("discrod"), "Discord")
        self.assertEqual(ad.find_app("whatsap"), "WhatsApp")

    def test_does_not_match_unrelated_app_with_similar_letters(self):
        # Regression test: "xcode" and an installed "Codex" share every letter (just
        # reordered) and scored 0.8 on pure character similarity - high enough to look
        # like a typo match, but they are unrelated apps. Must not silently resolve.
        self.assertIsNone(ad.find_app("xcode"))

    def test_no_match_returns_none(self):
        self.assertIsNone(ad.find_app("totally_not_a_real_app_xyz"))

    def test_empty_query_returns_none(self):
        self.assertIsNone(ad.find_app(""))
        self.assertIsNone(ad.find_app(None))

    def test_search_apps_returns_ranked_suggestions(self):
        suggestions = ad.search_apps("photo", limit=5)
        self.assertIn("Photos", suggestions)
        self.assertIn("Photo Booth", suggestions)

    def test_search_apps_empty_query(self):
        self.assertEqual(ad.search_apps(""), [])


if __name__ == "__main__":
    unittest.main()
