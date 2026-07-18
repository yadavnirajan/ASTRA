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

    def test_open_camera_resolves_to_photo_booth(self):
        # Regression test: macOS has no app literally named "Camera" - it's "Photo
        # Booth" - so "open camera" was falling through to fuzzy app-name matching,
        # finding nothing close enough, and suggesting unrelated apps (Calendar,
        # Games, Numbers) instead of opening anything.
        result = self.parser.parse("open camera")
        self.assertEqual(result["intent"], "open_app")
        self.assertEqual(result["target"], "camera")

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

    def test_what_are_you_doing_is_distinct_from_identity(self):
        # Regression test: "what are you doing" was falling through to the NLU
        # classifier (not an exact identity_terms match), which misclassified it as
        # "identity" on the surface similarity of "what are you ___" - confirmed live,
        # answered "I am Astra, a desktop voice assistant..." instead of describing
        # its current activity.
        variants = ["what are you doing", "what are you doing?", "what're you doing", "whatcha doing", "what are you up to"]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "activity_status")

    def test_restart_my_mac_is_power_action(self):
        # Regression test: "restart my mac" (a very natural phrasing) wasn't in
        # restart_terms - only bare "restart"/"restart computer" were - so it fell
        # through to the NLU classifier instead of resolving deterministically.
        variants = ["restart my mac", "restart the mac", "reboot my mac"]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "power_action")
                self.assertEqual(result["target"], "restart")

    def test_forget_everything_clears_chat(self):
        # Regression test: "forget everything" wasn't in clear_terms and fell through
        # to the NLU classifier, which misclassified it as "system" (a general
        # computer-info question) instead of clearing the conversation.
        variants = ["forget everything", "forget this conversation", "forget our conversation"]
        for v in variants:
            with self.subTest(variant=v):
                self.assertEqual(self.parser.parse(v)["intent"], "clear_chat")

    def test_are_you_listening_is_distinct_from_wellbeing(self):
        # Regression test: "are you listening" was falling through to the NLU
        # classifier (not literal wellbeing phrasing like "how are you"/"are you okay"),
        # which misclassified it as "wellbeing" on the surface similarity of "are you
        # ___" - confirmed live, answered with a check-in reply instead of confirming
        # it was actually listening.
        variants = ["are you listening", "are you there", "can you hear me", "are you awake"]
        for v in variants:
            with self.subTest(variant=v):
                result = self.parser.parse(v)
                self.assertEqual(result["intent"], "listening_check")

        # must not be swallowed by the wellbeing exact-match check
        self.assertEqual(self.parser.parse("are you okay")["intent"], "wellbeing")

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

    def test_wifi_pane_accepts_hyphenated_spelling(self):
        # Regression test: "wi-fi" (with hyphen) wasn't recognized by the pane regex
        # (only "wifi" was) - "close wi-fi settings" fell through to the generic
        # close-app catch-all instead, which is ALSO deterministic, so it never got a
        # chance to reach the NLU fallback either - it just tried (and failed) to quit
        # a literal app named "wi-fi settings" instead of System Settings. Confirmed
        # live. "open wi-fi settings" happened to work by luck (fell through to NLU,
        # which guessed correctly) but must work deterministically too.
        result = self.parser.parse("close wi-fi settings")
        self.assertEqual(result["intent"], "quit_app")
        self.assertEqual(result["target"], "system settings")

        result = self.parser.parse("open wi-fi settings")
        self.assertEqual(result["intent"], "open_settings_pane")
        self.assertEqual(result["target"], "wifi")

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
                self.assertIsNone(result["target"])

    def test_fullscreen_no_space_accepts_a_named_app(self):
        # Regression test: "full screen chrome" (with a space) worked, but the equally
        # common one-word spelling "fullscreen chrome" wasn't matched by the maximize
        # regex (it only accepted "full screen" as two words when a target followed)
        # and fell through to chat instead.
        result = self.parser.parse("fullscreen safari")
        self.assertEqual(result["intent"], "maximize_window")
        self.assertEqual(result["target"], "safari")

    def test_exit_fullscreen_accepts_a_named_app(self):
        # Regression test: "exit full screen on safari" was falling through to the
        # NLU classifier (no deterministic match existed for a targeted phrasing at
        # all), which unreliably dropped the target - reproduced live, where the
        # command ended up targeting "whatever's frontmost" instead of Safari
        # specifically, and silently no-op'd. Must resolve deterministically.
        cases = {
            "exit full screen on safari": "safari",
            "exit full screen safari": "safari",
            "exit full screen for safari": "safari",
            "unmaximize safari": "safari",
            "unmaximise chrome": "chrome",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "exit_fullscreen")
                self.assertEqual(result["target"], expected_target)

        # filler phrasing ("this window") must not be treated as a literal app name
        result = self.parser.parse("exit full screen this window")
        self.assertEqual(result["intent"], "exit_fullscreen")
        self.assertIsNone(result["target"])

    def test_maximize_and_minimize_accept_on_for_connectors(self):
        self.assertEqual(self.parser.parse("maximize on chrome")["target"], "chrome")
        self.assertEqual(self.parser.parse("full screen on safari")["target"], "safari")
        self.assertEqual(self.parser.parse("minimize on photos")["target"], "photos")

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

    def test_switch_me_to_app_phrasing(self):
        # Regression test: "switch me to the vs code" fell through to the NLU
        # classifier (only the literal "switch to X" prefix was deterministically
        # handled, not "switch me/us to X") and got misclassified as the generic
        # switch_app (Cmd+Tab) intent instead of activating the named app - confirmed
        # live.
        cases = {
            "switch me to the vs code": "vscode",
            "switch me to vs code": "vscode",
            "switch us to safari": "safari",
            "switch to the vs code": "vscode",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "open_app")
                self.assertEqual(result["target"], expected_target)

        # "next app" phrasing must still trigger the generic app-cycling behavior,
        # not try to open a literal app named "next app"
        for text in ["switch me to next app", "switch us to next app"]:
            with self.subTest(variant=text):
                self.assertEqual(self.parser.parse(text)["intent"], "switch_app")

    def test_media_control_phrases(self):
        cases = {
            "pause": "pause", "pause it": "pause", "stop it": "pause",
            "play": "play", "resume": "play", "play it": "play",
            "next song": "next", "next track": "next", "skip track": "next",
            "previous song": "previous", "previous track": "previous",
            # "play next song" etc. previously fell through to the LLM classifier
            # (since it doesn't exact-match "next song"), which sometimes
            # misclassified it as play_song and played a random/unrelated track.
            "play next song": "next", "play next track": "next", "play next music": "next",
            "play the next song": "next", "play the next track": "next",
            "play previous song": "previous", "play previous track": "previous",
            "play previous music": "previous", "play the previous track": "previous",
            # "resume/play THE music" (definite article - referring to something
            # already playing, e.g. a paused YouTube video) previously fell through
            # to the LLM classifier and wasn't reliably resuming playback.
            "resume the music": "play", "resume the video": "play", "resume the song": "play",
            "play the music": "play", "play the song": "play", "play the video": "play",
            "continue the music": "play", "continue the video": "play",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "media_control")
                self.assertEqual(result["target"], expected_target)

        # regression guard: "play a song"/"play music" must still open something new
        # (indefinite article - nothing specific in mind), not be swallowed by
        # media_control's "play the ..." phrasing.
        self.assertEqual(self.parser.parse("play a song")["intent"], "play_song")

    def test_skip_ad_phrases(self):
        # Bare "skip" now targets the video-ad skip button, not next-track - "skip
        # track"/"next song" still cover advancing to the next song (see above).
        cases = ["skip", "skip ad", "skip the ad", "click skip", "click on skip", "press skip"]
        for text in cases:
            with self.subTest(variant=text):
                self.assertEqual(self.parser.parse(text)["intent"], "skip_ad")

    def test_desktop_and_spaces_phrases(self):
        cases = {
            "show desktop": "show_desktop", "take me to the desktop": "show_desktop",
            "minimize all windows": "show_desktop", "minimize all tabs": "show_desktop",
            # British spelling ("minimise", used elsewhere in this parser) and singular
            # "window"/"tab" - confirmed live these fell through to the "minimize <app>"
            # regex and were misread as a literal app named "all window"/"all tabs".
            "minimise all windows": "show_desktop", "minimise all tabs": "show_desktop",
            "minimise all window": "show_desktop", "minimise all tab": "show_desktop",
            "minimize all window": "show_desktop", "minimize all tab": "show_desktop",
            "open spotlight": "open_spotlight", "spotlight search": "open_spotlight",
            "mission control": "mission_control", "show all windows": "mission_control",
            "open launchpad": "open_launchpad", "launchpad": "open_launchpad",
            # Regression test: "close launchpad" previously fell through to the
            # generic "close <app>" pattern -> quit_app("launchpad"), which fails
            # since Launchpad/Spotlight/Mission Control are toggle overlays, not
            # apps with a literal name to quit - confirmed live it suggested
            # unrelated apps instead of just dismissing the overlay.
            "close spotlight": "close_spotlight", "dismiss spotlight": "close_spotlight",
            "close mission control": "close_mission_control",
            "close launchpad": "close_launchpad", "dismiss launchpad": "close_launchpad",
            "hide other apps": "hide_others", "hide others": "hide_others",
            "hide this app": "hide_app", "hide window": "hide_app",
            "new finder window": "new_finder_window", "open a new finder window": "new_finder_window",
        }
        for text, expected_intent in cases.items():
            with self.subTest(variant=text):
                self.assertEqual(self.parser.parse(text)["intent"], expected_intent)

    def test_switch_space_phrases(self):
        cases = {
            "next desktop": "next", "next space": "next", "switch to next desktop": "next",
            "previous desktop": "previous", "previous space": "previous", "last desktop": "previous",
        }
        for text, expected_target in cases.items():
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "switch_space")
                self.assertEqual(result["target"], expected_target)

    def test_force_quit_extracts_app_name(self):
        result = self.parser.parse("force quit photos")
        self.assertEqual(result["intent"], "force_quit")
        self.assertEqual(result["target"], "photos")

        result = self.parser.parse("force close safari")
        self.assertEqual(result["intent"], "force_quit")
        self.assertEqual(result["target"], "safari")

        # regression guard: must not collide with the existing graceful quit_app path
        self.assertEqual(self.parser.parse("quit photos")["intent"], "quit_app")
        self.assertEqual(self.parser.parse("close photos")["intent"], "quit_app")

    def test_summarize_screen_phrases(self):
        cases = [
            "what's on my screen", "whats on my screen", "what is on my screen",
            "summarize my screen", "summarize what's on my screen", "describe my screen",
            "what am i looking at",
        ]
        for text in cases:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "summarize_screen")
                self.assertNotIn("target", result)

        # regression guard: naming an actual file must still resolve to summarize_file,
        # not be swallowed by the screen-summary check.
        result = self.parser.parse("summarize report.pdf")
        self.assertEqual(result["intent"], "summarize_file")
        self.assertEqual(result["target"], "report.pdf")

    def test_summarize_screen_with_trailing_question_mark(self):
        # Regression test: the screen_summary_terms check compared against `normalized`
        # (which still has trailing punctuation) instead of `no_trailing_punct` (used by
        # every other exact-match intent check in this file) - "what's on my screen?"
        # with the natural trailing "?" fell through to chat instead of matching.
        for text in ["what's on my screen?", "what is on my screen?", "summarize my screen?"]:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "summarize_screen")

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

    def test_volume_status_phrases_get_dedicated_intent(self):
        # Regression test: "what is the volume percentage" had no deterministic match
        # at all (only set/adjust phrasing was handled), so it fell to the NLU
        # classifier, which misclassified it as a battery question - confirmed live.
        # "percentage" superficially pattern-matches "what is the battery percentage"
        # even though neither phrase mentions the other's subject.
        variants = [
            "what is the volume percentage", "what is the volume", "how loud is it",
            "current volume", "volume status", "check the volume",
        ]
        for text in variants:
            with self.subTest(variant=text):
                result = self.parser.parse(text)
                self.assertEqual(result["intent"], "volume_status")

    def test_volume_status_not_swallowed_by_battery_check(self):
        result = self.parser.parse("what is the volume percentage")
        self.assertNotEqual(result["intent"], "battery")

    def test_volume_set_commands_still_use_volume_intent_not_status(self):
        for text in ["volume up", "volume down", "mute", "volume to 50"]:
            with self.subTest(variant=text):
                self.assertEqual(self.parser.parse(text)["intent"], "volume")


if __name__ == "__main__":
    unittest.main()
