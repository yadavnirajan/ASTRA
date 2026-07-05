import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.handlers import CommandHandler


class CommandHandlerTests(unittest.TestCase):
    def test_process_command_stream_opens_social_sites(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.open_site", return_value={"ok": True, "message": "Opening Facebook.", "action": "open_site"}) as open_site_mock, \
             patch("astra.commands.handlers.eel.finalizeStreamingReply", create=True) as finalize_mock:
            handler.process_command_stream("open facebook")

        open_site_mock.assert_called_once_with("facebook")
        finalize_mock.assert_called_once_with("Opening Facebook.", True)

    def test_process_command_stream_sends_search_suggestions(self):
        handler = CommandHandler()
        response = {
            "ok": False,
            "message": "I found these related files:",
            "action": "search_results",
            "suggestions": [{"name": "report.pdf", "path": "/tmp/report.pdf", "type": "file"}],
        }

        with patch("astra.commands.handlers.open_file", return_value=response) as open_file_mock, \
             patch("astra.commands.handlers.eel.finalizeStreamingReply", create=True) as finalize_mock, \
             patch("astra.commands.handlers.eel.showPathSuggestions", create=True) as show_suggestions_mock:
            handler.process_command_stream("open file report")

        open_file_mock.assert_called_once_with("report")
        finalize_mock.assert_called_once_with("I found these related files:", False)
        show_suggestions_mock.assert_called_once_with(response["suggestions"])


if __name__ == "__main__":
    unittest.main()
