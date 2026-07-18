import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import battery_monitor_service as bms


def _pmset_output(percent, charging):
    state = "charging" if charging else "discharging"
    return f"Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t{percent}%; {state}; 0:00 remaining present: true\n"


class GetBatteryStateTests(unittest.TestCase):
    @patch("astra.services.battery_monitor_service.platform.system", return_value="Darwin")
    @patch("astra.services.battery_monitor_service.subprocess.run")
    def test_parses_discharging_battery(self, mock_run, mock_platform):
        mock_run.return_value = MagicMock(stdout=_pmset_output(12, charging=False))
        self.assertEqual(bms._get_battery_state(), {"percent": 12, "charging": False})

    @patch("astra.services.battery_monitor_service.platform.system", return_value="Darwin")
    @patch("astra.services.battery_monitor_service.subprocess.run")
    def test_parses_charging_battery(self, mock_run, mock_platform):
        mock_run.return_value = MagicMock(stdout=_pmset_output(45, charging=True))
        self.assertEqual(bms._get_battery_state(), {"percent": 45, "charging": True})

    @patch("astra.services.battery_monitor_service.platform.system", return_value="Darwin")
    @patch("astra.services.battery_monitor_service.subprocess.run")
    def test_returns_none_when_no_battery_present(self, mock_run, mock_platform):
        mock_run.return_value = MagicMock(stdout="No batteries available.\n")
        self.assertIsNone(bms._get_battery_state())

    @patch("astra.services.battery_monitor_service.platform.system", return_value="Darwin")
    @patch("astra.services.battery_monitor_service.subprocess.run", side_effect=Exception("boom"))
    def test_returns_none_on_subprocess_failure(self, mock_run, mock_platform):
        self.assertIsNone(bms._get_battery_state())

    @patch("astra.services.battery_monitor_service.platform.system", return_value="Windows")
    def test_returns_none_on_non_macos(self, mock_platform):
        self.assertIsNone(bms._get_battery_state())


class CheckBatteryLowTests(unittest.TestCase):
    def setUp(self):
        bms._state = {"notified": False}

    @patch("astra.services.battery_monitor_service._get_battery_state", return_value=None)
    def test_no_battery_returns_none(self, mock_get):
        self.assertIsNone(bms.check_battery_low())

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_fires_on_first_poll_if_already_low_and_discharging(self, mock_get):
        # Unlike audio_route_service's headphones check, a low battery is still worth
        # surfacing whenever discovered, even on the very first poll after startup.
        mock_get.return_value = {"percent": 10, "charging": False}
        self.assertEqual(bms.check_battery_low(), 10)

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_does_not_fire_above_threshold(self, mock_get):
        mock_get.return_value = {"percent": 50, "charging": False}
        self.assertIsNone(bms.check_battery_low())

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_does_not_fire_while_charging_even_if_low(self, mock_get):
        mock_get.return_value = {"percent": 5, "charging": True}
        self.assertIsNone(bms.check_battery_low())

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_does_not_refire_while_still_below_threshold(self, mock_get):
        mock_get.return_value = {"percent": 10, "charging": False}
        self.assertEqual(bms.check_battery_low(), 10)  # fires once

        mock_get.return_value = {"percent": 8, "charging": False}
        self.assertIsNone(bms.check_battery_low())  # still low, already notified

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_refires_after_crossing_back_above_threshold(self, mock_get):
        mock_get.return_value = {"percent": 10, "charging": False}
        self.assertEqual(bms.check_battery_low(), 10)

        mock_get.return_value = {"percent": 50, "charging": False}
        self.assertIsNone(bms.check_battery_low())  # back above threshold, resets

        mock_get.return_value = {"percent": 12, "charging": False}
        self.assertEqual(bms.check_battery_low(), 12)  # dropped low again - fires again

    @patch("astra.services.battery_monitor_service._get_battery_state")
    def test_refires_after_plugging_in_then_unplugging_while_still_low(self, mock_get):
        mock_get.return_value = {"percent": 10, "charging": False}
        self.assertEqual(bms.check_battery_low(), 10)

        mock_get.return_value = {"percent": 10, "charging": True}
        self.assertIsNone(bms.check_battery_low())  # plugged in, resets

        mock_get.return_value = {"percent": 10, "charging": False}
        self.assertEqual(bms.check_battery_low(), 10)  # unplugged again while still low - fires again


if __name__ == "__main__":
    unittest.main()
