import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import audio_route_service as ars


def _profiler_output(name, transport, is_default=True):
    item = {"_name": name, "coreaudio_device_transport": transport}
    if is_default:
        item["coreaudio_default_audio_output_device"] = "spaudio_yes"
    return json.dumps({"SPAudioDataType": [{"_items": [item]}]})


class GetDefaultOutputDeviceTests(unittest.TestCase):
    @patch("astra.services.audio_route_service.subprocess.run")
    def test_parses_default_device(self, mock_run):
        mock_run.return_value = MagicMock(stdout=_profiler_output("AirPods Pro", "coreaudio_device_type_bluetooth"))
        result = ars._get_default_output_device()
        self.assertEqual(result, {"name": "AirPods Pro", "transport": "coreaudio_device_type_bluetooth"})

    @patch("astra.services.audio_route_service.subprocess.run")
    def test_returns_none_when_no_default_flagged(self, mock_run):
        mock_run.return_value = MagicMock(stdout=_profiler_output("Some Device", "coreaudio_device_type_builtin", is_default=False))
        self.assertIsNone(ars._get_default_output_device())

    @patch("astra.services.audio_route_service.subprocess.run", side_effect=Exception("boom"))
    def test_returns_none_on_subprocess_failure(self, mock_run):
        self.assertIsNone(ars._get_default_output_device())

    @patch("astra.services.audio_route_service.subprocess.run")
    def test_returns_none_on_invalid_json(self, mock_run):
        mock_run.return_value = MagicMock(stdout="not json")
        self.assertIsNone(ars._get_default_output_device())


class CheckHeadphonesConnectedTests(unittest.TestCase):
    def setUp(self):
        ars._state = {"name": None, "transport": None, "initialized": False}

    @patch("astra.services.audio_route_service._get_default_output_device", return_value=None)
    def test_no_device_returns_none(self, mock_get):
        self.assertIsNone(ars.check_headphones_connected())

    @patch("astra.services.audio_route_service._get_default_output_device")
    def test_first_poll_never_fires_even_if_already_external(self, mock_get):
        # Headphones already connected before Astra launched must not be wrongly
        # announced as a fresh connection on the very first check.
        mock_get.return_value = {"name": "AirPods Pro", "transport": "coreaudio_device_type_bluetooth"}
        self.assertIsNone(ars.check_headphones_connected())

    @patch("astra.services.audio_route_service._get_default_output_device")
    def test_builtin_to_external_transition_fires(self, mock_get):
        mock_get.return_value = {"name": "MacBook Air Speakers", "transport": "coreaudio_device_type_builtin"}
        ars.check_headphones_connected()  # baseline

        mock_get.return_value = {"name": "AirPods Pro", "transport": "coreaudio_device_type_bluetooth"}
        self.assertEqual(ars.check_headphones_connected(), "AirPods Pro")

    @patch("astra.services.audio_route_service._get_default_output_device")
    def test_steady_state_external_does_not_refire(self, mock_get):
        mock_get.return_value = {"name": "MacBook Air Speakers", "transport": "coreaudio_device_type_builtin"}
        ars.check_headphones_connected()

        mock_get.return_value = {"name": "AirPods Pro", "transport": "coreaudio_device_type_bluetooth"}
        ars.check_headphones_connected()  # fires once
        self.assertIsNone(ars.check_headphones_connected())  # same device, steady state - no refire

    @patch("astra.services.audio_route_service._get_default_output_device")
    def test_disconnecting_headphones_does_not_fire(self, mock_get):
        mock_get.return_value = {"name": "MacBook Air Speakers", "transport": "coreaudio_device_type_builtin"}
        ars.check_headphones_connected()

        mock_get.return_value = {"name": "AirPods Pro", "transport": "coreaudio_device_type_bluetooth"}
        ars.check_headphones_connected()

        mock_get.return_value = {"name": "MacBook Air Speakers", "transport": "coreaudio_device_type_builtin"}
        self.assertIsNone(ars.check_headphones_connected())


if __name__ == "__main__":
    unittest.main()
