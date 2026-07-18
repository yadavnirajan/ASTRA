import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import preferences_service as prefs


class PreferencesServiceTests(unittest.TestCase):
    def setUp(self):
        self._tempdir = tempfile.TemporaryDirectory()
        self._original_preferences_file = prefs.PREFERENCES_FILE
        prefs.PREFERENCES_FILE = Path(self._tempdir.name) / "preferences.json"

    def tearDown(self):
        prefs.PREFERENCES_FILE = self._original_preferences_file
        self._tempdir.cleanup()

    def test_startup_sound_defaults_to_enabled_when_no_file_exists(self):
        self.assertTrue(prefs.get_startup_sound_enabled())

    def test_disabling_startup_sound_persists(self):
        prefs.set_startup_sound_enabled(False)
        self.assertFalse(prefs.get_startup_sound_enabled())

    def test_enabling_after_disabling_persists(self):
        prefs.set_startup_sound_enabled(False)
        prefs.set_startup_sound_enabled(True)
        self.assertTrue(prefs.get_startup_sound_enabled())

    def test_preference_survives_a_fresh_read(self):
        # Simulates a real app restart: a new process/module state re-reading the file.
        prefs.set_startup_sound_enabled(False)
        self.assertEqual(prefs._load()["startup_sound_enabled"], False)

    def test_corrupted_preferences_file_falls_back_to_default(self):
        prefs.PREFERENCES_FILE.parent.mkdir(parents=True, exist_ok=True)
        prefs.PREFERENCES_FILE.write_text("not valid json", encoding="utf-8")
        self.assertTrue(prefs.get_startup_sound_enabled())

    def test_unrelated_preferences_are_preserved_across_updates(self):
        # If other preferences get added to this file later, updating one key must
        # not silently wipe out the others.
        prefs._save({"startup_sound_enabled": True, "some_other_setting": "value"})
        prefs.set_startup_sound_enabled(False)
        data = prefs._load()
        self.assertEqual(data["startup_sound_enabled"], False)
        self.assertEqual(data["some_other_setting"], "value")


if __name__ == "__main__":
    unittest.main()
