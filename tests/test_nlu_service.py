import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services.nlu_service import NluService


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def make_ai_service(provider="ollama"):
    ai_service = MagicMock()
    ai_service.get_provider.return_value = provider
    ai_service.get_model.return_value = "llama3.2"
    ai_service._get_ollama_host.return_value = "http://127.0.0.1:11434"
    return ai_service


class NluServiceTests(unittest.TestCase):
    @patch("astra.services.nlu_service.urlopen")
    def test_classify_parses_ollama_json_response(self, mock_urlopen):
        ai_service = make_ai_service("ollama")
        service = NluService(ai_service)

        mock_urlopen.return_value = FakeResponse(
            {"message": {"content": '{"intent": "open_site", "target": "youtube", "reminder_text": null, "reminder_time": null, "confidence": 0.92}'}}
        )

        result = service.classify("could you open youtube for me")

        self.assertIsNotNone(result)
        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "youtube")

    @patch("astra.services.nlu_service.urlopen")
    def test_classify_returns_none_below_confidence_threshold(self, mock_urlopen):
        ai_service = make_ai_service("ollama")
        service = NluService(ai_service)

        mock_urlopen.return_value = FakeResponse(
            {"message": {"content": '{"intent": "open_site", "target": "youtube", "confidence": 0.1}'}}
        )

        result = service.classify("maybe open something")
        self.assertIsNone(result)

    @patch("astra.services.nlu_service.urlopen")
    def test_classify_returns_none_and_cools_down_on_network_error(self, mock_urlopen):
        from urllib.error import URLError

        ai_service = make_ai_service("ollama")
        service = NluService(ai_service)
        mock_urlopen.side_effect = URLError("connection refused")

        result = service.classify("open youtube")
        self.assertIsNone(result)
        self.assertTrue(service._on_cooldown())

        # A second call within the cooldown window must not touch the network again.
        mock_urlopen.reset_mock()
        result2 = service.classify("open youtube")
        self.assertIsNone(result2)
        mock_urlopen.assert_not_called()

    @patch("astra.services.nlu_service.urlopen")
    def test_classify_returns_none_on_malformed_json(self, mock_urlopen):
        ai_service = make_ai_service("ollama")
        service = NluService(ai_service)

        mock_urlopen.return_value = FakeResponse({"message": {"content": "not json at all"}})

        result = service.classify("open youtube")
        self.assertIsNone(result)

    def test_classify_returns_none_when_disabled(self):
        ai_service = make_ai_service("ollama")
        service = NluService(ai_service)

        with patch("astra.services.nlu_service.NLU_ENABLED", False):
            with patch("astra.services.nlu_service.urlopen") as mock_urlopen:
                result = service.classify("open youtube")
                self.assertIsNone(result)
                mock_urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
