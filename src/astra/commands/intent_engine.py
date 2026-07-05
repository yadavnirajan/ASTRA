from ..config.settings import MAC_APPS, SITES, resolve_alias
from ..services.nlu_service import NluService
from .intent_parser import IntentParser

# Intents the regex parser already resolves with certainty; no need to spend
# an LLM call double-checking these. "reminder" is handled separately in
# _enrich_reminder since its regex-extracted target is weak.
DETERMINISTIC_INTENTS = {
    "help",
    "status",
    "greeting",
    "clear_chat",
    "system",
    "time",
    "date",
    "switch_provider",
    "open_site",
    "open_app",
    "open_file",
    "open_folder",
    "reveal_in_finder",
    "empty",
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

        if base["intent"] == "reminder":
            # The regex extractor only grabs text after a literal "for"; let the
            # LLM pull out the actual task/time from natural phrasing when it can.
            return self._enrich_reminder(base, text)

        if base["intent"] in DETERMINISTIC_INTENTS:
            return base

        classified = self.nlu.classify(text)
        if not classified:
            return base

        return self._merge(base, classified, text)

    def _enrich_reminder(self, base, text):
        classified = self.nlu.classify(text)
        if not classified or classified["intent"] != "reminder":
            return base

        reminder_text = classified.get("reminder_text") or base.get("target")
        target = self._format_reminder(reminder_text, classified.get("reminder_time"))
        return {"intent": "reminder", "target": target or base.get("target"), "text": text}

    @staticmethod
    def _format_reminder(reminder_text, reminder_time):
        if not reminder_time:
            return reminder_text
        if not reminder_text:
            return reminder_time
        return f"{reminder_text} ({reminder_time})"

    def _merge(self, base, classified, text):
        intent = classified["intent"]
        target = classified.get("target")

        if intent in {"open_site", "open_app"}:
            resolved = resolve_alias(target)
            if intent == "open_site" and resolved not in SITES and "." not in (target or ""):
                # Doesn't map to a known site or look like a URL; let system_service
                # report the supported list rather than opening a made-up address.
                if resolved in MAC_APPS:
                    intent, target = "open_app", resolved
                else:
                    return {"intent": "unknown_open", "target": target, "text": text}
            elif intent == "open_app" and resolved not in MAC_APPS:
                if resolved in SITES:
                    intent, target = "open_site", resolved
                else:
                    return {"intent": "unknown_open", "target": target, "text": text}
            else:
                target = resolved

        if intent == "reminder":
            reminder_text = classified.get("reminder_text") or target
            target = self._format_reminder(reminder_text, classified.get("reminder_time"))

        return {"intent": intent, "target": target, "text": text}
