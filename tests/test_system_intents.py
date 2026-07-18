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

    def test_parses_open_folder_reversed_word_order(self):
        # Regression test: "open downloads folder" (name before the word "folder")
        # is at least as natural as "open folder downloads" but wasn't matched by
        # anything - it fell through to the generic open_prefixes loop, which treated
        # "downloads folder" as an app/site name and failed to find one.
        variants = ["open downloads folder", "open the downloads folder", "open my downloads folder"]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "open_folder")
                self.assertEqual(result["target"], "downloads")

    def test_parses_reveal_in_finder_reversed_word_order(self):
        # Regression test: "reveal report.pdf in finder" (name before "in finder")
        # wasn't matched by anything and fell all the way through to chat.
        variants = ["reveal report.pdf in finder", "show report.pdf in finder"]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "reveal_in_finder")
                self.assertEqual(result["target"], "report.pdf")

    def test_bare_open_with_file_extension_is_open_file_not_open_site(self):
        # A filename like "report.pdf" contains a dot, but must not be treated like a
        # domain name ("open facebook.com") — regression test for a bug where opening a
        # file listed by `list files in <folder>` tried to browse to it as a URL instead.
        variants = ["open report.pdf", "open notes.txt", "open quarterly_report.docx"]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "open_file")

    def test_bare_open_with_domain_still_opens_site(self):
        result = self.parser.parse("open facebook.com")
        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "facebook.com")


if __name__ == "__main__":
    unittest.main()
