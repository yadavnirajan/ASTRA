import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import system_control as sc


class VolumeTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_sets_explicit_level(self, mock_run, mock_macos):
        response = sc.handle_volume("50")
        mock_run.assert_called_once()
        self.assertIn("50 percent", response["message"])
        self.assertTrue(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_mute(self, mock_run, mock_macos):
        response = sc.handle_volume("mute")
        mock_run.assert_called_once()
        self.assertIn("Muted", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_unmute(self, mock_run, mock_macos):
        response = sc.handle_volume("unmute")
        self.assertIn("Unmuted", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._get_current_volume", return_value=40)
    @patch("astra.services.system_control._run")
    def test_handle_volume_up_adjusts_relative_to_current(self, mock_run, mock_get, mock_macos):
        response = sc.handle_volume("up")
        self.assertIn("50 percent", response["message"])

    def test_handle_volume_empty_is_rejected(self):
        response = sc.handle_volume("")
        self.assertFalse(response["ok"])

    def test_handle_volume_unrecognized_is_rejected(self):
        response = sc.handle_volume("purple")
        self.assertFalse(response["ok"])


class DestructiveActionTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_power_action_restart_runs_expected_script(self, mock_run, mock_macos):
        response = sc.power_action("restart")
        args = mock_run.call_args.args[0]
        self.assertIn("restart", args[2])
        self.assertTrue(response["ok"])

    def test_power_action_unknown_action_rejected(self):
        with patch("astra.services.system_control._require_macos", return_value=None):
            response = sc.power_action("levitate")
            self.assertFalse(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_empty_trash_runs_applescript(self, mock_run, mock_macos):
        response = sc.empty_trash()
        mock_run.assert_called_once()
        self.assertTrue(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_lock_screen_uses_cgsession(self, mock_run, mock_macos):
        response = sc.lock_screen()
        args = mock_run.call_args.args[0]
        self.assertEqual(args[0], sc._CG_SESSION)
        self.assertTrue(response["ok"])


class AppAndSettingsTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_quit_known_app(self, mock_run, mock_macos):
        response = sc.quit_app("calculator")
        self.assertTrue(response["ok"])
        mock_run.assert_called_once()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_quit_unknown_app_rejected_without_shelling_out(self, mock_macos):
        with patch("astra.services.system_control._run") as mock_run:
            response = sc.quit_app("not_a_real_app")
            self.assertFalse(response["ok"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_open_settings_pane_falls_back_to_general(self, mock_macos):
        with patch("astra.services.system_control.subprocess.Popen") as mock_popen:
            response = sc.open_settings_pane("not_a_real_pane")
            self.assertTrue(response["ok"])
            opened_url = mock_popen.call_args.args[0][1]
            self.assertIn(sc.SETTINGS_PANES["general"], opened_url)


class ClipboardTests(unittest.TestCase):
    def test_copy_empty_text_rejected(self):
        response = sc.copy_to_clipboard("")
        self.assertFalse(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control.subprocess.run")
    def test_copy_pipes_text_to_pbcopy(self, mock_run, mock_macos):
        response = sc.copy_to_clipboard("hello world")
        self.assertTrue(response["ok"])
        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args.args[0], ["pbcopy"])
        self.assertEqual(mock_run.call_args.kwargs["input"], b"hello world")


if __name__ == "__main__":
    unittest.main()
