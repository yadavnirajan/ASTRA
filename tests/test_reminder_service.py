import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import reminder_service as rs


class ReminderServiceTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._original_file = rs.REMINDERS_FILE
        rs.REMINDERS_FILE = Path(self._tempdir.name) / "reminders.json"

    def tearDown(self):
        rs.REMINDERS_FILE = self._original_file
        self._tempdir.cleanup()

    def test_add_reminder_with_explicit_time_phrase(self):
        response = rs.add_reminder("call mom", "tomorrow at 5pm")
        self.assertTrue(response["ok"])
        self.assertIn("call mom", response["message"])

        reminders = rs._load()
        self.assertEqual(len(reminders), 1)
        due = datetime.fromisoformat(reminders[0]["due"])
        self.assertEqual(due.hour, 17)
        self.assertEqual(reminders[0]["text"], "call mom")

    def test_add_reminder_splits_combined_text_and_time(self):
        response = rs.add_reminder("dentist appointment next monday at 9am", None)
        self.assertTrue(response["ok"])

        reminders = rs._load()
        self.assertEqual(len(reminders), 1)
        self.assertEqual(reminders[0]["text"], "dentist appointment")
        due = datetime.fromisoformat(reminders[0]["due"])
        self.assertEqual(due.hour, 9)

    def test_add_reminder_rejects_when_no_task(self):
        response = rs.add_reminder("tomorrow at 5pm", None)
        self.assertFalse(response["ok"])

    def test_add_reminder_rejects_when_no_time_found(self):
        response = rs.add_reminder("buy milk", None)
        self.assertFalse(response["ok"])
        self.assertIn("could not figure out when", response["message"])

    def test_add_reminder_detects_daily_recurrence(self):
        response = rs.add_reminder("take vitamins every day at 8am", None)
        self.assertTrue(response["ok"])
        reminders = rs._load()
        self.assertEqual(reminders[0]["recurrence"], "daily")
        self.assertNotIn("every day", reminders[0]["text"])

    def test_list_reminders_when_empty(self):
        response = rs.list_reminders()
        self.assertIn("do not have any upcoming reminders", response["message"])

    def test_list_reminders_sorted_by_due_date(self):
        rs.add_reminder("later task", "in 2 hours")
        rs.add_reminder("sooner task", "in 30 minutes")

        response = rs.list_reminders()
        self.assertLess(response["message"].index("sooner task"), response["message"].index("later task"))

    def test_cancel_reminder_removes_matching_entry(self):
        rs.add_reminder("call mom", "tomorrow at 5pm")
        response = rs.cancel_reminder("call mom")
        self.assertTrue(response["ok"])
        self.assertEqual(rs._load(), [])

    def test_cancel_reminder_no_match(self):
        response = rs.cancel_reminder("nonexistent task")
        self.assertFalse(response["ok"])

    def test_cancel_reminder_empty_query(self):
        response = rs.cancel_reminder("")
        self.assertFalse(response["ok"])


class DueReminderCheckTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._original_file = rs.REMINDERS_FILE
        rs.REMINDERS_FILE = Path(self._tempdir.name) / "reminders.json"

    def tearDown(self):
        rs.REMINDERS_FILE = self._original_file
        self._tempdir.cleanup()

    @patch("astra.services.reminder_service._notify")
    def test_one_off_reminder_fires_once_and_is_removed(self, mock_notify):
        past_due = (datetime.now() - timedelta(minutes=1)).isoformat()
        rs._save([{"id": "abc123", "text": "call mom", "due": past_due, "recurrence": None}])

        fired = rs.check_due_reminders()

        self.assertEqual(fired, 1)
        mock_notify.assert_called_once()
        self.assertEqual(rs._load(), [])

    @patch("astra.services.reminder_service._notify")
    def test_daily_reminder_reschedules_instead_of_dropping(self, mock_notify):
        past_due = datetime.now() - timedelta(minutes=1)
        rs._save([{"id": "abc123", "text": "take vitamins", "due": past_due.isoformat(), "recurrence": "daily"}])

        fired = rs.check_due_reminders()

        self.assertEqual(fired, 1)
        reminders = rs._load()
        self.assertEqual(len(reminders), 1)
        new_due = datetime.fromisoformat(reminders[0]["due"])
        self.assertGreater(new_due, past_due)
        self.assertAlmostEqual((new_due - past_due).total_seconds(), timedelta(days=1).total_seconds(), delta=5)

    @patch("astra.services.reminder_service._notify")
    def test_future_reminder_is_not_fired(self, mock_notify):
        future_due = (datetime.now() + timedelta(hours=1)).isoformat()
        rs._save([{"id": "abc123", "text": "call mom", "due": future_due, "recurrence": None}])

        fired = rs.check_due_reminders()

        self.assertEqual(fired, 0)
        mock_notify.assert_not_called()
        self.assertEqual(len(rs._load()), 1)


if __name__ == "__main__":
    unittest.main()
