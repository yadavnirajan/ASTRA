import sys
import unittest
import tempfile
import os
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import system_service as ss


class SystemServicePathResolutionTests(unittest.TestCase):
    def test_resolve_bare_filename_in_search_locations(self):
        with tempfile.TemporaryDirectory() as td:
            # create a temp file and make the search locations only include this temp dir
            filename = "testfile_xyz.txt"
            path = os.path.join(td, filename)
            with open(path, "w") as f:
                f.write("hello")

            old_search = ss.SEARCH_LOCATIONS.copy()
            try:
                ss.SEARCH_LOCATIONS = [td]
                resolved = ss._resolve_path(filename)
                self.assertIsNotNone(resolved)
                self.assertTrue(resolved.endswith(filename))
            finally:
                ss.SEARCH_LOCATIONS = old_search

    def test_open_file_calls_open_on_resolved_path(self):
        with tempfile.TemporaryDirectory() as td:
            filename = "testopenfile.txt"
            path = os.path.join(td, filename)
            with open(path, "w") as f:
                f.write("data")

            old_search = ss.SEARCH_LOCATIONS.copy()
            try:
                ss.SEARCH_LOCATIONS = [td]
                with patch("astra.services.system_service.subprocess.Popen") as mock_popen:
                    resp = ss.open_file(filename)
                    mock_popen.assert_called_once()
                    self.assertTrue(resp["ok"])
            finally:
                ss.SEARCH_LOCATIONS = old_search

    def test_search_related_paths_finds_similar_names(self):
        with tempfile.TemporaryDirectory() as td:
            docs_dir = os.path.join(td, "Documents")
            os.makedirs(docs_dir)
            report_file = os.path.join(td, "quarterly_report.txt")
            with open(report_file, "w") as f:
                f.write("report")

            old_search = ss.SEARCH_LOCATIONS.copy()
            try:
                ss.SEARCH_LOCATIONS = [td]
                folder_matches = ss._search_related_paths("doc", path_type="folder", limit=5)
                file_matches = ss._search_related_paths("repor", path_type="file", limit=5)
                self.assertTrue(any("Documents" in item[2] for item in folder_matches))
                self.assertTrue(any("quarterly_report.txt" in item[2] for item in file_matches))
            finally:
                ss.SEARCH_LOCATIONS = old_search

    def test_open_file_shows_suggestions_for_fuzzy_matches(self):
        with tempfile.TemporaryDirectory() as td:
            report_file = os.path.join(td, "quarterly_report.txt")
            with open(report_file, "w") as f:
                f.write("report")

            old_search = ss.SEARCH_LOCATIONS.copy()
            try:
                ss.SEARCH_LOCATIONS = [td]
                with patch("astra.services.system_service.subprocess.Popen") as mock_popen:
                    response = ss.open_file("repor")
                    self.assertEqual(response["action"], "search_results")
                    self.assertGreaterEqual(len(response.get("suggestions", [])), 1)
                    mock_popen.assert_not_called()
            finally:
                ss.SEARCH_LOCATIONS = old_search

    def test_search_related_paths_ranks_exact_queries_first(self):
        with tempfile.TemporaryDirectory() as td:
            report_file = os.path.join(td, "quarterly_report.txt")
            with open(report_file, "w") as f:
                f.write("report")

            old_search = ss.SEARCH_LOCATIONS.copy()
            try:
                ss.SEARCH_LOCATIONS = [td]
                matches = ss._search_related_paths("quarterly report", path_type="file", limit=3)
                self.assertTrue(matches)
                self.assertEqual(os.path.basename(matches[0][2]), "quarterly_report.txt")
            finally:
                ss.SEARCH_LOCATIONS = old_search


class BatteryStatusTests(unittest.TestCase):
    def test_get_battery_status_returns_only_battery_info(self):
        pmset_output = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=123)\t82%; discharging; 3:45 remaining present: true\n"
        with patch("astra.services.system_service.platform.system", return_value="Darwin"), \
             patch("astra.services.system_service.subprocess.run") as mock_run:
            mock_run.return_value.stdout = pmset_output
            response = ss.get_battery_status()

        self.assertTrue(response["ok"])
        self.assertEqual(response["message"], "82% battery.")

    def test_get_battery_status_on_non_mac_is_graceful(self):
        with patch("astra.services.system_service.platform.system", return_value="Linux"):
            response = ss.get_battery_status()

        self.assertFalse(response["ok"])
        self.assertIn("macOS", response["message"])


if __name__ == "__main__":
    unittest.main()
