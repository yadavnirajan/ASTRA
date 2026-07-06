import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import system_service as ss
from astra.services import system_control as sc


class OpenAppDynamicDiscoveryTests(unittest.TestCase):
    @patch("astra.services.system_service.subprocess.Popen")
    @patch("astra.services.system_service.find_app", return_value="FaceTime")
    def test_open_app_falls_back_to_dynamic_discovery(self, mock_find_app, mock_popen):
        # "facetime" is not in the static MAC_APPS dict, so this must come from discovery.
        response = ss.open_app("facetime")
        mock_find_app.assert_called_once_with("facetime")
        mock_popen.assert_called_once_with(["open", "-a", "FaceTime"])
        self.assertTrue(response["ok"])
        self.assertIn("FaceTime", response["message"])

    @patch("astra.services.system_service.subprocess.Popen")
    def test_open_app_prefers_static_dict_over_discovery(self, mock_popen):
        with patch("astra.services.system_service.find_app") as mock_find_app:
            response = ss.open_app("calculator")
            mock_find_app.assert_not_called()
        mock_popen.assert_called_once_with(["open", "-a", "Calculator"])
        self.assertTrue(response["ok"])

    @patch("astra.services.system_service.find_app", return_value=None)
    @patch("astra.services.system_service.search_apps", return_value=["Codex", "Claude"])
    def test_open_app_not_found_suggests_alternatives(self, mock_search, mock_find_app):
        # "xcodde" (not "xcode") - must not collide with the real static MAC_APPS entry.
        response = ss.open_app("xcodde")
        self.assertFalse(response["ok"])
        self.assertIn("Codex", response["message"])

    @patch("astra.services.system_service.find_app", return_value=None)
    @patch("astra.services.system_service.search_apps", return_value=[])
    def test_open_app_not_found_no_suggestions(self, mock_search, mock_find_app):
        response = ss.open_app("totally_unknown_app")
        self.assertFalse(response["ok"])
        self.assertIn("totally_unknown_app", response["message"])


class QuitAppDynamicDiscoveryTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    @patch("astra.services.system_control.find_app", return_value="FaceTime")
    def test_quit_app_falls_back_to_dynamic_discovery(self, mock_find_app, mock_run, mock_macos):
        response = sc.quit_app("facetime")
        mock_find_app.assert_called_once_with("facetime")
        mock_run.assert_called_once()
        self.assertTrue(response["ok"])
        self.assertIn("FaceTime", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control.find_app", return_value=None)
    @patch("astra.services.system_control.search_apps", return_value=["Codex"])
    def test_quit_app_not_found_suggests_alternatives(self, mock_search, mock_find_app, mock_macos):
        # "xcodde" (not "xcode") - must not collide with the real static MAC_APPS entry.
        with patch("astra.services.system_control._run") as mock_run:
            response = sc.quit_app("xcodde")
            mock_run.assert_not_called()
        self.assertFalse(response["ok"])
        self.assertIn("Codex", response["message"])


if __name__ == "__main__":
    unittest.main()
