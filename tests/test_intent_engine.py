import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_engine import IntentEngine


class IntentEngineTests(unittest.TestCase):
    def setUp(self):
        self.ai_service = MagicMock()
        self.ai_service.get_provider.return_value = "ollama"
        self.engine = IntentEngine(self.ai_service)

    def test_deterministic_commands_never_call_the_llm(self):
        with patch.object(self.engine.nlu, "classify") as mock_classify:
            result = self.engine.parse("what time is it")
            mock_classify.assert_not_called()
            self.assertEqual(result["intent"], "time")

    def test_natural_phrasing_falls_through_to_nlu(self):
        with patch.object(
            self.engine.nlu,
            "classify",
            return_value={
                "intent": "open_site",
                "target": "youtube",
                "reminder_text": None,
                "reminder_time": None,
                "confidence": 0.9,
            },
        ):
            result = self.engine.parse("could you open youtube for me")

        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "youtube")

    def test_nlu_expands_alias_targets(self):
        with patch.object(
            self.engine.nlu,
            "classify",
            return_value={
                "intent": "open_site",
                "target": "insta",
                "reminder_text": None,
                "reminder_time": None,
                "confidence": 0.9,
            },
        ):
            result = self.engine.parse("pull up insta")

        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "instagram")

    def test_nlu_prefers_installed_app_even_when_classified_as_site(self):
        # Regression test: the classifier guessed open_site for "whatsapp", but since
        # whatsapp is also a MAC_APPS entry (native app installed), that should win.
        with patch.object(
            self.engine.nlu,
            "classify",
            return_value={
                "intent": "open_site",
                "target": "whatsapp",
                "reminder_text": None,
                "reminder_time": None,
                "confidence": 0.9,
            },
        ):
            result = self.engine.parse("can you open whatsapp for me")

        self.assertEqual(result["intent"], "open_app")
        self.assertEqual(result["target"], "whatsapp")

    def test_unresolvable_target_becomes_unknown_open(self):
        with patch.object(
            self.engine.nlu,
            "classify",
            return_value={
                "intent": "open_site",
                "target": "some made up site",
                "reminder_text": None,
                "reminder_time": None,
                "confidence": 0.9,
            },
        ):
            result = self.engine.parse("open some made up site")

        self.assertEqual(result["intent"], "unknown_open")

    def test_low_confidence_or_unavailable_nlu_falls_back_to_chat(self):
        with patch.object(self.engine.nlu, "classify", return_value=None):
            result = self.engine.parse("tell me something interesting")

        self.assertEqual(result["intent"], "chat")

    def test_reminder_carries_separate_text_and_time_fields(self):
        with patch.object(
            self.engine.nlu,
            "classify",
            return_value={
                "intent": "reminder",
                "target": None,
                "reminder_text": "call mom",
                "reminder_time": "5pm tomorrow",
                "confidence": 0.85,
            },
        ):
            result = self.engine.parse("don't let me forget to call mom tomorrow at 5")

        self.assertEqual(result["intent"], "reminder")
        self.assertEqual(result["reminder_text"], "call mom")
        self.assertEqual(result["reminder_time"], "5pm tomorrow")

    def test_reminder_from_deterministic_regex_skips_llm_when_classify_fails(self):
        with patch.object(self.engine.nlu, "classify", return_value=None):
            result = self.engine.parse("remind me to call mom at 5pm")

        self.assertEqual(result["intent"], "reminder")
        self.assertEqual(result["reminder_text"], "call mom at 5pm")
        self.assertIsNone(result["reminder_time"])


if __name__ == "__main__":
    unittest.main()
