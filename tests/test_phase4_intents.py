import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class Phase4IntentParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_summarize_file(self):
        result = self.parser.parse("summarize report.pdf")
        self.assertEqual(result["intent"], "summarize_file")
        self.assertEqual(result["target"], "report.pdf")

    def test_summarize_variants(self):
        variants = [
            "summarise the file notes.txt",
            "give me a summary of quarterly_report.docx",
            "summary of notes.txt",
        ]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "summarize_file")

    def test_list_files_in_folder(self):
        result = self.parser.parse("list files in downloads")
        self.assertEqual(result["intent"], "list_folder")
        self.assertEqual(result["target"], "downloads")

    def test_whats_in_my_folder(self):
        result = self.parser.parse("what's in my documents folder")
        self.assertEqual(result["intent"], "list_folder")
        self.assertEqual(result["target"], "documents")

    def test_browse_folder(self):
        result = self.parser.parse("browse downloads")
        self.assertEqual(result["intent"], "list_folder")
        self.assertEqual(result["target"], "downloads")

    def test_show_folder_still_opens_rather_than_lists(self):
        # "show folder X" (no "files"/"contents") should stay open_folder, not list_folder.
        result = self.parser.parse("show folder src")
        self.assertEqual(result["intent"], "open_folder")


if __name__ == "__main__":
    unittest.main()
