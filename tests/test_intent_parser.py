import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class IntentParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_parses_open_command(self):
        result = self.parser.parse("open youtube")
        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "youtube")

    def test_parses_common_social_site_commands(self):
        for site in ["facebook", "instagram"]:
            with self.subTest(site=site):
                result = self.parser.parse(f"open {site}")
                self.assertEqual(result["intent"], "open_site")
                self.assertEqual(result["target"], site)

    def test_parses_open_variants(self):
        variants = [
            "open my facebook",
            "go to facebook",
            "visit facebook.com",
            "open facebook.com",
            "open the instagram",
            "go to my instagram",
        ]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "open_site")
                # target may include .com for URL-like variants
                self.assertTrue("facebook" in result["target"] or "instagram" in result["target"])

    def test_parses_time_request(self):
        result = self.parser.parse("what time is it")
        self.assertEqual(result["intent"], "time")

    def test_parses_reminder_request(self):
        result = self.parser.parse("set reminder for 6 pm")
        self.assertEqual(result["intent"], "reminder")
        self.assertEqual(result["target"], "6 pm")

    def test_parses_greeting(self):
        result = self.parser.parse("hello there")
        self.assertEqual(result["intent"], "greeting")


if __name__ == "__main__":
    unittest.main()
