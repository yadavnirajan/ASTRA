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
        finalize_mock.assert_called_once_with("Opening Facebook.", True)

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
        finalize_mock.assert_called_once_with("I found these related files:", False)
        show_suggestions_mock.assert_called_once_with(response["suggestions"])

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
