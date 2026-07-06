import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import contacts_service as cs


class ContactsServiceTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._original_file = cs.CONTACTS_FILE
        cs.CONTACTS_FILE = Path(self._tempdir.name) / "contacts.json"

    def tearDown(self):
        cs.CONTACTS_FILE = self._original_file
        self._tempdir.cleanup()

    def test_add_contact_rejects_missing_email(self):
        response = cs.add_contact("Mom", "")
        self.assertFalse(response["ok"])

    def test_add_contact_rejects_invalid_email(self):
        response = cs.add_contact("Mom", "not-an-email")
        self.assertFalse(response["ok"])

    def test_add_and_resolve_contact(self):
        cs.add_contact("Mom", "mom@example.com")
        self.assertEqual(cs.resolve_contact("mom"), "mom@example.com")
        self.assertEqual(cs.resolve_contact("Mom"), "mom@example.com")

    def test_resolve_raw_email_passes_through(self):
        self.assertEqual(cs.resolve_contact("someone@example.com"), "someone@example.com")

    def test_resolve_unknown_contact_returns_none(self):
        self.assertIsNone(cs.resolve_contact("nobody"))

    def test_resolve_empty_returns_none(self):
        self.assertIsNone(cs.resolve_contact(""))
        self.assertIsNone(cs.resolve_contact(None))

    def test_list_contacts_when_empty(self):
        response = cs.list_contacts()
        self.assertIn("do not have any saved contacts", response["message"])

    def test_list_contacts_shows_saved_entries(self):
        cs.add_contact("Mom", "mom@example.com")
        cs.add_contact("John", "john@example.com")
        response = cs.list_contacts()
        self.assertIn("mom@example.com", response["message"])
        self.assertIn("john@example.com", response["message"])


if __name__ == "__main__":
    unittest.main()
