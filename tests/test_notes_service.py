import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import notes_service as notes


class NotesServiceTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._original_notes_file = notes.NOTES_FILE
        notes.NOTES_FILE = Path(self._tempdir.name) / "notes.txt"

    def tearDown(self):
        notes.NOTES_FILE = self._original_notes_file
        self._tempdir.cleanup()

    def test_list_notes_when_none_exist(self):
        response = notes.list_notes()
        self.assertIn("do not have any notes", response["message"])

    def test_add_note_rejects_empty_text(self):
        response = notes.add_note("   ")
        self.assertFalse(response["ok"])

    def test_add_and_list_notes(self):
        notes.add_note("Buy milk")
        notes.add_note("Finish the report")

        response = notes.list_notes()
        self.assertIn("Buy milk", response["message"])
        self.assertIn("Finish the report", response["message"])
        # Most recent note should appear first.
        self.assertLess(response["message"].index("Finish the report"), response["message"].index("Buy milk"))

    def test_clear_notes_removes_file(self):
        notes.add_note("Temporary note")
        self.assertTrue(notes.NOTES_FILE.exists())

        response = notes.clear_notes()
        self.assertTrue(response["ok"])
        self.assertFalse(notes.NOTES_FILE.exists())

    def test_clear_notes_is_safe_when_nothing_to_clear(self):
        response = notes.clear_notes()
        self.assertTrue(response["ok"])


if __name__ == "__main__":
    unittest.main()
