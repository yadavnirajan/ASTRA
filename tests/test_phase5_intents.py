import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class Phase5IntentParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_add_contact_as_variant(self):
        result = self.parser.parse("add contact Mom as mom@example.com")
        self.assertEqual(result["intent"], "contact_add")
        self.assertEqual(result["target"], "Mom")
        self.assertEqual(result["contact_email"], "mom@example.com")

    def test_save_contact_variant(self):
        result = self.parser.parse("save contact John email john@example.com")
        self.assertEqual(result["intent"], "contact_add")
        self.assertEqual(result["target"], "John")
        self.assertEqual(result["contact_email"], "john@example.com")

    def test_list_contacts(self):
        for phrase in ["list contacts", "show my contacts"]:
            with self.subTest(phrase=phrase):
                self.assertEqual(self.parser.parse(phrase)["intent"], "contact_list")

    def test_non_matching_contact_phrase_falls_through_to_chat(self):
        result = self.parser.parse("add contact Mom")
        self.assertEqual(result["intent"], "chat")


if __name__ == "__main__":
    unittest.main()
