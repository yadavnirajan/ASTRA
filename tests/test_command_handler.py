import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.commands.handlers import CommandHandler


class CommandHandlerTests(unittest.TestCase):
    def test_process_command_stream_opens_social_sites(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.open_site", return_value={"ok": True, "message": "Opening Facebook.", "action": "open_site"}) as open_site_mock, \
             patch("astra.commands.handlers.eel.finalizeStreamingReply", create=True) as finalize_mock:
            handler.process_command_stream("open facebook")

        open_site_mock.assert_called_once_with("facebook")
        finalize_mock.assert_called_once_with("Opening Facebook.", True, "open_site")

    def test_process_command_stream_sends_search_suggestions(self):
        handler = CommandHandler()
        response = {
            "ok": False,
            "message": "I found these related files:",
            "action": "search_results",
            "suggestions": [{"name": "report.pdf", "path": "/tmp/report.pdf", "type": "file"}],
        }

        with patch("astra.commands.handlers.open_file", return_value=response) as open_file_mock, \
             patch("astra.commands.handlers.eel.finalizeStreamingReply", create=True) as finalize_mock, \
             patch("astra.commands.handlers.eel.showPathSuggestions", create=True) as show_suggestions_mock:
            handler.process_command_stream("open file report")

        open_file_mock.assert_called_once_with("report")
        finalize_mock.assert_called_once_with("I found these related files:", False, "search_results")
        show_suggestions_mock.assert_called_once_with(response["suggestions"])

    def test_battery_question_dispatches_to_battery_only_not_full_system_info(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.get_battery_status", return_value={"ok": True, "message": "82% battery.", "action": None}) as battery_mock, \
             patch("astra.commands.handlers.get_system_info") as system_info_mock:
            response = handler.process_command("what is the battery percentage")

        battery_mock.assert_called_once_with()
        system_info_mock.assert_not_called()
        self.assertEqual(response["message"], "82% battery.")

    def test_open_browser_dispatches_without_target(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.open_browser", return_value={"ok": True, "message": "Opening Safari.", "action": "open_app"}) as open_browser_mock:
            response = handler.process_command("open browser")

        open_browser_mock.assert_called_once_with()
        self.assertTrue(response["ok"])

    def test_close_folder_dispatches_with_target(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.close_folder", return_value={"ok": True, "message": "Closed the Downloads folder window.", "action": "close_folder"}) as close_folder_mock:
            response = handler.process_command("close the downloads folder")

        close_folder_mock.assert_called_once_with("downloads")
        self.assertTrue(response["ok"])

    def test_minimize_window_dispatches_with_target(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.minimize_window", return_value={"ok": True, "message": "Minimized Photos.", "action": "minimize_window"}) as minimize_mock:
            response = handler.process_command("minimize photos")

        minimize_mock.assert_called_once_with("photos")
        self.assertTrue(response["ok"])

    def test_maximize_window_dispatches_enabled_true(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.set_fullscreen", return_value={"ok": True, "message": "Full screen.", "action": "maximize_window"}) as fullscreen_mock:
            handler.process_command("full screen")

        fullscreen_mock.assert_called_once_with(None, enabled=True)

    def test_exit_fullscreen_dispatches_enabled_false(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.set_fullscreen", return_value={"ok": True, "message": "Exited.", "action": "exit_fullscreen"}) as fullscreen_mock:
            handler.process_command("exit full screen")

        fullscreen_mock.assert_called_once_with(None, enabled=False)

    def test_close_window_dispatch(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.close_window", return_value={"ok": True, "message": "Closed the window.", "action": "close_window"}) as close_window_mock:
            response = handler.process_command("close this window")

        close_window_mock.assert_called_once_with()
        self.assertTrue(response["ok"])

    def test_switch_app_dispatch(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.switch_to_next_app", return_value={"ok": True, "message": "Switched.", "action": "switch_app"}) as switch_mock:
            response = handler.process_command("switch app")

        switch_mock.assert_called_once_with()
        self.assertTrue(response["ok"])

    def test_media_control_dispatches_playpause_next_and_previous(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.play_pause", return_value={"ok": True, "message": "Toggled.", "action": "media_control"}) as playpause_mock, \
             patch("astra.commands.handlers.next_track") as next_mock, \
             patch("astra.commands.handlers.previous_track") as previous_mock:
            handler.process_command("pause")

        playpause_mock.assert_called_once_with()
        next_mock.assert_not_called()
        previous_mock.assert_not_called()

        with patch("astra.commands.handlers.next_track", return_value={"ok": True, "message": "Skipped.", "action": "media_control"}) as next_mock, \
             patch("astra.commands.handlers.play_pause") as playpause_mock:
            handler.process_command("next song")

        next_mock.assert_called_once_with()
        playpause_mock.assert_not_called()

        with patch("astra.commands.handlers.previous_track", return_value={"ok": True, "message": "Went back.", "action": "media_control"}) as previous_mock, \
             patch("astra.commands.handlers.play_pause") as playpause_mock:
            handler.process_command("previous track")

        previous_mock.assert_called_once_with()
        playpause_mock.assert_not_called()

    def test_type_text_dispatches_with_dictated_text(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.type_text", return_value={"ok": True, "message": 'Typed "hello world".', "action": "type_text"}) as type_text_mock:
            response = handler.process_command("type hello world")

        type_text_mock.assert_called_once_with("hello world")
        self.assertTrue(response["ok"])

    def test_keyboard_action_dispatch(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.press_key", return_value={"ok": True, "message": "Pressed enter.", "action": "keyboard_action"}) as press_key_mock:
            response = handler.process_command("press enter")

        press_key_mock.assert_called_once_with("enter")
        self.assertTrue(response["ok"])

    def test_brightness_dispatch(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.adjust_brightness", return_value={"ok": True, "message": "Brightness turned up.", "action": "brightness"}) as brightness_mock:
            response = handler.process_command("brightness up")

        brightness_mock.assert_called_once_with("up")
        self.assertTrue(response["ok"])

    def test_destructive_action_asks_for_confirmation_first(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.power_action") as power_action_mock:
            response = handler.process_command("shut down")

        power_action_mock.assert_not_called()
        self.assertIn("confirm", response["message"].lower())
        self.assertIsNotNone(handler.pending_confirmation)
        self.assertEqual(handler.pending_confirmation["intent"], "power_action")
        self.assertEqual(handler.pending_confirmation["target"], "shut down")

    def test_confirming_pending_action_executes_it(self):
        handler = CommandHandler()
        handler.process_command("shut down")

        with patch(
            "astra.commands.handlers.power_action",
            return_value={"ok": True, "message": "Okay, I'm going to shut down now.", "action": "power_action"},
        ) as power_action_mock:
            response = handler.process_command("yes")

        power_action_mock.assert_called_once_with("shut down")
        self.assertTrue(response["ok"])
        self.assertIsNone(handler.pending_confirmation)

    def test_declining_pending_action_cancels_it(self):
        handler = CommandHandler()
        handler.process_command("empty the trash")

        with patch("astra.commands.handlers.empty_trash") as empty_trash_mock:
            response = handler.process_command("no")

        empty_trash_mock.assert_not_called()
        self.assertIn("cancelled", response["message"].lower())
        self.assertIsNone(handler.pending_confirmation)

    def test_unrelated_input_drops_pending_confirmation_and_continues(self):
        handler = CommandHandler()
        handler.process_command("shut down")

        with patch("astra.commands.handlers.power_action") as power_action_mock:
            response = handler.process_command("what time is it")

        power_action_mock.assert_not_called()
        self.assertIsNone(handler.pending_confirmation)
        self.assertIn("time is", response["message"].lower())

    def test_play_song_streams_ask_song_name_action_for_voice_follow_up(self):
        # The frontend uses this action tag to go straight into command capture after
        # speaking the question, instead of requiring the wake word again to answer it.
        handler = CommandHandler()

        with patch("astra.commands.handlers.eel.finalizeStreamingReply", create=True) as finalize_mock:
            handler.process_command_stream("play a song")

        finalize_mock.assert_called_once_with("Sure! Tell me the song name.", True, "ask_song_name")

    def test_play_song_asks_for_song_name_then_plays_it_next_turn(self):
        handler = CommandHandler()

        first = handler.process_command("play a song")
        self.assertIn("song name", first["message"].lower())
        self.assertTrue(handler.pending_song_request)

        with patch(
            "astra.commands.handlers.play_song",
            return_value={"ok": True, "message": 'Playing "give me sunshine" on YouTube.', "action": "play_song"},
        ) as play_song_mock:
            second = handler.process_command("give me sunshine")

        play_song_mock.assert_called_once_with("give me sunshine")
        self.assertFalse(handler.pending_song_request)
        self.assertIn("give me sunshine", second["message"])

    def test_declining_pending_song_request_cancels_it(self):
        handler = CommandHandler()
        handler.process_command("play a song")

        with patch("astra.commands.handlers.play_song") as play_song_mock:
            response = handler.process_command("never mind")

        play_song_mock.assert_not_called()
        self.assertFalse(handler.pending_song_request)
        self.assertIn("never mind", response["message"].lower())

    def test_pending_song_request_bypasses_intent_parsing_entirely(self):
        # The song name itself ("give me sunshine") must never be run through the normal
        # intent parser - it should be treated as pure text, even if it happens to
        # resemble some other command.
        handler = CommandHandler()
        handler.process_command("play a song")

        with patch("astra.commands.handlers.play_song", return_value={"ok": True, "message": "Playing.", "action": "play_song"}) as play_song_mock, \
             patch("astra.commands.handlers.open_app") as open_app_mock:
            handler.process_command("open spotify")

        play_song_mock.assert_called_once_with("open spotify")
        open_app_mock.assert_not_called()

    def test_copy_last_reply_copies_prior_message_not_itself(self):
        handler = CommandHandler()
        handler.process_command("what time is it")
        remembered_message = handler.last_message

        with patch(
            "astra.commands.handlers.copy_to_clipboard",
            return_value={"ok": True, "message": "Copied to your clipboard.", "action": "copy_last_reply"},
        ) as copy_mock:
            response = handler.process_command("copy that")

        copy_mock.assert_called_once_with(remembered_message)
        self.assertTrue(response["ok"])
        # The confirmation message itself must not overwrite what "copy that" would copy next.
        self.assertEqual(handler.last_message, remembered_message)

    def test_reminder_dispatches_to_reminder_service_with_split_fields(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.add_reminder",
            return_value={"ok": True, "message": "Okay, I will remind you.", "action": "reminder_added"},
        ) as add_reminder_mock:
            handler.process_command("remind me to call mom at 5pm")

        add_reminder_mock.assert_called_once_with("call mom at 5pm", None)

    def test_reminder_list_and_cancel_dispatch(self):
        handler = CommandHandler()

        with patch("astra.commands.handlers.list_reminders", return_value={"ok": True, "message": "none", "action": None}) as list_mock:
            handler.process_command("show my reminders")
        list_mock.assert_called_once()

        with patch("astra.commands.handlers.cancel_reminder", return_value={"ok": True, "message": "cancelled", "action": None}) as cancel_mock:
            handler.process_command("cancel reminder for the dentist")
        cancel_mock.assert_called_once_with("the dentist")

    def test_summarize_file_dispatches_with_ai_service(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.summarize_file",
            return_value={"ok": True, "message": "Summary: ...", "action": "summarize_file"},
        ) as summarize_mock:
            handler.process_command("summarize report.pdf")

        summarize_mock.assert_called_once_with("report.pdf", handler.ai_service)

    def test_list_folder_dispatch(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.list_folder",
            return_value={"ok": True, "message": "Contents of downloads:\n- a.txt", "action": "list_folder"},
        ) as list_folder_mock:
            handler.process_command("list files in downloads")

        list_folder_mock.assert_called_once_with("downloads")

    def test_stop_generation_cancels_ai_service(self):
        handler = CommandHandler()
        with patch.object(handler.ai_service, "cancel") as cancel_mock:
            handler.stop_generation()
        cancel_mock.assert_called_once()

    def test_process_command_clears_stale_cancel_before_running(self):
        handler = CommandHandler()
        with patch.object(handler.ai_service, "reset_cancel") as reset_mock:
            handler.process_command("what time is it")
        reset_mock.assert_called_once()

    def test_creator_question_answers_without_calling_ai(self):
        handler = CommandHandler()
        with patch.object(handler.ai_service, "ask") as ask_mock:
            response = handler.process_command("who built you?")
        ask_mock.assert_not_called()
        self.assertIn("Nirajan Yadav", response["message"])

    def test_identity_question_is_distinct_from_creator(self):
        handler = CommandHandler()
        with patch.object(handler.ai_service, "ask") as ask_mock:
            response = handler.process_command("who are you")
        ask_mock.assert_not_called()
        self.assertIn("Astra", response["message"])

    def test_wellbeing_question_is_distinct_from_identity(self):
        handler = CommandHandler()
        with patch.object(handler.ai_service, "ask") as ask_mock:
            response = handler.process_command("how are you")
        ask_mock.assert_not_called()
        self.assertNotIn("Nirajan Yadav", response["message"])
        self.assertNotIn("task automation", response["message"])

    def test_contact_add_and_list_dispatch(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.add_contact",
            return_value={"ok": True, "message": "Saved Mom.", "action": "contact_added"},
        ) as add_mock:
            handler.process_command("add contact Mom as mom@example.com")
        add_mock.assert_called_once_with("Mom", "mom@example.com")

        with patch(
            "astra.commands.handlers.list_contacts",
            return_value={"ok": True, "message": "none", "action": "contact_list"},
        ) as list_mock:
            handler.process_command("show my contacts")
        list_mock.assert_called_once()

    def test_send_email_requires_confirmation_before_sending(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.resolve_contact", return_value="mom@example.com"
        ), patch("astra.commands.handlers.send_email") as send_mock:
            with patch.object(
                handler.intent_parser,
                "parse",
                return_value={
                    "intent": "send_email",
                    "target": "mom",
                    "email_subject": "Dinner",
                    "email_body": "I will be late tonight.",
                    "text": "email mom saying I will be late tonight",
                },
            ):
                response = handler.process_command("email mom saying I will be late tonight")

            send_mock.assert_not_called()
            self.assertIn("confirm", response["message"].lower())
            self.assertIn("mom", response["message"])
            self.assertIn("Dinner", response["message"])
            self.assertEqual(handler.pending_confirmation["email_body"], "I will be late tonight.")

            response2 = handler.process_command("yes")
            send_mock.assert_called_once_with("mom@example.com", "Dinner", "I will be late tonight.")

    def test_send_email_confirmation_declined_does_not_send(self):
        handler = CommandHandler()

        with patch.object(
            handler.intent_parser,
            "parse",
            return_value={
                "intent": "send_email",
                "target": "mom",
                "email_subject": "Dinner",
                "email_body": "Running late.",
                "text": "email mom",
            },
        ):
            handler.process_command("email mom saying I'm running late")

        with patch("astra.commands.handlers.send_email") as send_mock:
            response = handler.process_command("no")
            send_mock.assert_not_called()
        self.assertIn("cancelled", response["message"].lower())

    def test_send_email_missing_target_asks_who_instead_of_crashing(self):
        # Regression test: when the classifier couldn't extract a recipient at all
        # (target=None), the message must not literally interpolate "None".
        handler = CommandHandler()
        with patch.object(
            handler.intent_parser,
            "parse",
            return_value={
                "intent": "send_email",
                "target": None,
                "email_subject": "Vacation request",
                "email_body": None,
                "text": "write an email to my boss but do not send it yet",
            },
        ):
            response = handler.process_command("write an email to my boss but do not send it yet")

        self.assertFalse(response["ok"])
        self.assertNotIn("None", response["message"])
        self.assertIsNone(handler.pending_confirmation)

    def test_send_email_unresolved_contact_reports_missing_address(self):
        handler = CommandHandler()

        with patch.object(
            handler.intent_parser,
            "parse",
            return_value={
                "intent": "send_email",
                "target": "someoneunknown",
                "email_subject": "Hi",
                "email_body": "Hello there",
                "text": "email someoneunknown saying hello there",
            },
        ):
            handler.process_command("email someoneunknown saying hello there")

        with patch("astra.commands.handlers.send_email") as send_mock:
            response = handler.process_command("yes")
            send_mock.assert_not_called()
        self.assertFalse(response["ok"])
        self.assertIn("someoneunknown", response["message"])

    def test_draft_email_does_not_require_confirmation(self):
        handler = CommandHandler()

        with patch(
            "astra.commands.handlers.resolve_contact", return_value="mom@example.com"
        ), patch(
            "astra.commands.handlers.create_draft",
            return_value={"ok": True, "message": "Saved a draft.", "action": "draft_email"},
        ) as draft_mock:
            with patch.object(
                handler.intent_parser,
                "parse",
                return_value={
                    "intent": "draft_email",
                    "target": "mom",
                    "email_subject": "Dinner",
                    "email_body": "Running late.",
                    "text": "draft an email to mom",
                },
            ):
                response = handler.process_command("draft an email to mom")

        draft_mock.assert_called_once_with("mom@example.com", "Dinner", "Running late.")
        self.assertIsNone(handler.pending_confirmation)
        self.assertTrue(response["ok"])


if __name__ == "__main__":
    unittest.main()
