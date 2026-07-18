from ..config.settings import MAC_APPS, SITES, resolve_alias
from ..services.nlu_service import NluService
from .intent_parser import IntentParser

# Intents the regex parser already resolves with certainty; no need to spend an LLM
# call double-checking these. "reminder" is included: the trigger-phrase regex grabs
# the full free text, and add_reminder()'s dateparser-based search already splits
# task from time reliably, so no NLU round-trip is needed for well-formed input.
DETERMINISTIC_INTENTS = {
    "help",
    "status",
    "greeting",
    "clear_chat",
    "system",
    "battery",
    "time",
    "date",
    "switch_provider",
    "open_site",
    "open_app",
    "open_browser",
    "open_file",
    "open_folder",
    "reveal_in_finder",
    "empty",
    "volume",
    "volume_status",
    "screenshot",
    "lock_screen",
    "sleep_display",
    "power_action",
    "empty_trash",
    "quit_app",
    "close_folder",
    "open_settings_pane",
    "note_add",
    "note_list",
    "note_clear",
    "copy_last_reply",
    "play_song",
    "web_search",
    "reminder",
    "reminder_list",
    "reminder_cancel",
    "summarize_file",
    "summarize_screen",
    "list_folder",
    "creator",
    "identity",
    "activity_status",
    "wellbeing",
    "listening_check",
    "contact_add",
    "contact_list",
    "minimize_window",
    "maximize_window",
    "exit_fullscreen",
    "close_window",
    "switch_app",
    "media_control",
    "skip_ad",
    "type_text",
    "keyboard_action",
    "brightness",
    "show_desktop",
    "open_spotlight",
    "close_spotlight",
    "mission_control",
    "close_mission_control",
    "open_launchpad",
    "close_launchpad",
    "hide_app",
    "hide_others",
    "switch_space",
    "new_finder_window",
    "force_quit",
}


class IntentEngine:
    """Drop-in replacement for IntentParser that adds an LLM fallback.

    Deterministic phrasing ("open youtube", "what time is it") is resolved
    instantly by the regex parser, same as before. Anything that falls
    through to "chat" or "unknown_open" (loosely phrased commands like
    "could you open youtube for me") gets a second pass through an LLM
    classifier. If the LLM is unavailable, times out, or is unsure, this
    silently falls back to the original regex result so chat still works.
    """

    def __init__(self, ai_service):
        self.parser = IntentParser()
        self.nlu = NluService(ai_service)

    def parse(self, text):
        base = self.parser.parse(text)

        if base["intent"] in DETERMINISTIC_INTENTS:
            return base

        classified = self.nlu.classify(text)
        if not classified:
            return base

        return self._merge(base, classified, text)

    def _merge(self, base, classified, text):
        intent = classified["intent"]
        target = classified.get("target")

        if intent in {"open_site", "open_app"}:
            resolved = resolve_alias(target)
            # A native macOS app takes priority over a website when both exist for the
            # same name (e.g. "whatsapp"/"spotify" have both), regardless of which one
            # the classifier originally guessed.
            if resolved in MAC_APPS:
                intent, target = "open_app", resolved
            elif resolved in SITES:
                intent, target = "open_site", resolved
            elif intent == "open_site" and "." in (target or ""):
                # Doesn't map to a known site, but looks like a raw URL/hostname.
                target = resolved
            else:
                return {"intent": "unknown_open", "target": target, "text": text}

        if intent == "reminder":
            return {
                "intent": "reminder",
                "reminder_text": classified.get("reminder_text") or target,
                "reminder_time": classified.get("reminder_time"),
                "text": text,
            }

        if intent == "quit_app" and target:
            target = resolve_alias(target)

        if intent in {"send_email", "draft_email"}:
            return {
                "intent": intent,
                "target": target,
                "email_subject": classified.get("email_subject"),
                "email_body": classified.get("email_body"),
                "text": text,
            }

        return {"intent": intent, "target": target, "text": text}
