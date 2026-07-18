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
    @patch("astra.services.system_service.subprocess.run")
    @patch("astra.services.system_service.find_app", return_value="FaceTime")
    def test_open_app_falls_back_to_dynamic_discovery(self, mock_find_app, mock_run):
        # "facetime" is not in the static MAC_APPS dict, so this must come from discovery.
        mock_run.return_value.returncode = 0
        response = ss.open_app("facetime")
        mock_find_app.assert_called_once_with("facetime")
        mock_run.assert_called_once_with(
            ["open", "-a", "FaceTime"], capture_output=True, text=True, timeout=10
        )
        self.assertTrue(response["ok"])
        self.assertIn("FaceTime", response["message"])

    @patch("astra.services.system_service.subprocess.run")
    def test_open_app_prefers_static_dict_over_discovery(self, mock_run):
        mock_run.return_value.returncode = 0
        with patch("astra.services.system_service.find_app") as mock_find_app:
            response = ss.open_app("calculator")
            mock_find_app.assert_not_called()
        mock_run.assert_called_once_with(
            ["open", "-a", "Calculator"], capture_output=True, text=True, timeout=10
        )
        self.assertTrue(response["ok"])

    @patch("astra.services.system_service.subprocess.run")
    def test_open_app_reports_failure_instead_of_claiming_success(self, mock_run):
        # Regression test: subprocess.Popen() never raises just because the launch
        # itself failed (app not found, damaged bundle, etc.) - it only reports
        # problems starting the "open" process itself. Astra was claiming "Opening
        # Google Chrome." even when the app never actually launched. Must check the
        # actual exit code/stderr from "open" and report failure truthfully.
        mock_run.return_value.returncode = 1
        mock_run.return_value.stderr = "Unable to find application named 'Calculator'"
        response = ss.open_app("calculator")
        self.assertFalse(response["ok"])
        self.assertIn("Calculator", response["message"])
        self.assertIn("Unable to find application", response["message"])

    @patch("astra.services.system_service.subprocess.run")
    def test_open_camera_resolves_to_photo_booth(self, mock_run):
        # Regression test: macOS has no app literally named "Camera" - it's "Photo
        # Booth" - so this was falling through to fuzzy matching, finding nothing
        # close enough, and suggesting unrelated apps instead of opening anything.
        mock_run.return_value.returncode = 0
        with patch("astra.services.system_service.find_app") as mock_find_app:
            response = ss.open_app("camera")
            mock_find_app.assert_not_called()
        mock_run.assert_called_once_with(
            ["open", "-a", "Photo Booth"], capture_output=True, text=True, timeout=10
        )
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


class OpenBrowserTests(unittest.TestCase):
    @patch("astra.services.system_service.open_app")
    @patch("astra.services.system_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.system_service._default_browser_bundle_id", return_value="com.apple.safari")
    def test_open_browser_delegates_to_open_app_with_resolved_name(
        self, mock_bundle_id, mock_app_name, mock_open_app
    ):
        mock_open_app.return_value = {"ok": True, "message": "Opening Safari.", "action": "open_app"}
        response = ss.open_browser()
        mock_open_app.assert_called_once_with("Safari")
        self.assertTrue(response["ok"])

    @patch("astra.services.system_service.subprocess.run")
    @patch("astra.services.system_service._app_name_for_bundle_id", return_value=None)
    @patch("astra.services.system_service._default_browser_bundle_id", return_value=None)
    def test_open_browser_falls_back_when_default_cannot_be_resolved(
        self, mock_bundle_id, mock_app_name, mock_run
    ):
        mock_run.return_value.returncode = 0
        response = ss.open_browser()
        mock_run.assert_called_once_with(
            ["open", "http://"], capture_output=True, text=True, timeout=10
        )
        self.assertTrue(response["ok"])

    def test_app_name_for_bundle_id_resolves_real_installed_app(self):
        # Uses the real filesystem scan (no mocking) against whatever's actually
        # installed - Safari ships with every Mac, so this is a safe, stable target.
        name = ss._app_name_for_bundle_id("com.apple.safari")
        self.assertEqual(name, "Safari")

    def test_app_name_for_bundle_id_returns_none_for_unknown_id(self):
        self.assertIsNone(ss._app_name_for_bundle_id("com.example.definitely-not-a-real-app"))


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
