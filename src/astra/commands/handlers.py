import datetime as dt

import eel

from ..config.settings import CREATOR_NAME
from ..services.ai_service import AIService
from ..services.contacts_service import add_contact, list_contacts, resolve_contact
from ..services.document_service import list_folder, summarize_file, summarize_screen
from ..services.email_service import create_draft, send_email
from ..services.notes_service import add_note, clear_notes, list_notes
from ..services.music_service import (
    next_track,
    pause_media,
    play_pause,
    play_song,
    previous_track,
    resume_media,
    skip_ad,
)
from ..services.reminder_service import add_reminder, cancel_reminder, list_reminders
from ..services.system_control import (
    adjust_brightness,
    close_folder,
    close_launchpad,
    close_mission_control,
    close_spotlight,
    close_window,
    copy_to_clipboard,
    empty_trash,
    force_quit,
    get_volume_status,
    handle_volume,
    hide_app,
    hide_others,
    lock_screen,
    minimize_window,
    mission_control,
    new_finder_window,
    open_launchpad,
    open_settings_pane,
    open_spotlight,
    power_action,
    press_key,
    quit_app,
    set_fullscreen,
    show_desktop,
    sleep_display,
    switch_space,
    switch_to_next_app,
    take_screenshot,
    type_text,
)
from ..services.system_service import get_battery_status, get_system_info, open_app, open_browser, open_site, open_file, open_folder, reveal_in_finder, web_search
from .intent_engine import IntentEngine


class CommandHandler:
    # Intents that mutate/destroy state and must be confirmed before running for real.
    CONFIRMATION_INTENTS = {"power_action", "empty_trash", "note_clear", "send_email", "force_quit"}
    CONFIRMATION_DESCRIPTIONS = {
        "power_action": {
            "restart": "restart this computer",
            "shut down": "shut down this computer",
            "log out": "log you out",
        },
        "empty_trash": "empty the Trash",
        "note_clear": "delete all of your saved notes",
        "send_email": lambda parsed: (
            f"send an email to {parsed.get('target')} with subject "
            f"'{parsed.get('email_subject') or '(no subject)'}'"
        ),
        "force_quit": lambda parsed: (
            f"force quit {parsed.get('target')} (any unsaved work will be lost)"
        ),
    }
    YES_WORDS = {"yes", "y", "yeah", "yep", "confirm", "do it", "go ahead", "sure", "ok", "okay"}
    NO_WORDS = {"no", "n", "nope", "cancel", "never mind", "nevermind", "stop"}

    def __init__(self):
        self.ai_service = AIService()
        self.intent_parser = IntentEngine(self.ai_service)
        self.pending_confirmation = None
        self.pending_song_request = False
        self.last_message = None

    def _reply(self, message, action=None, ok=True, **kwargs):
        payload = {"ok": ok, "message": message, "action": action}
        payload.update(kwargs)
        return payload

    def _emit_stream_response(self, response, intent):
        if intent != "copy_last_reply":
            self.last_message = response.get("message")
        eel.finalizeStreamingReply(
            response["message"], response.get("ok", True), response.get("action"), response.get("speech")
        )
        if response.get("action") == "search_results":
            eel.showPathSuggestions(response.get("suggestions", []))

    def _is_confirmation_word(self, text, words):
        if text in words:
            return True
        first_word = text.split()[0] if text.split() else ""
        return first_word in words

    def _resolve_pending_confirmation(self, text):
        pending = self.pending_confirmation
        self.pending_confirmation = None
        if self._is_confirmation_word(text, self.YES_WORDS):
            return self._execute_confirmed(pending)
        if self._is_confirmation_word(text, self.NO_WORDS):
            return self._reply("Okay, cancelled.")
        return None

    def _resolve_pending_song_request(self, original_text, text):
        self.pending_song_request = False
        if self._is_confirmation_word(text, self.NO_WORDS):
            return self._reply("Okay, never mind.")
        return play_song(original_text)

    def _request_confirmation(self, parsed):
        intent = parsed["intent"]
        target = parsed.get("target")
        description = self.CONFIRMATION_DESCRIPTIONS[intent]
        if callable(description):
            description = description(parsed)
        elif isinstance(description, dict):
            description = description.get(target, f"{target} this computer")
        self.pending_confirmation = parsed
        return self._reply(
            f"Are you sure you want to {description}? Say yes to confirm or no to cancel.",
            action="confirm_pending",
        )

    def _execute_confirmed(self, pending):
        intent = pending["intent"]
        target = pending.get("target")
        if intent == "power_action":
            return power_action(target)
        if intent == "empty_trash":
            return empty_trash()
        if intent == "note_clear":
            return clear_notes()
        if intent == "send_email":
            to = resolve_contact(target)
            if not to:
                return self._reply(
                    f"I do not have an email address for '{target}'. Add one with "
                    f"'add contact {target} as their@email.com'.",
                    ok=False,
                )
            return send_email(to, pending.get("email_subject"), pending.get("email_body"))
        if intent == "force_quit":
            return force_quit(target)
        return self._reply("I do not have anything pending to confirm.", ok=False)

    def _dispatch_intent(self, parsed, now):
        intent = parsed["intent"]

        if intent == "help":
            return self._reply(
                "Try: time, date, system, battery, volume up, brightness up, take a screenshot, "
                "open youtube, open calculator, switch to chrome, minimize/maximize/close a window, "
                "pause/play/next track, skip ad, type <text>, press enter, note <text>, remind me to <task> at "
                "<time>, show my reminders, summarize <file>, what's on my screen, list files in <folder>, "
                "search google for <query>, play a song, add contact <name> as <email>, email <name> saying "
                "<message>, clear chat, show desktop, open spotlight, mission control, open launchpad, "
                "hide this app, hide other apps, next/previous desktop, new finder window, force quit "
                "<app>, or ask me anything."
            )
        if intent == "status":
            return self.ai_service.get_status()
        if intent == "creator":
            return self._reply(f"I was built by {CREATOR_NAME}.")
        if intent == "identity":
            return self._reply(
                f"I am Astra, a desktop voice assistant for task automation and productivity, built by {CREATOR_NAME}."
            )
        if intent == "activity_status":
            return self._reply("Just here, ready whenever you need me. What can I help with?")
        if intent == "wellbeing":
            return self._reply("I'm doing great, thanks for asking! How can I help you today?")
        if intent == "listening_check":
            return self._reply("Yes, I'm listening. Go ahead.")
        if intent == "switch_provider":
            return self.ai_service.set_provider(parsed["target"])
        if intent == "greeting":
            return self._reply("Hello! How can I help you today?")
        if intent == "time":
            return self._reply(f"The time is {now.strftime('%I:%M %p')}.")
        if intent == "date":
            return self._reply(f"Today is {now.strftime('%A, %B %d, %Y')}.")
        if intent == "system":
            return get_system_info()
        if intent == "battery":
            return get_battery_status()
        if intent == "open_site":
            return open_site(parsed["target"])
        if intent == "open_app":
            return open_app(parsed["target"])
        if intent == "open_browser":
            return open_browser()
        if intent == "open_file":
            return open_file(parsed.get("target"))
        if intent == "open_folder":
            return open_folder(parsed.get("target"))
        if intent == "reveal_in_finder":
            return reveal_in_finder(parsed.get("target"))
        if intent == "clear_chat":
            return self.clear_conversation()
        if intent == "reminder":
            return add_reminder(parsed.get("reminder_text"), parsed.get("reminder_time"))
        if intent == "reminder_list":
            return list_reminders()
        if intent == "reminder_cancel":
            return cancel_reminder(parsed.get("target"))
        if intent == "unknown_open":
            # Not a known site/app alias — try resolving it against every app actually
            # installed on this Mac before giving up.
            return open_app(parsed.get("target"))
        if intent == "volume":
            return handle_volume(parsed.get("target"))
        if intent == "volume_status":
            return get_volume_status()
        if intent == "screenshot":
            return take_screenshot()
        if intent == "lock_screen":
            return lock_screen()
        if intent == "sleep_display":
            return sleep_display()
        if intent == "quit_app":
            return quit_app(parsed.get("target"))
        if intent == "close_folder":
            return close_folder(parsed.get("target"))
        if intent == "open_settings_pane":
            return open_settings_pane(parsed.get("target"))
        if intent == "note_add":
            return add_note(parsed.get("target"))
        if intent == "note_list":
            return list_notes()
        if intent == "copy_last_reply":
            return copy_to_clipboard(self.last_message)
        if intent == "play_song":
            self.pending_song_request = True
            return self._reply("Sure! Tell me the song name.", action="ask_song_name")
        if intent == "minimize_window":
            return minimize_window(parsed.get("target"))
        if intent == "maximize_window":
            return set_fullscreen(parsed.get("target"), enabled=True)
        if intent == "exit_fullscreen":
            return set_fullscreen(parsed.get("target"), enabled=False)
        if intent == "close_window":
            return close_window()
        if intent == "switch_app":
            return switch_to_next_app()
        if intent == "show_desktop":
            return show_desktop()
        if intent == "open_spotlight":
            return open_spotlight()
        if intent == "close_spotlight":
            return close_spotlight()
        if intent == "mission_control":
            return mission_control()
        if intent == "close_mission_control":
            return close_mission_control()
        if intent == "open_launchpad":
            return open_launchpad()
        if intent == "close_launchpad":
            return close_launchpad()
        if intent == "hide_app":
            return hide_app()
        if intent == "hide_others":
            return hide_others()
        if intent == "switch_space":
            return switch_space(parsed.get("target"))
        if intent == "new_finder_window":
            return new_finder_window()
        if intent == "media_control":
            action = parsed.get("target")
            if action == "next":
                return next_track()
            if action == "previous":
                return previous_track()
            if action == "pause":
                return pause_media()
            if action == "play":
                return resume_media()
            return play_pause()
        if intent == "skip_ad":
            return skip_ad()
        if intent == "type_text":
            return type_text(parsed.get("target"))
        if intent == "keyboard_action":
            return press_key(parsed.get("target"))
        if intent == "brightness":
            return adjust_brightness(parsed.get("target"))
        if intent == "web_search":
            return web_search(parsed.get("target"), parsed.get("engine"))
        if intent == "summarize_file":
            return summarize_file(parsed.get("target"), self.ai_service)
        if intent == "summarize_screen":
            return summarize_screen(self.ai_service)
        if intent == "list_folder":
            return list_folder(parsed.get("target"))
        if intent == "contact_add":
            return add_contact(parsed.get("target"), parsed.get("contact_email"))
        if intent == "contact_list":
            return list_contacts()
        if intent == "draft_email":
            target = parsed.get("target")
            if not target:
                return self._reply("Tell me who to send this email to.", ok=False)
            to = resolve_contact(target)
            if not to:
                return self._reply(
                    f"I do not have an email address for '{target}'. Add one with "
                    f"'add contact {target} as their@email.com'.",
                    ok=False,
                )
            return create_draft(to, parsed.get("email_subject"), parsed.get("email_body"))
        if intent == "send_email" and not parsed.get("target"):
            return self._reply("Tell me who to send this email to.", ok=False)
        if intent in self.CONFIRMATION_INTENTS:
            return self._request_confirmation(parsed)

        return None

    def stop_generation(self):
        self.ai_service.cancel()
        return self._reply("Stopping.", action="generation_stopped")

    def trigger_headphones_prompt(self, device_name):
        # Reuses play_song's exact follow-up mechanism (same flag, same "ask_song_name"
        # action) so "yes"/a song name/"no thanks" as the reply are all already handled
        # correctly by _resolve_pending_song_request() - no new conversation state needed.
        self.pending_song_request = True
        label = device_name or "your headphones"
        message = f"I noticed you connected {label}. Want me to play something? Just tell me a song."
        self.last_message = message
        return self._reply(message, action="ask_song_name")

    def trigger_battery_nudge(self, percent):
        # Notify-only - actually enabling Low Power Mode requires root (confirmed via
        # `man pmset`), which would mean an admin-password prompt Astra has never
        # needed before. No pending state to set up here, unlike the headphones
        # prompt - just a heads-up, no follow-up reply expected.
        message = f"Your battery is at {percent} percent. Consider enabling Low Power Mode."
        self.last_message = message
        return self._reply(message, action="battery_low")

    def process_command(self, command):
        original_text = (command or "").strip()
        text = original_text.lower()
        now = dt.datetime.now()
        self.ai_service.reset_cancel()

        if not text:
            return self._reply("Type a command and I will try to help.", ok=False)

        if self.pending_confirmation is not None:
            resolved = self._resolve_pending_confirmation(text)
            if resolved is not None:
                self.last_message = resolved.get("message")
                return resolved

        if self.pending_song_request:
            response = self._resolve_pending_song_request(original_text, text)
            self.last_message = response.get("message")
            return response

        parsed = self.intent_parser.parse(original_text)
        response = self._dispatch_intent(parsed, now)
        if response is None:
            response = self.ai_service.ask(original_text)

        if parsed["intent"] != "copy_last_reply":
            self.last_message = response.get("message")

        return response

    def clear_conversation(self):
        self.ai_service.clear_history()
        return self._reply("Conversation memory cleared.", action="clear_conversation")

    def process_command_stream(self, command):
        original_text = (command or "").strip()
        text = original_text.lower()
        now = dt.datetime.now()
        self.ai_service.reset_cancel()

        if not text:
            eel.finalizeStreamingReply("Type a command and I will try to help.", False)
            return

        if self.pending_confirmation is not None:
            resolved = self._resolve_pending_confirmation(text)
            if resolved is not None:
                self._emit_stream_response(resolved, "confirmation")
                return

        if self.pending_song_request:
            response = self._resolve_pending_song_request(original_text, text)
            self._emit_stream_response(response, "play_song")
            return

        parsed = self.intent_parser.parse(original_text)
        response = self._dispatch_intent(parsed, now)

        if response is not None:
            self._emit_stream_response(response, parsed["intent"])
            return

        if self.ai_service.get_provider() == "ollama":
            response = self.ai_service.ask_stream(original_text, lambda chunk: eel.updateStreamingReply(chunk))
        else:
            response = self.ai_service.ask(original_text)

        self.last_message = response.get("message")
        eel.finalizeStreamingReply(response["message"], response.get("ok", True))

    def get_status(self):
        return self.ai_service.get_status()
