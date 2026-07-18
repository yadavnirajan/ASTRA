import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services.ai_service import AIService, _describe_ollama_http_error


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


class DescribeImageTests(unittest.TestCase):
    def _fake_image_path(self):
        f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        f.write(b"fake-image-bytes")
        f.close()
        return f.name

    def test_ollama_provider_sends_images_field(self):
        service = AIService()
        service.set_provider("ollama")
        path = self._fake_image_path()

        with patch.object(
            service, "_call_ollama",
            return_value={"ok": True, "message": "a screenshot of a code editor", "action": "ai_chat"},
        ) as mock_call:
            response = service.describe_image(path)

        Path(path).unlink()
        mock_call.assert_called_once()
        messages = mock_call.call_args.args[0]
        self.assertEqual(messages[0]["role"], "user")
        self.assertIn("images", messages[0])
        self.assertTrue(messages[0]["images"][0])  # non-empty base64 string
        self.assertTrue(response["ok"])

    def test_ollama_non_vision_model_gives_a_clean_actionable_error(self):
        # Regression test: confirmed live that a non-vision model (e.g. deepseek-r1)
        # fails with an opaque "HTTP Error 500: Internal Server Error" unless this is
        # specifically detected and replaced with a clear, actionable message.
        service = AIService()
        service.set_provider("ollama")
        service.set_model("deepseek-r1:1.5b")
        path = self._fake_image_path()

        with patch.object(
            service, "_call_ollama",
            return_value={"ok": False, "message": "Ollama request failed: image input is not supported - hint: if this is unexpected, you may need to provide the mmproj", "action": None},
        ):
            response = service.describe_image(path)

        Path(path).unlink()
        self.assertFalse(response["ok"])
        self.assertIn("deepseek-r1:1.5b", response["message"])
        self.assertIn("vision-capable", response["message"])

    def test_openai_provider_sends_input_image_block(self):
        service = AIService()
        service.set_provider("openai")
        path = self._fake_image_path()

        with patch.object(
            service, "_call_openai",
            return_value={"ok": True, "message": "a screenshot of a code editor", "action": "ai_chat"},
        ) as mock_call:
            response = service.describe_image(path)

        Path(path).unlink()
        mock_call.assert_called_once()
        messages = mock_call.call_args.args[0]
        content_types = [block["type"] for block in messages[0]["content"]]
        self.assertIn("input_image", content_types)
        self.assertIn("input_text", content_types)
        self.assertTrue(response["ok"])

    def test_missing_file_returns_error_without_calling_provider(self):
        service = AIService()
        with patch.object(service, "_call_ollama") as mock_call, \
             patch.object(service, "_call_openai") as mock_call_openai:
            response = service.describe_image("/nonexistent/path/astra_test_image.png")

        self.assertFalse(response["ok"])
        mock_call.assert_not_called()
        mock_call_openai.assert_not_called()


class DescribeOllamaHttpErrorTests(unittest.TestCase):
    def test_unwraps_ollamas_doubly_json_encoded_error_body(self):
        # Real body captured live from Ollama when a non-vision model is sent an
        # image - the outer "error" field's value is itself a JSON-encoded string,
        # not a nested object.
        body = (
            b'{"error":"{\\"error\\":{\\"code\\":500,\\"message\\":'
            b'\\"image input is not supported - hint: if this is unexpected, '
            b'you may need to provide the mmproj\\",\\"type\\":\\"server_error\\"}}"}'
        )
        fake_error = MagicMock()
        fake_error.read.return_value = body
        self.assertEqual(
            _describe_ollama_http_error(fake_error),
            "image input is not supported - hint: if this is unexpected, you may need to provide the mmproj",
        )

    def test_falls_back_to_raw_body_for_a_flat_error_shape(self):
        fake_error = MagicMock()
        fake_error.read.return_value = json.dumps({"error": "model not found"}).encode()
        self.assertEqual(_describe_ollama_http_error(fake_error), "model not found")

    def test_falls_back_to_string_form_when_body_is_unreadable(self):
        fake_error = MagicMock()
        fake_error.read.side_effect = Exception("stream closed")
        fake_error.__str__.return_value = "HTTP Error 500: Internal Server Error"
        self.assertEqual(_describe_ollama_http_error(fake_error), "HTTP Error 500: Internal Server Error")


if __name__ == "__main__":
    unittest.main()
