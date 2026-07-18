import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.bridge import eel_bridge


class OnGestureTests(unittest.TestCase):
    @patch("astra.bridge.eel_bridge.eel")
    def test_dispatches_to_the_mapped_function_and_stays_silent(self, mock_eel):
        fake_action = MagicMock()
        with patch.dict(
            "astra.services.gesture_service.GESTURE_ACTIONS",
            {"Thumb_Up": (fake_action, "Volume turned up.")},
        ):
            eel_bridge._on_gesture("Thumb_Up")

        fake_action.assert_called_once_with()
        mock_eel.onGestureAction.assert_called_once_with("Volume turned up.")
        # Gestures never speak aloud - confirms they don't go through the
        # proactive-announcement path used by headphones/battery triggers.
        mock_eel.onProactiveAnnouncement.assert_not_called()

    @patch("astra.bridge.eel_bridge.eel")
    def test_unknown_gesture_is_ignored(self, mock_eel):
        eel_bridge._on_gesture("Not_A_Real_Gesture")
        mock_eel.onGestureAction.assert_not_called()


class OnFocusChangeTests(unittest.TestCase):
    @patch("astra.bridge.eel_bridge.eel")
    @patch("astra.services.system_control.run_shortcut")
    def test_transition_to_vscode_runs_dnd_on_shortcut(self, mock_run_shortcut, mock_eel):
        mock_run_shortcut.return_value = {"ok": True, "message": "Ran the 'Astra DND On' shortcut."}
        eel_bridge._on_focus_change("on")
        mock_run_shortcut.assert_called_once_with("Astra DND On")
        mock_eel.onGestureAction.assert_called_once_with("Ran the 'Astra DND On' shortcut.")
        # Silent, not spoken - toggling DND on every VS Code focus switch would be
        # far noisier spoken aloud than a gesture confirmation already is.
        mock_eel.onProactiveAnnouncement.assert_not_called()

    @patch("astra.bridge.eel_bridge.eel")
    @patch("astra.services.system_control.run_shortcut")
    def test_transition_away_from_vscode_runs_dnd_off_shortcut(self, mock_run_shortcut, mock_eel):
        mock_run_shortcut.return_value = {"ok": True, "message": "Ran the 'Astra DND Off' shortcut."}
        eel_bridge._on_focus_change("off")
        mock_run_shortcut.assert_called_once_with("Astra DND Off")
        mock_eel.onGestureAction.assert_called_once_with("Ran the 'Astra DND Off' shortcut.")


if __name__ == "__main__":
    unittest.main()
