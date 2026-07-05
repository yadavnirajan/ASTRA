import re

from ..config.settings import MAC_APPS, SITES, resolve_alias


class IntentParser:
    def __init__(self):
        self.greeting_terms = {"hi", "hello", "hey", "hey there", "good morning", "good afternoon", "good evening"}
        self.help_terms = {"help", "what can you do", "commands"}
        self.status_terms = {"ai status", "status", "assistant status"}
        self.clear_terms = {"clear chat", "clear conversation", "new chat"}
        self.system_terms = {"system", "system info", "about computer", "computer info"}
        self.reminder_terms = ["set reminder", "create reminder", "remind me"]

    def parse(self, text):
        normalized = (text or "").strip().lower()
        if not normalized:
            return {"intent": "empty", "text": text}

        if normalized in self.help_terms:
            return {"intent": "help", "text": text}

        if normalized in self.status_terms:
            return {"intent": "status", "text": text}

        words = normalized.rstrip("!.?").split()
        first_word = words[0].rstrip(",") if words else ""
        if normalized in self.greeting_terms or (
            first_word in {"hi", "hello", "hey"} and len(words) <= 4
        ):
            return {"intent": "greeting", "text": text}

        if normalized in self.clear_terms:
            return {"intent": "clear_chat", "text": text}

        if normalized in self.system_terms:
            return {"intent": "system", "text": text}

        if any(term in normalized for term in self.reminder_terms):
            reminder_target = self._extract_reminder_target(normalized)
            return {"intent": "reminder", "target": reminder_target, "text": text}

        # File and folder opening / reveal phrases
        file_prefixes = (
            "open file ", "open the file ", "show file ", "reveal file ",
            "open folder ", "open the folder ", "show folder ", "reveal folder ",
            "show in finder ", "reveal in finder "
        )
        for prefix in file_prefixes:
            if normalized.startswith(prefix):
                target = normalized[len(prefix):].strip()
                if "folder" in prefix or prefix.strip().startswith("open folder"):
                    return {"intent": "open_folder", "target": target, "text": text}
                if prefix.strip().startswith("show in finder") or "reveal" in prefix:
                    return {"intent": "reveal_in_finder", "target": target, "text": text}
                return {"intent": "open_file", "target": target, "text": text}

        # Accept a variety of natural phrases for opening sites/apps:
        # examples: "open facebook", "open my facebook", "go to facebook", "visit facebook.com"
        open_prefixes = ("open ", "open my ", "open the ", "go to ", "go to my ", "visit ", "visit my ", "launch ")
        for prefix in open_prefixes:
            if normalized.startswith(prefix):
                target = normalized[len(prefix):].strip()
                # remove leading generic words that users may include
                target = re.sub(r'^(my|the|site|website|page)\s+', '', target)
                # expand shorthand/synonyms (e.g. "insta" -> "instagram")
                target = resolve_alias(target)
                # direct site keys configured in SITES
                if target in SITES:
                    return {"intent": "open_site", "target": target, "text": text}
                # macOS app keys
                if target in MAC_APPS:
                    return {"intent": "open_app", "target": target, "text": text}
                # raw URLs or hostnames (example: facebook.com or www.facebook.com)
                if target.startswith("http://") or target.startswith("https://") or "." in target:
                    return {"intent": "open_site", "target": target, "text": text}
                return {"intent": "unknown_open", "target": target, "text": text}

        if re.search(r"\b(time|clock|current time)\b", normalized) or normalized.startswith("what time"):
            return {"intent": "time", "text": text}

        date_phrases = {"date", "today", "today's date", "current date", "what day is it", "what's the date", "what is the date"}
        if normalized in date_phrases or re.search(r"\bwhat.*\b(date|day)\b", normalized):
            return {"intent": "date", "text": text}

        if normalized.startswith("use "):
            target = normalized.replace("use ", "", 1).strip()
            if target in {"openai", "ollama"}:
                return {"intent": "switch_provider", "target": target, "text": text}

        return {"intent": "chat", "text": text}

    def _extract_reminder_target(self, text):
        match = re.search(r"for\s+(.+)$", text)
        if match:
            return match.group(1).strip()
        return ""
