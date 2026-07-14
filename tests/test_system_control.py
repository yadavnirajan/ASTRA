import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import system_control as sc


class VolumeTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_sets_explicit_level(self, mock_run, mock_macos):
        response = sc.handle_volume("50")
        mock_run.assert_called_once()
        self.assertIn("50 percent", response["message"])
        self.assertTrue(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_mute(self, mock_run, mock_macos):
        response = sc.handle_volume("mute")
        mock_run.assert_called_once()
        self.assertIn("Muted", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_handle_volume_unmute(self, mock_run, mock_macos):
        response = sc.handle_volume("unmute")
        self.assertIn("Unmuted", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._get_current_volume", return_value=40)
    @patch("astra.services.system_control._run")
    def test_handle_volume_up_adjusts_relative_to_current(self, mock_run, mock_get, mock_macos):
        response = sc.handle_volume("up")
        self.assertIn("50 percent", response["message"])

    def test_handle_volume_empty_is_rejected(self):
        response = sc.handle_volume("")
        self.assertFalse(response["ok"])

    def test_handle_volume_unrecognized_is_rejected(self):
        response = sc.handle_volume("purple")
        self.assertFalse(response["ok"])


class DestructiveActionTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_power_action_restart_runs_expected_script(self, mock_run, mock_macos):
        response = sc.power_action("restart")
        args = mock_run.call_args.args[0]
        self.assertIn("restart", args[2])
        self.assertTrue(response["ok"])

    def test_power_action_unknown_action_rejected(self):
        with patch("astra.services.system_control._require_macos", return_value=None):
            response = sc.power_action("levitate")
            self.assertFalse(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_empty_trash_runs_applescript(self, mock_run, mock_macos):
        response = sc.empty_trash()
        mock_run.assert_called_once()
        self.assertTrue(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_lock_screen_uses_cgsession(self, mock_run, mock_macos):
        response = sc.lock_screen()
        args = mock_run.call_args.args[0]
        self.assertEqual(args[0], sc._CG_SESSION)
        self.assertTrue(response["ok"])


class AppAndSettingsTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_quit_known_app(self, mock_run, mock_macos):
        response = sc.quit_app("calculator")
        self.assertTrue(response["ok"])
        mock_run.assert_called_once()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_quit_unknown_app_rejected_without_shelling_out(self, mock_macos):
        with patch("astra.services.system_control._run") as mock_run:
            response = sc.quit_app("not_a_real_app")
            self.assertFalse(response["ok"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_quit_website_explains_it_is_not_an_app(self, mock_macos):
        # Regression test: "open youtube" opens a website (no matching native app), so
        # "close youtube" previously fell through to fuzzy app-matching and suggested
        # completely unrelated installed apps (e.g. Keynote, Notes). Must instead say
        # plainly that it's a website, not an app.
        with patch("astra.services.system_control._run") as mock_run, \
             patch("astra.services.system_control.search_apps") as mock_search:
            response = sc.quit_app("youtube")
            self.assertFalse(response["ok"])
            self.assertIn("website", response["message"])
            mock_run.assert_not_called()
            mock_search.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_open_settings_pane_falls_back_to_general(self, mock_macos):
        with patch("astra.services.system_control.subprocess.Popen") as mock_popen:
            response = sc.open_settings_pane("not_a_real_pane")
            self.assertTrue(response["ok"])
            opened_url = mock_popen.call_args.args[0][1]
            self.assertIn(sc.SETTINGS_PANES["general"], opened_url)


class CloseFolderTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_no_windows_open(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.stdout = ""
            response = sc.close_folder("downloads")
            self.assertFalse(response["ok"])
            self.assertIn("no folder windows open", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_closes_exact_name_match(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run, \
             patch("astra.services.system_control._run") as mock_close:
            mock_run.return_value.stdout = "Downloads, Documents"
            response = sc.close_folder("downloads")
            self.assertTrue(response["ok"])
            self.assertIn("Downloads", response["message"])
            mock_close.assert_called_once()
            self.assertIn('"Downloads"', mock_close.call_args.args[0][2])

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_strips_trailing_folder_word_from_target(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run, \
             patch("astra.services.system_control._run") as mock_close:
            mock_run.return_value.stdout = "Downloads"
            response = sc.close_folder("downloads folder")
            self.assertTrue(response["ok"])
            mock_close.assert_called_once()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_folder_not_found_lists_open_windows(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run, \
             patch("astra.services.system_control._run") as mock_close:
            mock_run.return_value.stdout = "Documents, Desktop"
            response = sc.close_folder("downloads")
            self.assertFalse(response["ok"])
            self.assertIn("Documents", response["message"])
            self.assertIn("Desktop", response["message"])
            mock_close.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_bare_close_folder_closes_frontmost_window(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run, \
             patch("astra.services.system_control._run") as mock_close:
            mock_run.return_value.stdout = "Documents"
            response = sc.close_folder(None)
            self.assertTrue(response["ok"])
            self.assertIn("Documents", response["message"])
            mock_close.assert_called_once()
            self.assertIn("window 1", mock_close.call_args.args[0][2])


class ProcessNameMatchingTests(unittest.TestCase):
    @patch("astra.services.system_control.subprocess.run")
    def test_matches_electron_app_short_process_name(self, mock_run):
        # Regression test: VS Code's .app display name is "Visual Studio Code" but its
        # actual System Events process name is just "Code" - "tell process" with the
        # display name fails with a confusing, unrelated-looking AppleScript error.
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "Finder, Code, Safari, Dock"
        self.assertEqual(sc._match_running_process("Visual Studio Code"), "Code")

    @patch("astra.services.system_control.subprocess.run")
    def test_returns_exact_match_unchanged(self, mock_run):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "Finder, Safari, Dock"
        self.assertEqual(sc._match_running_process("Safari"), "Safari")

    @patch("astra.services.system_control.subprocess.run")
    def test_falls_back_to_original_name_when_no_match(self, mock_run):
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "Finder, Dock"
        self.assertEqual(sc._match_running_process("Nonexistent App"), "Nonexistent App")

    @patch("astra.services.system_control.subprocess.run")
    def test_falls_back_when_process_list_unavailable(self, mock_run):
        mock_run.return_value.returncode = 1
        self.assertEqual(sc._match_running_process("Visual Studio Code"), "Visual Studio Code")


class WindowManagementTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._match_running_process", return_value="Code")
    def test_minimize_uses_real_process_name_for_electron_apps(self, mock_match, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.minimize_window("vscode")
            self.assertTrue(response["ok"])
            self.assertIn("Visual Studio Code", response["message"])
            script = mock_run.call_args.args[0][2]
            self.assertIn('process "Code"', script)
            self.assertNotIn('process "Visual Studio Code"', script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_minimize_frontmost_window(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.minimize_window(None)
            self.assertTrue(response["ok"])
            script = mock_run.call_args.args[0][2]
            self.assertIn("AXMinimized", script)
            self.assertIn("frontmost", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_minimize_exits_fullscreen_first_when_target_is_fullscreen(self, mock_macos):
        # Regression test: a window in native full screen (its own Space) has no
        # minimize control at all - macOS silently refuses to minimize it in that
        # state. "minimize safari" while Safari is full screen must exit full screen
        # first rather than silently doing nothing.
        with patch("astra.services.system_control.subprocess.run") as mock_run, \
             patch("astra.services.system_control.time.sleep") as mock_sleep:
            mock_run.side_effect = [
                MagicMock(returncode=0, stdout="Finder, Safari, Dock"),  # _match_running_process lookup
                MagicMock(returncode=0, stdout="true"),  # AXFullScreen get -> currently fullscreen
                MagicMock(returncode=0, stdout=""),  # AXFullScreen set to false
                MagicMock(returncode=0, stdout=""),  # AXMinimized set to true
            ]
            response = sc.minimize_window("safari")
            self.assertTrue(response["ok"])
            self.assertIn("Exited full screen and minimized", response["message"])
            mock_sleep.assert_called_once()
            scripts = [call.args[0][2] for call in mock_run.call_args_list]
            self.assertTrue(any("AXFullScreen" in s and "false" in s for s in scripts))
            self.assertTrue(any("AXMinimized" in s and "true" in s for s in scripts))

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_minimize_named_app(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.minimize_window("photos")
            self.assertTrue(response["ok"])
            self.assertIn("Photos", response["message"])
            script = mock_run.call_args.args[0][2]
            self.assertIn('process "Photos"', script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_minimize_unknown_app_rejected_without_shelling_out(self, mock_macos):
        with patch("astra.services.system_control.find_app", return_value=None), \
             patch("astra.services.system_control.subprocess.run") as mock_run:
            response = sc.minimize_window("not_a_real_app")
            self.assertFalse(response["ok"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_minimize_reports_no_open_window(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 1
            mock_run.return_value.stderr = "Can't get window 1 of process \"Finder\". Invalid index. (-1719)"
            response = sc.minimize_window(None)
            self.assertFalse(response["ok"])
            self.assertIn("does not have an open window", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_maximize_sets_fullscreen_true(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.set_fullscreen(None, enabled=True)
            self.assertTrue(response["ok"])
            script = mock_run.call_args.args[0][2]
            self.assertIn("AXFullScreen", script)
            self.assertIn("to true", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_exit_fullscreen_sets_fullscreen_false(self, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.set_fullscreen(None, enabled=False)
            self.assertTrue(response["ok"])
            script = mock_run.call_args.args[0][2]
            self.assertIn("to false", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=False)
    @patch("astra.services.system_control._run")
    def test_close_window_sends_cmd_w(self, mock_run, mock_frontmost, mock_macos):
        response = sc.close_window()
        self.assertTrue(response["ok"])
        script = mock_run.call_args.args[0][2]
        self.assertIn('"w"', script)
        self.assertIn("command down", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_switch_to_next_app_sends_cmd_tab(self, mock_run, mock_macos):
        response = sc.switch_to_next_app()
        self.assertTrue(response["ok"])
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 48", script)
        self.assertIn("command down", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_minimize_bare_refuses_when_astra_is_frontmost(self, mock_frontmost, mock_macos):
        # Regression test: Astra can run inside a browser sharing its process name with
        # the user's regular browser windows (e.g. Google Chrome in app mode) - bare
        # "minimize"/"maximize"/"close window" (no app named) must not silently act on
        # Astra's own window just because it's frontmost right after being spoken to.
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            response = sc.minimize_window(None)
            self.assertFalse(response["ok"])
            self.assertIn("which app", response["message"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_fullscreen_bare_refuses_when_astra_is_frontmost(self, mock_frontmost, mock_macos):
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            response = sc.set_fullscreen(None, enabled=True)
            self.assertFalse(response["ok"])
            self.assertIn("which app", response["message"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_exit_fullscreen_bare_resolves_via_single_fullscreen_app(self, mock_frontmost, mock_macos):
        # Even while Astra is frontmost (ambiguous in general), a bare "exit full
        # screen" can still be resolved unambiguously when there's exactly one
        # fullscreen app system-wide - no need to make the user name it.
        with patch("astra.services.system_control._find_fullscreen_processes", return_value=["Safari"]), \
             patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            mock_run.return_value.stdout = "Finder, Safari, Dock"
            response = sc.set_fullscreen(None, enabled=False)
            self.assertTrue(response["ok"])
            self.assertIn("Safari", response["message"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_exit_fullscreen_bare_still_refuses_with_multiple_fullscreen_apps(self, mock_frontmost, mock_macos):
        with patch("astra.services.system_control._find_fullscreen_processes", return_value=["Safari", "Preview"]), \
             patch("astra.services.system_control.subprocess.run") as mock_run:
            response = sc.set_fullscreen(None, enabled=False)
            self.assertFalse(response["ok"])
            self.assertIn("which app", response["message"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_close_window_refuses_when_astra_is_frontmost(self, mock_frontmost, mock_macos):
        with patch("astra.services.system_control._run") as mock_run:
            response = sc.close_window()
            self.assertFalse(response["ok"])
            mock_run.assert_not_called()

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._is_astra_frontmost", return_value=True)
    def test_minimize_named_app_still_works_when_astra_is_frontmost(self, mock_frontmost, mock_macos):
        # The guard only applies to bare (no app named) commands - naming an app is
        # always unambiguous regardless of what's currently frontmost.
        with patch("astra.services.system_control.subprocess.run") as mock_run:
            mock_run.return_value.returncode = 0
            response = sc.minimize_window("photos")
            self.assertTrue(response["ok"])

    @patch("astra.services.system_control.subprocess.run")
    def test_is_astra_frontmost_checks_active_tab_url(self, mock_run):
        # Regression test: checking the window TITLE alone ("Astra") previously
        # produced a false positive whenever some unrelated window (e.g. a VS Code or
        # Terminal window with this project folder open) happened to share that exact
        # title - confirmed live. Eel's own local URL is a far more specific signal
        # that can't collide with an unrelated app/window.
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "http://localhost:8000/index.html\n"
        self.assertTrue(sc._is_astra_frontmost())
        mock_run.return_value.stdout = "https://github.com/\n"
        self.assertFalse(sc._is_astra_frontmost())
        mock_run.return_value.stdout = ""  # frontmost app isn't Chrome at all
        self.assertFalse(sc._is_astra_frontmost())


class DictationTests(unittest.TestCase):
    def test_type_text_rejects_empty(self):
        response = sc.type_text("   ")
        self.assertFalse(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_type_text_sends_keystroke(self, mock_run, mock_macos):
        response = sc.type_text("hello world")
        self.assertTrue(response["ok"])
        script = mock_run.call_args.args[0][2]
        self.assertIn("hello world", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_type_text_escapes_quotes_and_backslashes(self, mock_run, mock_macos):
        sc.type_text('say "hi" and \\ this')
        script = mock_run.call_args.args[0][2]
        self.assertIn('\\"hi\\"', script)
        self.assertIn("\\\\", script)


class KeyboardActionTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_press_enter(self, mock_run, mock_macos):
        response = sc.press_key("enter")
        self.assertTrue(response["ok"])
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 36", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_press_shift_tab(self, mock_run, mock_macos):
        sc.press_key("shift_tab")
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 48", script)
        self.assertIn("shift down", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_press_page_down_for_scroll(self, mock_run, mock_macos):
        sc.press_key("page_down")
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 121", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    def test_press_unknown_key_rejected(self, mock_macos):
        with patch("astra.services.system_control._run") as mock_run:
            response = sc.press_key("banana")
            self.assertFalse(response["ok"])
            mock_run.assert_not_called()


class BrightnessTests(unittest.TestCase):
    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_brightness_up(self, mock_run, mock_macos):
        response = sc.adjust_brightness("up")
        self.assertTrue(response["ok"])
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 144", script)

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control._run")
    def test_brightness_down(self, mock_run, mock_macos):
        sc.adjust_brightness("down")
        script = mock_run.call_args.args[0][2]
        self.assertIn("key code 145", script)


class ClipboardTests(unittest.TestCase):
    def test_copy_empty_text_rejected(self):
        response = sc.copy_to_clipboard("")
        self.assertFalse(response["ok"])

    @patch("astra.services.system_control._require_macos", return_value=None)
    @patch("astra.services.system_control.subprocess.run")
    def test_copy_pipes_text_to_pbcopy(self, mock_run, mock_macos):
        response = sc.copy_to_clipboard("hello world")
        self.assertTrue(response["ok"])
        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args.args[0], ["pbcopy"])
        self.assertEqual(mock_run.call_args.kwargs["input"], b"hello world")


class NotifyTests(unittest.TestCase):
    @patch("astra.services.system_control.platform.system", return_value="Darwin")
    @patch("astra.services.system_control.subprocess.run")
    def test_notify_runs_osascript_with_message_and_title(self, mock_run, mock_platform):
        sc.notify("Listening...", title="Astra")
        mock_run.assert_called_once()
        script = mock_run.call_args.args[0][2]
        self.assertIn("Listening...", script)
        self.assertIn("Astra", script)

    @patch("astra.services.system_control.platform.system", return_value="Darwin")
    @patch("astra.services.system_control.subprocess.run")
    def test_notify_escapes_quotes_to_avoid_breaking_the_script(self, mock_run, mock_platform):
        sc.notify('he said "hi"', title="Astra")
        script = mock_run.call_args.args[0][2]
        self.assertNotIn('"hi"', script)
        self.assertIn("'hi'", script)

    @patch("astra.services.system_control.platform.system", return_value="Darwin")
    @patch("astra.services.system_control.subprocess.run", side_effect=Exception("boom"))
    def test_notify_swallows_failures(self, mock_run, mock_platform):
        sc.notify("hello")  # must not raise

    @patch("astra.services.system_control.platform.system", return_value="Windows")
    @patch("astra.services.system_control.subprocess.run")
    def test_notify_is_noop_on_non_macos(self, mock_run, mock_platform):
        sc.notify("hello")
        mock_run.assert_not_called()


class WakeOverlayTests(unittest.TestCase):
    @patch("astra.services.system_control.platform.system", return_value="Darwin")
    @patch("astra.services.system_control.subprocess.Popen")
    def test_show_wake_overlay_spawns_the_overlay_script(self, mock_popen, mock_platform):
        sc.show_wake_overlay()
        mock_popen.assert_called_once()
        args = mock_popen.call_args.args[0]
        self.assertEqual(args[0], sc.sys.executable)
        self.assertIn("wake_overlay.py", args[1])

    @patch("astra.services.system_control.platform.system", return_value="Darwin")
    @patch("astra.services.system_control.subprocess.Popen", side_effect=Exception("boom"))
    def test_show_wake_overlay_swallows_failures(self, mock_popen, mock_platform):
        sc.show_wake_overlay()  # must not raise

    @patch("astra.services.system_control.platform.system", return_value="Windows")
    @patch("astra.services.system_control.subprocess.Popen")
    def test_show_wake_overlay_is_noop_on_non_macos(self, mock_popen, mock_platform):
        sc.show_wake_overlay()
        mock_popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
