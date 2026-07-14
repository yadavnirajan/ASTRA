import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.intent_parser import IntentParser


class IntentParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = IntentParser()

    def test_parses_open_command(self):
        result = self.parser.parse("open youtube")
        self.assertEqual(result["intent"], "open_site")
        self.assertEqual(result["target"], "youtube")

    def test_parses_common_social_site_commands(self):
        for site in ["facebook", "instagram"]:
            with self.subTest(site=site):
                result = self.parser.parse(f"open {site}")
                self.assertEqual(result["intent"], "open_site")
                self.assertEqual(result["target"], site)

    def test_parses_open_variants(self):
        variants = [
            "open my facebook",
            "go to facebook",
            "visit facebook.com",
            "open facebook.com",
            "open the instagram",
            "go to my instagram",
        ]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "open_site")
                # target may include .com for URL-like variants
                self.assertTrue("facebook" in result["target"] or "instagram" in result["target"])

    def test_open_prefers_installed_app_over_website(self):
        # Regression test: "whatsapp"/"spotify" exist in both SITES (web version) and
        # MAC_APPS (native app) - the native app should win since that's almost always
        # what a user means when they already have it installed.
        for name, target in [("whatsapp", "whatsapp"), ("wa", "whatsapp"), ("spotify", "spotify")]:
            with self.subTest(name=name):
                result = self.parser.parse(f"open {name}")
                self.assertEqual(result["intent"], "open_app")
                self.assertEqual(result["target"], target)

    def test_parses_time_request(self):
        result = self.parser.parse("what time is it")
        self.assertEqual(result["intent"], "time")

    def test_parses_reminder_request(self):
        result = self.parser.parse("remind me to call mom at 6 pm")
        self.assertEqual(result["intent"], "reminder")
        self.assertEqual(result["reminder_text"], "call mom at 6 pm")
        self.assertIsNone(result["reminder_time"])

    def test_parses_greeting(self):
        result = self.parser.parse("hello there")
        self.assertEqual(result["intent"], "greeting")

    def test_parses_creator_question(self):
        variants = ["who built you", "who built you ?", "Who is your creator?", "who made astra"]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "creator")

    def test_parses_identity_question_distinct_from_creator(self):
        # Regression test: "who are you" was previously misclassified (via the NLU fallback)
        # as a "creator" question and answered "I was built by <name>" instead of describing
        # what Astra is.
        variants = ["who are you", "who are you?", "what is your name", "tell me about yourself"]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "identity")

    def test_parses_wellbeing_question_distinct_from_identity(self):
        # Regression test: "how are you" was previously misclassified (via the NLU fallback)
        # as an "identity" question and answered with a robotic self-description instead of
        # a normal, friendly reply to a casual check-in.
        variants = ["how are you", "how are you?", "how are you doing", "are you okay"]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "wellbeing")

    def test_battery_questions_get_dedicated_battery_intent(self):
        # Regression test: the NLU classifier reliably (100% reproducible) confused battery
        # questions with "status" (Astra's own AI provider intent). Deterministic fast path
        # guarantees this is never LLM-dependent, and battery gets its own intent (not
        # folded into "system") so the reply is just the battery info, not a full rundown.
        variants = [
            "what is the battery percentage", "how much battery do I have",
            "battery status", "what is my battery level", "battery life remaining",
        ]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "battery")

    def test_open_battery_settings_not_swallowed_by_battery_system_check(self):
        result = self.parser.parse("open battery settings")
        self.assertEqual(result["intent"], "open_settings_pane")
        self.assertEqual(result["target"], "battery")

    def test_close_folder_prefix_and_suffix_phrasings(self):
        variants = [
            ("close folder downloads", "downloads"),
            ("close the folder downloads", "downloads"),
            ("close downloads folder", "downloads"),
            ("close the downloads folder", "downloads"),
            ("close my downloads folder", "downloads"),
        ]
        for text, expected_target in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "close_folder")
                self.assertEqual(result["target"], expected_target)

    def test_bare_close_folder_has_no_target(self):
        for text in ["close folder", "close the folder"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "close_folder")
                self.assertEqual(result["target"], "")

    def test_close_app_not_swallowed_by_close_folder_check(self):
        result = self.parser.parse("close photos")
        self.assertEqual(result["intent"], "quit_app")
        self.assertEqual(result["target"], "photos")

    def test_open_browser_variants_get_dedicated_intent(self):
        variants = [
            "open browser", "open the browser", "open my browser",
            "open default browser", "launch browser",
        ]
        for text in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "open_browser")

    def test_open_named_browser_is_open_app_not_open_browser(self):
        result = self.parser.parse("open chrome")
        self.assertEqual(result["intent"], "open_app")
        self.assertEqual(result["target"], "chrome")

    def test_close_settings_pane_quits_system_settings(self):
        # Panes aren't separate windows/apps in System Settings, so "closing" one just
        # means quitting the whole System Settings app.
        variants = [
            "close bluetooth settings", "close bluetooth preferences", "close wifi settings",
            "close the sound settings", "close my display settings", "close settings",
            "close system settings", "close preferences",
            # singular "setting"/"preference" must work too, not just plural
            "close bluetooth setting", "close bluetooth preference",
        ]
        for text in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "quit_app")
                self.assertEqual(result["target"], "system settings")

    def test_open_settings_pane_accepts_singular_setting(self):
        result = self.parser.parse("open bluetooth setting")
        self.assertEqual(result["intent"], "open_settings_pane")
        self.assertEqual(result["target"], "bluetooth")

    def test_play_song_trigger_phrases(self):
        variants = [
            "play a song", "can you play a song for me", "play music",
            "play some music", "play me a song", "play song",
        ]
        for text in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "play_song")

    def test_minimize_window_bare_and_with_target(self):
        variants = ["minimize", "minimize this", "minimize this window", "minimize the window"]
        for text in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "minimize_window")
                self.assertIsNone(result["target"])

        result = self.parser.parse("minimize photos")
        self.assertEqual(result["intent"], "minimize_window")
        self.assertEqual(result["target"], "photos")

    def test_minimize_and_maximize_resolve_aliases(self):
        # Regression test: "maximize vs code" was silently failing with "I could not
        # find an app called 'vs code'" even though "vs code" is a known ALIASES entry
        # (-> "vscode" -> MAC_APPS "Visual Studio Code") and "open vs code" already
        # worked fine - the window-management target extraction wasn't calling
        # resolve_alias() the way the existing quit/close parsing does.
        for text in ["minimize vs code", "maximize vs code", "minimise vs code", "maximise vs code"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["target"], "vscode")

    def test_minimize_and_maximize_accept_british_spelling(self):
        # Regression test: "minimise" (no deterministic match) was falling through to
        # the LLM classifier, which dropped the target entirely and caused Astra to
        # silently minimize whatever window happened to be frontmost instead of the
        # app the user actually named. British spelling must be handled deterministically.
        for text in ["minimise", "minimise this window"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "minimize_window")
                self.assertIsNone(result["target"])

        result = self.parser.parse("minimise safari")
        self.assertEqual(result["intent"], "minimize_window")
        self.assertEqual(result["target"], "safari")

        for text in ["maximise", "maximise this window"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "maximize_window")
                self.assertIsNone(result["target"])

        self.assertEqual(self.parser.parse("unmaximise")["intent"], "exit_fullscreen")

    def test_maximize_and_exit_fullscreen(self):
        for text in ["maximize", "full screen", "fullscreen"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "maximize_window")
                self.assertIsNone(result["target"])

        result = self.parser.parse("full screen chrome")
        self.assertEqual(result["intent"], "maximize_window")
        self.assertEqual(result["target"], "chrome")

        for text in ["exit full screen", "unmaximize", "leave full screen"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "exit_fullscreen")

    def test_close_window_is_distinct_from_close_folder_and_quit_app(self):
        for text in ["close this window", "close the window", "close window"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "close_window")

        # regression guard: must not be swallowed by the close_folder/quit_app catch-alls
        self.assertEqual(self.parser.parse("close photos")["intent"], "quit_app")
        self.assertEqual(self.parser.parse("close the downloads folder")["intent"], "close_folder")

    def test_switch_app_and_switch_to_named_app(self):
        for text in ["switch app", "next app", "cmd tab"]:
            with self.subTest(variant=text):
                self.assertEqual(self.parser.parse(text)["intent"], "switch_app")

        result = self.parser.parse("switch to chrome")
        self.assertEqual(result["intent"], "open_app")
        self.assertEqual(result["target"], "chrome")

    def test_media_control_phrases(self):
        cases = {
            "pause": "playpause", "play": "playpause", "resume": "playpause",
            "next song": "next", "skip": "next", "next track": "next",
            "previous song": "previous", "previous track": "previous",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "media_control")
                self.assertEqual(result["target"], expected_target)

        # regression guard: "play a song"/"play music" must still open something new,
        # not be swallowed by media_control's bare "play"
        self.assertEqual(self.parser.parse("play a song")["intent"], "play_song")
        self.assertEqual(self.parser.parse("play music")["intent"], "play_song")

    def test_type_text_dictation(self):
        cases = {
            "type hello world": "hello world",
            "type this: buy milk, eggs": "buy milk, eggs",
            "dictate this is a test": "this is a test",
            "dictate this: hello": "hello",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "type_text")
                self.assertEqual(result["target"], expected_target)

    def test_keyboard_action_phrases(self):
        cases = {
            "press enter": "enter", "press escape": "escape", "press tab": "tab",
            "shift tab": "shift_tab", "scroll up": "page_up", "scroll down": "page_down",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "keyboard_action")
                self.assertEqual(result["target"], expected_target)

    def test_brightness_phrases(self):
        result = self.parser.parse("brightness up")
        self.assertEqual(result["intent"], "brightness")
        self.assertEqual(result["target"], "up")

        result = self.parser.parse("dim the screen")
        self.assertEqual(result["intent"], "brightness")
        self.assertEqual(result["target"], "down")


if __name__ == "__main__":
    unittest.main()
