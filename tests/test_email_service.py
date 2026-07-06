import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import email_service as es


class EmailServiceValidationTests(unittest.TestCase):
    def test_send_rejects_missing_recipient(self):
        response = es.send_email("", "subject", "body")
        self.assertFalse(response["ok"])

    def test_send_rejects_invalid_email(self):
        response = es.send_email("not-an-email", "subject", "body")
        self.assertFalse(response["ok"])

    def test_draft_rejects_missing_recipient(self):
        response = es.create_draft("", "subject", "body")
        self.assertFalse(response["ok"])

    @patch("astra.services.email_service.CREDENTIALS_FILE")
    def test_send_reports_not_configured_when_credentials_missing(self, mock_creds_file):
        mock_creds_file.exists.return_value = False
        with patch("astra.services.email_service.GOOGLE_LIBS_AVAILABLE", True):
            response = es.send_email("someone@example.com", "hi", "body")
        self.assertFalse(response["ok"])
        self.assertIn("isn't set up", response["message"])

    def test_send_reports_missing_library_when_not_installed(self):
        with patch("astra.services.email_service.GOOGLE_LIBS_AVAILABLE", False):
            response = es.send_email("someone@example.com", "hi", "body")
        self.assertFalse(response["ok"])
        self.assertIn("isn't installed", response["message"])


class EmailServiceSendTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("astra.services.email_service.is_configured", return_value=True)
        self.addCleanup(patcher.stop)
        patcher.start()
        es._service_cache = None

    def tearDown(self):
        es._service_cache = None

    def test_send_email_calls_gmail_api(self):
        mock_service = MagicMock()
        with patch("astra.services.email_service._get_service", return_value=mock_service):
            response = es.send_email("someone@example.com", "Hello", "Test body")

        self.assertTrue(response["ok"])
        self.assertEqual(response["action"], "email_sent")
        mock_service.users.return_value.messages.return_value.send.assert_called_once()
        call_kwargs = mock_service.users.return_value.messages.return_value.send.call_args.kwargs
        self.assertEqual(call_kwargs["userId"], "me")
        self.assertIn("raw", call_kwargs["body"])

    def test_create_draft_calls_gmail_api(self):
        mock_service = MagicMock()
        with patch("astra.services.email_service._get_service", return_value=mock_service):
            response = es.create_draft("someone@example.com", "Hello", "Test body")

        self.assertTrue(response["ok"])
        self.assertEqual(response["action"], "draft_email")
        mock_service.users.return_value.drafts.return_value.create.assert_called_once()

    def test_send_email_propagates_api_failure(self):
        mock_service = MagicMock()
        mock_service.users.return_value.messages.return_value.send.return_value.execute.side_effect = Exception("quota exceeded")
        with patch("astra.services.email_service._get_service", return_value=mock_service):
            response = es.send_email("someone@example.com", "Hello", "Test body")

        self.assertFalse(response["ok"])
        self.assertIn("quota exceeded", response["message"])


class BuildRawMessageTests(unittest.TestCase):
    def test_build_raw_message_is_base64_encoded_mime(self):
        import base64

        raw = es._build_raw_message("to@example.com", "Subject line", "Body text")
        decoded = base64.urlsafe_b64decode(raw.encode()).decode()
        self.assertIn("to@example.com", decoded)
        self.assertIn("Subject line", decoded)
        self.assertIn("Body text", decoded)


if __name__ == "__main__":
    unittest.main()
