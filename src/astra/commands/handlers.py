import datetime as dt

import eel

from ..services.ai_service import AIService
from ..services.system_service import get_system_info, open_app, open_site, open_file, open_folder, reveal_in_finder
from .intent_engine import IntentEngine


class CommandHandler:
    def __init__(self):
        self.ai_service = AIService()
        self.intent_parser = IntentEngine(self.ai_service)

    def _reply(self, message, action=None, ok=True, **kwargs):
        payload = {"ok": ok, "message": message, "action": action}
        payload.update(kwargs)
        return payload

    def _emit_stream_response(self, response):
        eel.finalizeStreamingReply(response["message"], response.get("ok", True))
        if response.get("action") == "search_results":
            eel.showPathSuggestions(response.get("suggestions", []))

    def process_command(self, command):
        text = (command or "").strip().lower()
        original_text = (command or "").strip()
        now = dt.datetime.now()
        parsed = self.intent_parser.parse(original_text)

        if not text:
            return self._reply("Type a command and I will try to help.", ok=False)

        if parsed["intent"] == "help":
            return self._reply(
                "Try: time, date, system, open youtube, open google, open calculator, open notes, clear chat, or ask me any question."
            )

        if parsed["intent"] == "status":
            return self.ai_service.get_status()

        if parsed["intent"] == "switch_provider":
            return self.ai_service.set_provider(parsed["target"])

        if parsed["intent"] == "greeting":
            return self._reply("Hello. I am ready.")

        if parsed["intent"] == "time":
            return self._reply(f"The time is {now.strftime('%I:%M %p')}.")

        if parsed["intent"] == "date":
            return self._reply(f"Today is {now.strftime('%A, %B %d, %Y')}.")

        if parsed["intent"] == "system":
            return get_system_info()

        if parsed["intent"] == "open_site":
            return open_site(parsed["target"])

        if parsed["intent"] == "open_app":
            return open_app(parsed["target"])

        if parsed["intent"] == "open_file":
            return open_file(parsed.get("target"))

        if parsed["intent"] == "open_folder":
            return open_folder(parsed.get("target"))

        if parsed["intent"] == "reveal_in_finder":
            return reveal_in_finder(parsed.get("target"))

        if parsed["intent"] == "clear_chat":
            return self.clear_conversation()

        if parsed["intent"] == "reminder":
            return self._reply("Reminder scheduling is planned for the next milestone. I will add it soon.", action="reminder")

        if parsed["intent"] == "unknown_open":
            return self._reply("I do not know how to open that yet. Try open youtube or open calculator.", ok=False)

        return self.ai_service.ask(original_text)

    def clear_conversation(self):
        self.ai_service.clear_history()
        return self._reply("Conversation memory cleared.", action="clear_conversation")

    def process_command_stream(self, command):
        text = (command or "").strip().lower()
        original_text = (command or "").strip()
        parsed = self.intent_parser.parse(original_text)

        if not text:
            eel.finalizeStreamingReply("Type a command and I will try to help.", False)
            return

        if parsed["intent"] == "help":
            eel.finalizeStreamingReply("Try: time, date, system, open youtube, open google, open calculator, open notes, clear chat, or ask me any question.", True)
            return

        if parsed["intent"] == "status":
            response = self.ai_service.get_status()
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "switch_provider":
            response = self.ai_service.set_provider(parsed["target"])
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "greeting":
            eel.finalizeStreamingReply("Hello. I am ready.", True)
            return

        if parsed["intent"] == "time":
            eel.finalizeStreamingReply(f"The time is {dt.datetime.now().strftime('%I:%M %p')}.", True)
            return

        if parsed["intent"] == "date":
            eel.finalizeStreamingReply(f"Today is {dt.datetime.now().strftime('%A, %B %d, %Y')}.", True)
            return

        if parsed["intent"] == "system":
            response = get_system_info()
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "open_site":
            response = open_site(parsed["target"])
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "open_app":
            response = open_app(parsed["target"])
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "open_file":
            response = open_file(parsed.get("target"))
            self._emit_stream_response(response)
            return

        if parsed["intent"] == "open_folder":
            response = open_folder(parsed.get("target"))
            self._emit_stream_response(response)
            return

        if parsed["intent"] == "reveal_in_finder":
            response = reveal_in_finder(parsed.get("target"))
            self._emit_stream_response(response)
            return

        if parsed["intent"] == "clear_chat":
            response = self.clear_conversation()
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        if parsed["intent"] == "reminder":
            eel.finalizeStreamingReply("Reminder scheduling is planned for the next milestone. I will add it soon.", True)
            return

        if parsed["intent"] == "unknown_open":
            eel.finalizeStreamingReply("I do not know how to open that yet. Try open youtube or open calculator.", False)
            return

        if self.ai_service.get_provider() == "ollama":
            response = self.ai_service.ask_stream(original_text, lambda chunk: eel.updateStreamingReply(chunk))
            eel.finalizeStreamingReply(response["message"], response.get("ok", True))
            return

        response = self.ai_service.ask(original_text)
        eel.finalizeStreamingReply(response["message"], response.get("ok", True))

    def get_status(self):
        return self.ai_service.get_status()
