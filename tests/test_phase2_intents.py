import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class Phase2IntentParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_volume_level(self):
        result = self.parser.parse("set volume to 65")
        self.assertEqual(result["intent"], "volume")
        self.assertEqual(result["target"], "65")

    def test_volume_mute_and_unmute(self):
        self.assertEqual(self.parser.parse("mute")["target"], "mute")
        self.assertEqual(self.parser.parse("unmute the volume")["target"], "unmute")

    def test_volume_up_down_phrases(self):
        self.assertEqual(self.parser.parse("turn up the volume")["target"], "up")
        self.assertEqual(self.parser.parse("lower the volume")["target"], "down")

    def test_screenshot(self):
        self.assertEqual(self.parser.parse("take a screenshot")["intent"], "screenshot")

    def test_lock_and_sleep(self):
        self.assertEqual(self.parser.parse("lock the screen")["intent"], "lock_screen")
        self.assertEqual(self.parser.parse("sleep display")["intent"], "sleep_display")

    def test_power_actions_require_confirmation_downstream(self):
        restart = self.parser.parse("restart the computer")
        self.assertEqual(restart["intent"], "power_action")
        self.assertEqual(restart["target"], "restart")

        shutdown = self.parser.parse("shut down")
        self.assertEqual(shutdown["target"], "shut down")

        logout = self.parser.parse("log out")
        self.assertEqual(logout["target"], "log out")

    def test_empty_trash(self):
        self.assertEqual(self.parser.parse("empty the trash")["intent"], "empty_trash")

    def test_quit_app(self):
        result = self.parser.parse("quit calculator")
        self.assertEqual(result["intent"], "quit_app")
        self.assertEqual(result["target"], "calculator")

    def test_close_app_alias_resolution(self):
        result = self.parser.parse("close vs code")
        self.assertEqual(result["intent"], "quit_app")
        self.assertEqual(result["target"], "vscode")

    def test_open_settings_pane(self):
        result = self.parser.parse("open wifi settings")
        self.assertEqual(result["intent"], "open_settings_pane")
        self.assertEqual(result["target"], "wifi")

    def test_open_settings_bare(self):
        result = self.parser.parse("open settings")
        self.assertEqual(result["intent"], "open_settings_pane")
        self.assertEqual(result["target"], "general")

    def test_note_add_preserves_case(self):
        result = self.parser.parse("note Buy Milk and Eggs")
        self.assertEqual(result["intent"], "note_add")
        self.assertEqual(result["target"], "Buy Milk and Eggs")

    def test_note_list_and_clear(self):
        self.assertEqual(self.parser.parse("show my notes")["intent"], "note_list")
        self.assertEqual(self.parser.parse("clear notes")["intent"], "note_clear")

    def test_list_my_notes_is_note_list(self):
        # Regression test: "list my notes" wasn't in note_list_terms (only "list
        # notes" without "my" was) and fell through to the NLU classifier instead of
        # resolving deterministically.
        self.assertEqual(self.parser.parse("list my notes")["intent"], "note_list")

    def test_copy_last_reply(self):
        self.assertEqual(self.parser.parse("copy that")["intent"], "copy_last_reply")

    def test_reminder_list(self):
        self.assertEqual(self.parser.parse("show my reminders")["intent"], "reminder_list")

    def test_reminder_cancel(self):
        result = self.parser.parse("cancel reminder for the dentist")
        self.assertEqual(result["intent"], "reminder_cancel")
        self.assertEqual(result["target"], "the dentist")

    def test_reminder_trigger_variants_extract_full_text(self):
        result = self.parser.parse("remind me to submit the report tomorrow at 5pm")
        self.assertEqual(result["intent"], "reminder")
        self.assertEqual(result["reminder_text"], "submit the report tomorrow at 5pm")

    def test_web_search_with_engine(self):
        result = self.parser.parse("search youtube for lofi beats")
        self.assertEqual(result["intent"], "web_search")
        self.assertEqual(result["engine"], "youtube")
        self.assertEqual(result["target"], "lofi beats")

    def test_web_search_default_engine(self):
        result = self.parser.parse("search for python tutorials")
        self.assertEqual(result["engine"], "google")
        self.assertEqual(result["target"], "python tutorials")

    def test_lookup_shorthand(self):
        result = self.parser.parse("look up how to tie a tie")
        self.assertEqual(result["intent"], "web_search")
        self.assertEqual(result["target"], "how to tie a tie")


if __name__ == "__main__":
    unittest.main()
