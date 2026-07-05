import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services.ai_service import AIService


class AIServiceTests(unittest.TestCase):
    def test_set_provider_updates_storage(self):
        service = AIService()
        service.set_provider("ollama")
        self.assertEqual(service.get_provider(), "ollama")

        service.set_provider("openai")
        self.assertEqual(service.get_provider(), "openai")

    @patch.dict("os.environ", {"OLLAMA_MODEL": "llama3.2"}, clear=False)
    @patch("astra.services.ai_service.urlopen")
    def test_ollama_ask_posts_to_chat_endpoint(self, mock_urlopen):
        service = AIService()
        service.set_provider("ollama")

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def read(self):
                return json.dumps(self._payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        mock_urlopen.return_value = FakeResponse({"message": {"content": "hello from ollama"}})

        response = service.ask("hi there")

        self.assertTrue(response["ok"])
        self.assertEqual(response["message"], "hello from ollama")
        self.assertEqual(response["action"], "ai_chat")

        request = mock_urlopen.call_args.args[0]
        self.assertIn("/api/chat", request.full_url)
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "llama3.2")
        self.assertEqual(payload["messages"][-1]["content"], "hi there")


if __name__ == "__main__":
    unittest.main()
