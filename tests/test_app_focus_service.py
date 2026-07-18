import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import app_focus_service as afs


class GetFrontmostProcessNameTests(unittest.TestCase):
    @patch("astra.services.app_focus_service.subprocess.run")
    def test_parses_process_name(self, mock_run):
        mock_run.return_value = MagicMock(returncode=0, stdout="Code\n")
        self.assertEqual(afs._get_frontmost_process_name(), "Code")

    @patch("astra.services.app_focus_service.subprocess.run")
    def test_returns_none_on_nonzero_exit(self, mock_run):
        mock_run.return_value = MagicMock(returncode=1, stdout="")
        self.assertIsNone(afs._get_frontmost_process_name())

    @patch("astra.services.app_focus_service.subprocess.run", side_effect=Exception("boom"))
    def test_returns_none_on_subprocess_failure(self, mock_run):
        self.assertIsNone(afs._get_frontmost_process_name())


class CheckFocusChangeTests(unittest.TestCase):
    def setUp(self):
        afs._state = {"is_on_trigger_app": None}

    @patch("astra.services.app_focus_service._get_frontmost_process_name", return_value=None)
    def test_returns_none_when_process_name_unavailable(self, mock_get):
        self.assertIsNone(afs.check_focus_change())

    @patch("astra.services.app_focus_service._get_frontmost_process_name", return_value="Code")
    def test_fires_on_first_poll_if_already_on_vscode(self, mock_get):
        # Unlike audio_route_service's headphones check, VS Code already being
        # frontmost is a real, current condition worth acting on immediately - same
        # reasoning as the battery poller firing on its first poll.
        self.assertEqual(afs.check_focus_change(), "on")

    @patch("astra.services.app_focus_service._get_frontmost_process_name", return_value="Finder")
    def test_does_not_fire_on_first_poll_if_not_on_vscode(self, mock_get):
        self.assertIsNone(afs.check_focus_change())

    @patch("astra.services.app_focus_service._get_frontmost_process_name")
    def test_fires_off_when_transitioning_away_from_vscode(self, mock_get):
        mock_get.return_value = "Code"
        self.assertEqual(afs.check_focus_change(), "on")

        mock_get.return_value = "Safari"
        self.assertEqual(afs.check_focus_change(), "off")

    @patch("astra.services.app_focus_service._get_frontmost_process_name")
    def test_does_not_refire_while_staying_on_vscode(self, mock_get):
        mock_get.return_value = "Code"
        self.assertEqual(afs.check_focus_change(), "on")
        self.assertIsNone(afs.check_focus_change())

    @patch("astra.services.app_focus_service._get_frontmost_process_name")
    def test_does_not_refire_while_switching_between_non_vscode_apps(self, mock_get):
        mock_get.return_value = "Finder"
        self.assertIsNone(afs.check_focus_change())

        mock_get.return_value = "Safari"
        self.assertIsNone(afs.check_focus_change())

    @patch("astra.services.app_focus_service._get_frontmost_process_name")
    def test_fires_on_again_after_returning_to_vscode(self, mock_get):
        mock_get.return_value = "Code"
        self.assertEqual(afs.check_focus_change(), "on")

        mock_get.return_value = "Safari"
        self.assertEqual(afs.check_focus_change(), "off")

        mock_get.return_value = "Code"
        self.assertEqual(afs.check_focus_change(), "on")


if __name__ == "__main__":
    unittest.main()
