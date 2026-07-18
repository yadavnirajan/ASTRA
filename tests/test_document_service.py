import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import document_service as ds
from astra.services import system_service as ss


class ExtractTextTests(unittest.TestCase):
    def test_reads_plain_text_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "notes.txt"
            path.write_text("hello world", encoding="utf-8")

            text, error = ds.extract_text(str(path))
            self.assertIsNone(error)
            self.assertEqual(text, "hello world")

    def test_rejects_unsupported_extension(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "archive.zip"
            path.write_bytes(b"not really a zip")

            text, error = ds.extract_text(str(path))
            self.assertIsNone(text)
            self.assertIn(".zip", error)


class SummarizeFileTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._old_search_locations = ss.SEARCH_LOCATIONS.copy()
        ss.SEARCH_LOCATIONS = [self._tempdir.name]

    def tearDown(self):
        ss.SEARCH_LOCATIONS = self._old_search_locations
        self._tempdir.cleanup()

    def _make_ai_service(self, message="This document is about testing."):
        ai_service = MagicMock()
        ai_service.complete.return_value = {"ok": True, "message": message, "action": "ai_chat"}
        return ai_service

    def test_summarize_missing_query_rejected(self):
        response = ds.summarize_file("", self._make_ai_service())
        self.assertFalse(response["ok"])

    def test_summarize_file_not_found_suggests_alternatives(self):
        path = Path(self._tempdir.name) / "quarterly_report.txt"
        path.write_text("report content", encoding="utf-8")

        response = ds.summarize_file("report", self._make_ai_service())
        self.assertEqual(response["action"], "search_results")
        self.assertGreaterEqual(len(response.get("suggestions", [])), 1)

    def test_summarize_reads_and_calls_ai_service(self):
        path = Path(self._tempdir.name) / "notes.txt"
        path.write_text("Astra is a desktop assistant built with Python.", encoding="utf-8")

        ai_service = self._make_ai_service()
        response = ds.summarize_file("notes.txt", ai_service)

        self.assertTrue(response["ok"])
        self.assertIn("This document is about testing.", response["message"])
        ai_service.complete.assert_called_once()
        prompt_arg = ai_service.complete.call_args.args[1]
        self.assertIn("Astra is a desktop assistant", prompt_arg)

    def test_summarize_empty_file_rejected_without_calling_ai(self):
        path = Path(self._tempdir.name) / "empty.txt"
        path.write_text("", encoding="utf-8")

        ai_service = self._make_ai_service()
        response = ds.summarize_file("empty.txt", ai_service)

        self.assertFalse(response["ok"])
        ai_service.complete.assert_not_called()

    def test_summarize_propagates_ai_failure(self):
        path = Path(self._tempdir.name) / "notes.txt"
        path.write_text("some content", encoding="utf-8")

        ai_service = MagicMock()
        ai_service.complete.return_value = {"ok": False, "message": "Ollama request failed", "action": None}

        response = ds.summarize_file("notes.txt", ai_service)
        self.assertFalse(response["ok"])
        self.assertEqual(response["message"], "Ollama request failed")


class ListFolderTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._old_search_locations = ss.SEARCH_LOCATIONS.copy()
        ss.SEARCH_LOCATIONS = [self._tempdir.name]

    def tearDown(self):
        ss.SEARCH_LOCATIONS = self._old_search_locations
        self._tempdir.cleanup()

    def test_list_folder_shows_files_and_subfolders(self):
        base = Path(self._tempdir.name) / "downloads"
        base.mkdir()
        (base / "report.pdf").write_text("x", encoding="utf-8")
        (base / "subfolder").mkdir()

        response = ds.list_folder("downloads")
        self.assertTrue(response["ok"])
        self.assertIn("report.pdf", response["message"])
        self.assertIn("subfolder/", response["message"])

    def test_list_folder_empty(self):
        base = Path(self._tempdir.name) / "empty_dir"
        base.mkdir()

        response = ds.list_folder("empty_dir")
        self.assertTrue(response["ok"])
        self.assertIn("is empty", response["message"])

    def test_list_folder_not_found_suggests_alternatives(self):
        base = Path(self._tempdir.name) / "Documents"
        base.mkdir()

        response = ds.list_folder("docs")
        self.assertEqual(response["action"], "search_results")

    def test_list_folder_truncates_long_listings(self):
        base = Path(self._tempdir.name) / "many_files"
        base.mkdir()
        for i in range(30):
            (base / f"file_{i:02d}.txt").write_text("x", encoding="utf-8")

        response = ds.list_folder("many_files", limit=10)
        self.assertIn("more", response["message"])

    def test_list_folder_includes_a_concise_spoken_summary(self):
        # A long file listing reads awkwardly aloud verbatim - "speech" is a shorter,
        # spoken-only alternative pointing to the full listing shown in chat.
        base = Path(self._tempdir.name) / "downloads"
        base.mkdir()
        (base / "report.pdf").write_text("x", encoding="utf-8")
        (base / "notes.txt").write_text("x", encoding="utf-8")

        response = ds.list_folder("downloads")
        self.assertIn("2 items", response["speech"])
        self.assertNotIn("report.pdf", response["speech"])
        self.assertNotIn("notes.txt", response["speech"])


class SummarizeScreenTests(unittest.TestCase):
    @patch("astra.services.system_control.capture_screen_to_temp")
    def test_summarize_screen_cleans_up_temp_file_on_success(self, mock_capture):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "screen.png"
            path.write_bytes(b"fake")
            mock_capture.return_value = (str(path), None)

            ai_service = MagicMock()
            ai_service.describe_image.return_value = {"ok": True, "message": "A code editor is open.", "action": "ai_chat"}

            response = ds.summarize_screen(ai_service)

            self.assertTrue(response["ok"])
            self.assertEqual(response["action"], "summarize_screen")
            self.assertIn("code editor", response["message"])
            self.assertFalse(path.exists())

    @patch("astra.services.system_control.capture_screen_to_temp")
    def test_summarize_screen_cleans_up_temp_file_even_on_ai_failure(self, mock_capture):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "screen.png"
            path.write_bytes(b"fake")
            mock_capture.return_value = (str(path), None)

            ai_service = MagicMock()
            ai_service.describe_image.return_value = {"ok": False, "message": "AI request failed", "action": None}

            response = ds.summarize_screen(ai_service)

            self.assertFalse(response["ok"])
            self.assertFalse(path.exists())

    @patch("astra.services.system_control.capture_screen_to_temp")
    def test_summarize_screen_propagates_capture_failure(self, mock_capture):
        mock_capture.return_value = (None, {"ok": False, "message": "Could not take a screenshot: boom", "action": None})
        ai_service = MagicMock()

        response = ds.summarize_screen(ai_service)

        self.assertFalse(response["ok"])
        ai_service.describe_image.assert_not_called()


if __name__ == "__main__":
    unittest.main()
