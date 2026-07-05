import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class SystemIntentTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_parses_open_file_variants(self):
        variants = [
            "open file README.md",
            "open the file README.md",
            "show file README.md",
            "reveal file README.md",
            "show in finder README.md",
            "reveal in finder README.md",
        ]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertIn(result["intent"], {"open_file", "reveal_in_finder"})
                self.assertTrue("readme" in result.get("target", "").lower())

    def test_parses_open_folder_variants(self):
        variants = [
            "open folder src",
            "open the folder src",
            "show folder src",
            "reveal folder src",
        ]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "open_folder")
                self.assertTrue("src" in result.get("target", ""))


if __name__ == "__main__":
    unittest.main()
