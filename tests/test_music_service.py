import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import music_service as ms


class MusicServiceTests(unittest.TestCase):
    def test_play_song_rejects_empty_name(self):
        response = ms.play_song("   ")
        self.assertFalse(response["ok"])
        self.assertIn("song name", response["message"])

    @patch("astra.services.music_service._play_video")
    @patch("astra.services.music_service._find_first_video_id", return_value="dQw4w9WgXcQ")
    def test_play_song_plays_direct_video(self, mock_find, mock_play_video):
        response = ms.play_song("give me sunshine")
        mock_play_video.assert_called_once_with("dQw4w9WgXcQ")
        self.assertTrue(response["ok"])
        self.assertIn("give me sunshine", response["message"])

    @patch("astra.services.music_service._play_video")
    @patch("astra.services.music_service.webbrowser.open")
    @patch("astra.services.music_service._find_first_video_id", return_value=None)
    def test_play_song_falls_back_to_search_results_when_no_video_found(self, mock_find, mock_open, mock_play_video):
        # No specific video to play, so no playback to nudge.
        response = ms.play_song("some obscure query")
        opened_url = mock_open.call_args.args[0]
        self.assertIn("youtube.com/results", opened_url)
        mock_play_video.assert_not_called()
        self.assertTrue(response["ok"])
        self.assertIn("search results", response["message"])

    @patch("astra.services.music_service.urlopen")
    def test_find_first_video_id_parses_embedded_json(self, mock_urlopen):
        html = b'garbage {"videoId":"AIWBZbHyNpI"} more garbage {"videoId":"other11id"}'
        mock_urlopen.return_value.__enter__.return_value.read.return_value = html
        self.assertEqual(ms._find_first_video_id("give me sunshine"), "AIWBZbHyNpI")

    @patch("astra.services.music_service.urlopen", side_effect=Exception("network down"))
    def test_find_first_video_id_returns_none_on_network_failure(self, mock_urlopen):
        self.assertIsNone(ms._find_first_video_id("anything"))


class PlayVideoTests(unittest.TestCase):
    @patch("astra.services.music_service._nudge_playback")
    @patch("astra.services.music_service.time.sleep")
    @patch("astra.services.music_service.subprocess.run")
    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service.webbrowser.open")
    def test_play_video_opens_url_then_activates_and_nudges(
        self, mock_open, mock_platform, mock_bundle_id, mock_app_name, mock_run, mock_sleep, mock_nudge
    ):
        ms._play_video("dQw4w9WgXcQ")
        mock_open.assert_called_once_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1")
        activate_call_args = mock_run.call_args_list[0].args[0]
        self.assertIn("Safari", activate_call_args[2])
        mock_sleep.assert_called_once_with(ms._PLAYBACK_NUDGE_DELAY_SECONDS)
        mock_nudge.assert_called_once_with("Safari")

    @patch("astra.services.music_service._nudge_playback")
    @patch("astra.services.music_service.platform.system", return_value="Linux")
    @patch("astra.services.music_service.webbrowser.open")
    def test_play_video_skips_nudge_on_non_macos(self, mock_open, mock_platform, mock_nudge):
        ms._play_video("dQw4w9WgXcQ")
        mock_open.assert_called_once()
        mock_nudge.assert_not_called()


class NudgePlaybackTests(unittest.TestCase):
    @patch("astra.services.music_service.subprocess.run")
    @patch("astra.services.music_service._run_js_in_browser", return_value="playing")
    def test_nudge_playback_skips_keystroke_when_js_play_succeeds(self, mock_run_js, mock_run):
        # If the injected play() call actually started playback, sending the space
        # keystroke afterward would immediately toggle it back to paused.
        ms._nudge_playback("Safari")
        mock_run_js.assert_called_once()
        mock_run.assert_not_called()

    @patch("astra.services.music_service.subprocess.run")
    @patch("astra.services.music_service._run_js_in_browser", return_value="paused")
    def test_nudge_playback_sends_keystroke_when_still_paused(self, mock_run_js, mock_run):
        ms._nudge_playback("Safari")
        mock_run.assert_called_once()
        self.assertIn("keystroke", mock_run.call_args.args[0][2])

    @patch("astra.services.music_service.subprocess.run")
    @patch("astra.services.music_service._run_js_in_browser", return_value=None)
    def test_nudge_playback_sends_keystroke_when_js_unavailable(self, mock_run_js, mock_run):
        # "Allow JavaScript from Apple Events" off, or any other JS failure - fall back
        # to the plain keystroke rather than giving up entirely.
        ms._nudge_playback("Safari")
        mock_run.assert_called_once()


class RunJsInBrowserTests(unittest.TestCase):
    @patch("astra.services.music_service.subprocess.run")
    def test_uses_safari_dialect(self, mock_run):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "playing"
        result = ms._run_js_in_browser("Safari", "1+1")
        script = mock_run.call_args.args[0][2]
        self.assertIn('tell application "Safari"', script)
        self.assertIn("do JavaScript", script)
        self.assertEqual(result, "playing")

    @patch("astra.services.music_service.subprocess.run")
    def test_uses_chrome_dialect(self, mock_run):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "playing"
        ms._run_js_in_browser("Google Chrome", "1+1")
        script = mock_run.call_args.args[0][2]
        self.assertIn('tell application "Google Chrome"', script)
        self.assertIn("active tab javascript", script)

    def test_unknown_browser_returns_none(self):
        self.assertIsNone(ms._run_js_in_browser("Firefox", "1+1"))

    @patch("astra.services.music_service.subprocess.run", side_effect=Exception("JS not allowed"))
    def test_swallows_failures(self, mock_run):
        self.assertIsNone(ms._run_js_in_browser("Safari", "1+1"))


class MediaControlTests(unittest.TestCase):
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_playpause_uses_music_app_when_running(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Music"
        response = ms.play_pause()
        self.assertTrue(response["ok"])
        self.assertIn("Music", response["message"])
        script = mock_run_osascript.call_args.args[0]
        self.assertIn('tell application "Music" to playpause', script)

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running", return_value=True)
    def test_playpause_prefers_music_over_spotify(self, mock_running, mock_run_osascript, mock_platform):
        ms.play_pause()
        script = mock_run_osascript.call_args.args[0]
        self.assertIn("Music", script)

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_playpause_falls_back_to_spotify_when_music_not_running(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Spotify"
        response = ms.play_pause()
        self.assertIn("Spotify", response["message"])

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_playpause_falls_back_to_browser_keystroke(
        self, mock_running, mock_run_osascript, mock_platform, mock_bundle_id, mock_app_name
    ):
        mock_run_osascript.return_value = ""
        response = ms.play_pause()
        self.assertTrue(response["ok"])
        scripts = [call.args[0] for call in mock_run_osascript.call_args_list]
        self.assertTrue(any("activate" in s for s in scripts))
        self.assertTrue(any("keystroke" in s for s in scripts))

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript")
    @patch("astra.services.music_service._is_app_running", return_value=True)
    def test_playpause_ignores_music_app_running_idle_in_background(
        self, mock_running, mock_run_osascript, mock_platform, mock_bundle_id, mock_app_name
    ):
        # Regression test: Music.app being "running" doesn't mean anything is loaded
        # in it - confirmed live that a background-idle Music.app (player state
        # "stopped") silently swallowed pause/play commands meant for a browser tab.
        mock_run_osascript.side_effect = lambda script, timeout=5: "stopped" if "player state" in script else ""
        response = ms.play_pause()
        self.assertTrue(response["ok"])
        scripts = [call.args[0] for call in mock_run_osascript.call_args_list]
        self.assertFalse(any("playpause" in s and "Music" in s for s in scripts))
        self.assertTrue(any("keystroke" in s for s in scripts))

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value="paused")
    @patch("astra.services.music_service._run_osascript")
    @patch("astra.services.music_service._is_app_running", return_value=True)
    def test_pause_media_ignores_music_app_running_idle_in_background(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        mock_run_osascript.side_effect = lambda script, timeout=5: "stopped" if "player state" in script else ""
        response = ms.pause_media()
        self.assertTrue(response["ok"])
        mock_run_js.assert_called_once()

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value=None)
    @patch("astra.services.music_service._default_browser_bundle_id", return_value=None)
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_playpause_reports_nothing_playing_when_all_fail(
        self, mock_running, mock_platform, mock_bundle_id, mock_app_name
    ):
        response = ms.play_pause()
        self.assertFalse(response["ok"])
        self.assertIn("Nothing seems to be playing", response["message"])

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_next_track_dispatches_to_running_app(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Music"
        response = ms.next_track()
        self.assertTrue(response["ok"])
        script = mock_run_osascript.call_args.args[0]
        self.assertIn("next track", script)

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value=None)
    @patch("astra.services.music_service._default_browser_bundle_id", return_value=None)
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_next_track_reports_no_app_running(self, mock_running, mock_platform, mock_bundle_id, mock_app_name):
        response = ms.next_track()
        self.assertFalse(response["ok"])
        self.assertIn("No music app is running", response["message"])

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value="ok")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_next_track_navigates_to_sidebar_up_next_video(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        # Regression test: Shift+N (YouTube's own documented shortcut) was confirmed
        # live to sometimes jump to a different, unrelated video instead of the one
        # actually shown in the sidebar "up next" position - navigating straight to
        # that sidebar element's real href is deterministic instead.
        response = ms.next_track()
        self.assertTrue(response["ok"])
        js_code = mock_run_js.call_args.args[1]
        self.assertIn("ytd-watch-next-secondary-results-renderer", js_code)

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value="ok")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_previous_track_navigates_browser_history_back(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        # No reliable "previous video" concept exists outside a real playlist queue -
        # browser history back is the closest real equivalent.
        response = ms.previous_track()
        self.assertTrue(response["ok"])
        js_code = mock_run_js.call_args.args[1]
        self.assertIn("history.back()", js_code)

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_previous_track_dispatches_to_running_app(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Spotify"
        response = ms.previous_track()
        self.assertTrue(response["ok"])
        script = mock_run_osascript.call_args.args[0]
        self.assertIn("previous track", script)

    @patch("astra.services.music_service.platform.system", return_value="Linux")
    def test_media_control_unsupported_on_non_macos(self, mock_platform):
        response = ms.play_pause()
        self.assertFalse(response["ok"])
        self.assertIn("macOS only", response["message"])

    @patch("astra.services.music_service.subprocess.run")
    def test_is_app_running_parses_osascript_output(self, mock_run):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "true\n"
        self.assertTrue(ms._is_app_running("Music"))
        mock_run.return_value.stdout = "false\n"
        self.assertFalse(ms._is_app_running("Music"))

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_pause_media_uses_music_app_when_running(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Music"
        response = ms.pause_media()
        self.assertTrue(response["ok"])
        script = mock_run_osascript.call_args.args[0]
        self.assertIn('tell application "Music" to pause', script)

    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running")
    def test_resume_media_uses_music_app_when_running(self, mock_running, mock_run_osascript, mock_platform):
        mock_running.side_effect = lambda name: name == "Music"
        response = ms.resume_media()
        self.assertTrue(response["ok"])
        script = mock_run_osascript.call_args.args[0]
        self.assertIn('tell application "Music" to play', script)

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value="paused")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_pause_media_uses_browser_js_when_no_app_running(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        response = ms.pause_media()
        self.assertTrue(response["ok"])
        js_code = mock_run_js.call_args.args[1]
        self.assertIn("v.pause()", js_code)

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value="playing")
    @patch("astra.services.music_service._run_osascript", return_value="")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_resume_media_uses_browser_js_when_no_app_running(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        response = ms.resume_media()
        self.assertTrue(response["ok"])
        js_code = mock_run_js.call_args.args[1]
        self.assertIn("v.play()", js_code)

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._run_js_in_browser", return_value=None)
    @patch("astra.services.music_service._run_osascript")
    @patch("astra.services.music_service._is_app_running", return_value=False)
    def test_pause_media_falls_back_to_keystroke_when_js_unavailable(
        self, mock_running, mock_run_osascript, mock_run_js, mock_platform, mock_bundle_id, mock_app_name
    ):
        mock_run_osascript.return_value = ""
        response = ms.pause_media()
        self.assertTrue(response["ok"])
        scripts = [call.args[0] for call in mock_run_osascript.call_args_list]
        self.assertTrue(any("keystroke" in s for s in scripts))


class SkipAdTests(unittest.TestCase):
    # _run_js_in_browser is called up to 3 times per skip_ad(): (1) locate the player
    # to hover over, (2) locate the skip button, (3) re-check it's gone after clicking.
    PLAYER_RECT = "rect:16,68,880,495,1280,685"
    BUTTON_RECT = "rect:800,600,60,30,1280,685"

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._move_mouse_to")
    @patch("astra.services.music_service._click_at_screen_point")
    @patch("astra.services.music_service._run_js_in_browser")
    @patch("astra.services.music_service._run_osascript", return_value="0, 29, 1280, 766")
    def test_skip_ad_clicks_real_screen_position_and_verifies(
        self, mock_run_osascript, mock_run_js, mock_click, mock_move, mock_platform, mock_bundle_id, mock_app_name
    ):
        # A JS-synthesized click() was confirmed live to report success without
        # actually skipping the ad - a genuine OS-level click at the button's real
        # screen position (via Quartz) is required, and the button's disappearance is
        # re-checked afterward rather than trusting the click call not raising.
        mock_run_js.side_effect = [self.PLAYER_RECT, self.BUTTON_RECT, "no-ad:"]
        response = ms.skip_ad()
        self.assertTrue(response["ok"])
        self.assertIn("Skipped", response["message"])
        mock_move.assert_called_once()
        mock_click.assert_called_once()

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._move_mouse_to")
    @patch("astra.services.music_service._click_at_screen_point")
    @patch("astra.services.music_service._run_js_in_browser")
    @patch("astra.services.music_service._run_osascript", return_value="0, 29, 1280, 766")
    def test_skip_ad_reports_click_did_not_register(
        self, mock_run_osascript, mock_run_js, mock_click, mock_move, mock_platform, mock_bundle_id, mock_app_name
    ):
        # The button is still there after the click attempt (e.g. missing macOS
        # Accessibility permission for the process running Astra) - must not claim
        # success just because _click_at_screen_point didn't raise.
        mock_run_js.side_effect = [self.PLAYER_RECT, self.BUTTON_RECT, self.BUTTON_RECT]
        response = ms.skip_ad()
        self.assertFalse(response["ok"])
        self.assertIn("Accessibility", response["message"])

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._move_mouse_to")
    @patch("astra.services.music_service._run_js_in_browser")
    @patch("astra.services.music_service._run_osascript", return_value="0, 29, 1280, 766")
    def test_skip_ad_reports_no_skippable_ad(
        self, mock_run_osascript, mock_run_js, mock_move, mock_platform, mock_bundle_id, mock_app_name
    ):
        mock_run_js.side_effect = [self.PLAYER_RECT, "no-ad:Pause (k)|Mute (m)"]
        response = ms.skip_ad()
        self.assertFalse(response["ok"])
        self.assertIn("no skippable ad", response["message"])

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value="Safari")
    @patch("astra.services.music_service._default_browser_bundle_id", return_value="com.apple.safari")
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    @patch("astra.services.music_service._move_mouse_to")
    @patch("astra.services.music_service._run_js_in_browser", return_value=None)
    @patch("astra.services.music_service._run_osascript", return_value="0, 29, 1280, 766")
    def test_skip_ad_reports_js_unavailable(
        self, mock_run_osascript, mock_run_js, mock_move, mock_platform, mock_bundle_id, mock_app_name
    ):
        response = ms.skip_ad()
        self.assertFalse(response["ok"])

    @patch("astra.services.music_service._app_name_for_bundle_id", return_value=None)
    @patch("astra.services.music_service._default_browser_bundle_id", return_value=None)
    @patch("astra.services.music_service.platform.system", return_value="Darwin")
    def test_skip_ad_reports_no_browser_found(self, mock_platform, mock_bundle_id, mock_app_name):
        response = ms.skip_ad()
        self.assertFalse(response["ok"])
        self.assertIn("browser", response["message"])

    @patch("astra.services.music_service.platform.system", return_value="Linux")
    def test_skip_ad_unsupported_on_non_macos(self, mock_platform):
        response = ms.skip_ad()
        self.assertFalse(response["ok"])
        self.assertIn("macOS only", response["message"])


if __name__ == "__main__":
    unittest.main()
