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

    @patch("astra.services.ai_service.urlopen")
    def test_ask_stream_stops_early_when_cancelled(self, mock_urlopen):
        service = AIService()
        service.set_provider("ollama")

        lines = [
            json.dumps({"message": {"content": "one "}}).encode("utf-8"),
            json.dumps({"message": {"content": "two "}}).encode("utf-8"),
            json.dumps({"message": {"content": "three "}}).encode("utf-8"),
            json.dumps({"message": {"content": "four"}}).encode("utf-8"),
        ]

        class FakeStreamResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def __iter__(self):
                return iter(lines)

        mock_urlopen.return_value = FakeStreamResponse()

        received = []

        def on_chunk(chunk):
            received.append(chunk)
            if len(received) == 2:
                service.cancel()

        with patch("time.sleep"):  # skip the real pacing delay between chunks
            response = service.ask_stream("tell me a story", on_chunk)

        self.assertEqual(response["action"], "ai_chat_stopped")
        self.assertEqual(received, ["one ", "two "])
        self.assertEqual(response["message"], "one two")

    @patch("astra.services.ai_service.urlopen")
    def test_ask_stream_stopped_before_any_chunk_gets_clear_message(self, mock_urlopen):
        service = AIService()
        service.set_provider("ollama")
        service.cancel()  # already cancelled before the request is even made

        lines = [json.dumps({"message": {"content": "too late"}}).encode("utf-8")]

        class FakeStreamResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def __iter__(self):
                return iter(lines)

        mock_urlopen.return_value = FakeStreamResponse()

        response = service.ask_stream("tell me a story", lambda chunk: None)

        self.assertEqual(response["action"], "ai_chat_stopped")
        self.assertEqual(response["message"], "Stopped.")

    @patch("astra.services.ai_service.urlopen")
    def test_ask_stream_completes_normally_without_cancel(self, mock_urlopen):
        service = AIService()
        service.set_provider("ollama")

        lines = [json.dumps({"message": {"content": "hello"}}).encode("utf-8")]

        class FakeStreamResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def __iter__(self):
                return iter(lines)

        mock_urlopen.return_value = FakeStreamResponse()

        response = service.ask_stream("hi", lambda chunk: None)
        self.assertEqual(response["action"], "ai_chat")
        self.assertEqual(response["message"], "hello")

    def test_reset_cancel_clears_a_prior_stop_request(self):
        service = AIService()
        service.cancel()
        self.assertTrue(service._cancel_event.is_set())

        service.reset_cancel()
        self.assertFalse(service._cancel_event.is_set())


if __name__ == "__main__":
    unittest.main()
