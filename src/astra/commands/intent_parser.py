import os
import re

from ..config.settings import FILE_EXTENSIONS, MAC_APPS, SITES, resolve_alias


class IntentParser:
    def __init__(self):
        self.greeting_terms = {"hi", "hello", "hey", "hey there", "good morning", "good afternoon", "good evening"}
        self.help_terms = {"help", "what can you do", "commands"}
        self.creator_terms = {
            "who built you", "who made you", "who created you", "who is your creator",
            "who developed you", "who programmed you", "who is your developer",
            "who is your maker", "who built astra", "who made astra", "who created astra",
            "who developed astra",
        }
        self.identity_terms = {
            "who are you", "what are you", "tell me about yourself", "what is your name",
            "who is astra", "introduce yourself", "what's your name",
        }
        self.wellbeing_terms = {
            "how are you", "how are you doing", "how's it going", "hows it going",
            "how you doing", "how are you today", "how do you feel", "are you okay",
            "are you ok", "how is it going",
        }
        self.status_terms = {"ai status", "status", "assistant status"}
        self.clear_terms = {"clear chat", "clear conversation", "new chat"}
        self.system_terms = {"system", "system info", "about computer", "computer info"}
        self.reminder_terms = ["set reminder", "create reminder", "remind me", "set a reminder"]
        self.reminder_list_terms = {"list reminders", "show my reminders", "show reminders", "what are my reminders", "my reminders", "list my reminders"}
        self.reminder_cancel_prefixes = (
            "cancel reminder for ", "cancel reminder about ", "cancel reminder ",
            "cancel the reminder for ", "cancel the reminder about ", "cancel the reminder ",
            "delete reminder for ", "delete reminder about ", "delete reminder ",
            "remove reminder for ", "remove reminder about ", "remove reminder ",
        )
        self.reminder_trigger_pattern = re.compile(
            r"(?:remind me(?:\s+to|\s+that)?|set\s+(?:a\s+)?reminder(?:\s+to|\s+for|\s+that)?|"
            r"create\s+(?:a\s+)?reminder(?:\s+to|\s+for|\s+that)?)\s+(.+)$",
            re.IGNORECASE,
        )
        self.screenshot_terms = {"take a screenshot", "screenshot", "capture screen", "capture the screen", "take screenshot"}
        self.lock_terms = {"lock screen", "lock the screen", "lock my screen", "lock computer", "lock the computer", "lock my computer"}
        self.sleep_display_terms = {"sleep display", "turn off the display", "turn off display", "sleep the display", "put display to sleep"}
        self.restart_terms = {"restart", "restart computer", "restart the computer", "reboot", "reboot computer", "reboot the computer"}
        self.shutdown_terms = {"shut down", "shutdown", "shut down computer", "shut down the computer", "power off", "turn off computer", "turn off the computer"}
        self.logout_terms = {"log out", "logout", "log me out", "sign out"}
        self.empty_trash_terms = {"empty trash", "empty the trash", "empty my trash"}
        self.note_list_terms = {"list notes", "show notes", "read my notes", "show my notes", "what are my notes", "read notes"}
        self.note_clear_terms = {"clear notes", "delete notes", "clear my notes", "delete all notes", "erase my notes"}
        self.copy_reply_terms = {"copy that", "copy last reply", "copy your last reply", "copy the last message", "copy last answer"}
        self.play_song_terms = {
            "play a song", "play a song for me", "play song", "play a song please",
            "can you play a song", "can you play a song for me", "play music",
            "play some music", "play me a song", "play me some music",
            "i want to listen to a song", "i want to listen to music", "play something",
        }
        self.note_prefixes = (
            "take a note that ", "take a note ", "add a note that ", "add note ",
            "make a note that ", "make a note ", "note that ", "note ", "remember that ",
        )
        self.contact_list_terms = {"list contacts", "show my contacts", "show contacts", "what are my contacts"}
        self.contact_add_pattern = re.compile(
            r"^(?:add|save)\s+contact\s+(.+?)\s+(?:as|with\s+email|email)\s+([\w.+-]+@[\w-]+\.[\w.-]+)$",
            re.IGNORECASE,
        )
        self.minimize_terms = {
            "minimize", "minimize this", "minimize this window", "minimize the window", "minimize window",
            "minimise", "minimise this", "minimise this window", "minimise the window", "minimise window",
        }
        self.maximize_terms = {
            "maximize", "maximize this", "maximize this window", "maximize the window",
            "maximise", "maximise this", "maximise this window", "maximise the window",
            "full screen", "full screen this", "fullscreen", "make this full screen", "full screen mode",
        }
        self.exit_fullscreen_terms = {
            "exit full screen", "exit fullscreen", "leave full screen",
            "unmaximize", "unmaximise", "exit full screen mode", "turn off full screen",
        }
        self.close_window_terms = {"close this window", "close the window", "close window", "close current window"}
        self.switch_app_terms = {
            "switch app", "switch apps", "next app", "cmd tab", "command tab",
            "switch to next app", "switch window", "switch windows",
        }
        self.media_control_terms = {
            "pause": "playpause", "pause music": "playpause", "pause the music": "playpause",
            "play": "playpause", "resume": "playpause", "resume music": "playpause",
            "resume playing": "playpause", "unpause": "playpause", "continue playing": "playpause",
            "stop music": "playpause", "stop the music": "playpause",
            "next song": "next", "next track": "next", "skip": "next", "skip song": "next",
            "skip track": "next", "next": "next",
            "previous song": "previous", "previous track": "previous", "previous": "previous",
            "last song": "previous", "last track": "previous", "go back a song": "previous",
        }
        # "this" is only treated as filler when followed by a colon ("type this: <text>") -
        # unambiguous. Without a colon it's ambiguous with dictated content that genuinely
        # starts with "this" (e.g. "dictate this is a test" should type "this is a test",
        # not "is a test"), so bare "type "/"dictate " is the only other form accepted.
        self.dictation_prefixes = (
            "type this: ", "type: ", "type ",
            "dictate this: ", "dictate: ", "dictate ",
        )
        self.keyboard_action_terms = {
            "press enter": "enter", "hit enter": "enter", "press return": "enter",
            "press escape": "escape", "hit escape": "escape", "press esc": "escape",
            "press tab": "tab", "hit tab": "tab", "next field": "tab",
            "press shift tab": "shift_tab", "shift tab": "shift_tab", "previous field": "shift_tab",
            "scroll up": "page_up", "scroll up a bit": "page_up", "page up": "page_up",
            "scroll down": "page_down", "scroll down a bit": "page_down", "page down": "page_down",
        }
        self.brightness_terms = {
            "brightness up": "up", "increase brightness": "up", "brighten the screen": "up",
            "increase the brightness": "up", "turn up the brightness": "up",
            "brightness down": "down", "decrease brightness": "down", "dim the screen": "down",
            "decrease the brightness": "down", "lower the brightness": "down", "turn down the brightness": "down",
        }

    def parse(self, text):
        original = (text or "").strip()
        normalized = original.lower()
        if not normalized:
            return {"intent": "empty", "text": text}

        if normalized in self.help_terms:
            return {"intent": "help", "text": text}

        if normalized in self.status_terms:
            return {"intent": "status", "text": text}

        # strip trailing punctuation like " ?" / "!" for question-style exact matches
        no_trailing_punct = re.sub(r"[\s?!.]+$", "", normalized)
        if no_trailing_punct in self.creator_terms:
            return {"intent": "creator", "text": text}
        if no_trailing_punct in self.identity_terms:
            return {"intent": "identity", "text": text}
        if no_trailing_punct in self.wellbeing_terms:
            return {"intent": "wellbeing", "text": text}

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

        # Battery queries get their own intent (not "system") so the reply is just the
        # battery info the user actually asked for, not the whole OS/disk/uptime bundle.
        # Kept out of NLU entirely: the classifier reliably confused "battery status/
        # percentage" with the "status" intent (Astra's own AI provider) - this pattern is
        # a guaranteed-correct fast path. Deliberately requires a question word or a
        # battery-specific noun immediately after "battery" so "open battery settings" (a
        # distinct, already-handled intent) doesn't get caught here first.
        if re.search(r"\b(?:what|how|check)\b.*\bbattery\b", normalized) or \
           re.search(r"\bbattery\b.*\b(?:percentage|level|status|life|remaining|left)\b", normalized):
            return {"intent": "battery", "text": text}

        if normalized in self.reminder_list_terms:
            return {"intent": "reminder_list", "text": text}

        for prefix in self.reminder_cancel_prefixes:
            if normalized.startswith(prefix):
                query = original[len(prefix):].strip()
                return {"intent": "reminder_cancel", "target": query, "text": text}

        if any(term in normalized for term in self.reminder_terms):
            match = self.reminder_trigger_pattern.search(original)
            reminder_text = match.group(1).strip() if match else original
            return {"intent": "reminder", "reminder_text": reminder_text, "reminder_time": None, "text": text}

        if normalized in self.screenshot_terms:
            return {"intent": "screenshot", "text": text}

        if normalized in self.lock_terms:
            return {"intent": "lock_screen", "text": text}

        if normalized in self.sleep_display_terms:
            return {"intent": "sleep_display", "text": text}

        if normalized in self.restart_terms:
            return {"intent": "power_action", "target": "restart", "text": text}

        if normalized in self.shutdown_terms:
            return {"intent": "power_action", "target": "shut down", "text": text}

        if normalized in self.logout_terms:
            return {"intent": "power_action", "target": "log out", "text": text}

        if normalized in self.empty_trash_terms:
            return {"intent": "empty_trash", "text": text}

        if normalized in self.note_list_terms:
            return {"intent": "note_list", "text": text}

        if normalized in self.note_clear_terms:
            return {"intent": "note_clear", "text": text}

        if normalized in self.copy_reply_terms:
            return {"intent": "copy_last_reply", "text": text}

        if normalized in self.play_song_terms:
            return {"intent": "play_song", "text": text}

        if normalized in self.exit_fullscreen_terms:
            return {"intent": "exit_fullscreen", "target": None, "text": text}
        if normalized in self.maximize_terms:
            return {"intent": "maximize_window", "target": None, "text": text}
        for prefix in ("maximize ", "maximise ", "full screen "):
            if normalized.startswith(prefix):
                target = resolve_alias(normalized[len(prefix):].strip())
                return {"intent": "maximize_window", "target": target, "text": text}

        if normalized in self.minimize_terms:
            return {"intent": "minimize_window", "target": None, "text": text}
        for prefix in ("minimize ", "minimise "):
            if normalized.startswith(prefix):
                target = resolve_alias(normalized[len(prefix):].strip())
                return {"intent": "minimize_window", "target": target, "text": text}

        if normalized in self.close_window_terms:
            return {"intent": "close_window", "text": text}

        if normalized in self.switch_app_terms:
            return {"intent": "switch_app", "text": text}

        if normalized in self.media_control_terms:
            return {"intent": "media_control", "target": self.media_control_terms[normalized], "text": text}

        for prefix in self.dictation_prefixes:
            if normalized.startswith(prefix):
                return {"intent": "type_text", "target": original[len(prefix):].strip(), "text": text}

        if normalized in self.keyboard_action_terms:
            return {"intent": "keyboard_action", "target": self.keyboard_action_terms[normalized], "text": text}

        if normalized in self.brightness_terms:
            return {"intent": "brightness", "target": self.brightness_terms[normalized], "text": text}

        if normalized in self.contact_list_terms:
            return {"intent": "contact_list", "text": text}

        contact_match = self.contact_add_pattern.match(original)
        if contact_match:
            return {
                "intent": "contact_add",
                "target": contact_match.group(1).strip(),
                "contact_email": contact_match.group(2).strip(),
                "text": text,
            }

        volume_match = re.match(r"^(?:set )?volume (?:to )?(\d{1,3})\s*%?$", normalized)
        if volume_match:
            return {"intent": "volume", "target": volume_match.group(1), "text": text}
        volume_phrases = {
            "mute": "mute", "mute volume": "mute", "mute the volume": "mute",
            "unmute": "unmute", "unmute volume": "unmute", "unmute the volume": "unmute",
            "volume up": "up", "turn up the volume": "up", "increase volume": "up",
            "increase the volume": "up", "turn the volume up": "up",
            "volume down": "down", "turn down the volume": "down", "decrease volume": "down",
            "decrease the volume": "down", "turn the volume down": "down", "lower the volume": "down",
        }
        if normalized in volume_phrases:
            return {"intent": "volume", "target": volume_phrases[normalized], "text": text}

        for prefix in self.note_prefixes:
            if normalized.startswith(prefix):
                note_text = original[len(prefix):].strip()
                return {"intent": "note_add", "target": note_text, "text": text}

        # "close folder <name>" (and the bare "close folder"/"close the folder") must be
        # checked before the generic quit/close catch-all below, otherwise it would try to
        # quit an app literally named "folder". Both a prefix ("close folder downloads")
        # and a natural suffix ("close the downloads folder") phrasing are accepted.
        close_folder_match = re.match(r"^close (?:the )?folder(?:\s+(.+))?$", normalized)
        if close_folder_match:
            target = (close_folder_match.group(1) or "").strip()
            return {"intent": "close_folder", "target": target, "text": text}
        close_folder_suffix_match = re.match(r"^close (?:my |the )?(.+?)\s+folder$", normalized)
        if close_folder_suffix_match:
            return {"intent": "close_folder", "target": close_folder_suffix_match.group(1).strip(), "text": text}

        # "close <pane> settings" (e.g. "close bluetooth settings") must be checked before
        # the generic quit/close catch-all below, which would otherwise look for a
        # nonexistent app literally named "bluetooth settings" - panes aren't separate
        # windows/apps in System Settings, so "closing" one just means quitting the whole
        # System Settings app (which is already a known MAC_APPS entry - "quit_app" handles
        # the rest from here).
        close_pane_match = re.match(
            r"^close (?:my |the )?(wifi|bluetooth|sound|display|network|battery|privacy|security|general|storage)\s*(settings?|preferences?)?$",
            normalized,
        )
        if close_pane_match:
            return {"intent": "quit_app", "target": "system settings", "text": text}
        if normalized in {
            "close settings", "close my settings", "close the settings",
            "close system settings", "close my system settings",
            "close system preferences", "close my system preferences", "close preferences",
        }:
            return {"intent": "quit_app", "target": "system settings", "text": text}

        if normalized.startswith("quit ") or normalized.startswith("close "):
            prefix_len = len("quit ") if normalized.startswith("quit ") else len("close ")
            target = normalized[prefix_len:].strip()
            target = re.sub(r'^(my|the)\s+', '', target)
            target = resolve_alias(target)
            return {"intent": "quit_app", "target": target, "text": text}

        pane_match = re.match(
            r"^open (?:my |the )?(wifi|bluetooth|sound|display|network|battery|privacy|security|general|storage)\s*(settings?|preferences?)?$",
            normalized,
        )
        if pane_match:
            return {"intent": "open_settings_pane", "target": pane_match.group(1), "text": text}
        if normalized in {
            "open settings", "open my settings", "open the settings",
            "open system settings", "open my system settings",
            "open system preferences", "open my system preferences", "open preferences",
        }:
            return {"intent": "open_settings_pane", "target": "general", "text": text}

        search_match = re.match(r"^search(?: (google|youtube|amazon|github|bing|duckduckgo))? for (.+)$", original, re.IGNORECASE)
        if search_match:
            engine = (search_match.group(1) or "google").lower()
            return {"intent": "web_search", "target": search_match.group(2).strip(), "engine": engine, "text": text}
        lookup_match = re.match(r"^(?:look up|google) (.+)$", original, re.IGNORECASE)
        if lookup_match:
            return {"intent": "web_search", "target": lookup_match.group(1).strip(), "engine": "google", "text": text}

        summarize_match = re.match(
            r"^(?:summarize|summarise|give me a summary of|summary of)\s+"
            r"(?:the\s+file\s+|the\s+document\s+|file\s+|document\s+)?(.+)$",
            original,
            re.IGNORECASE,
        )
        if summarize_match:
            return {"intent": "summarize_file", "target": summarize_match.group(1).strip(), "text": text}

        list_folder_match = re.match(
            r"^(?:list|show)\s+(?:the\s+)?(?:files|contents)\s+(?:in|of)\s+(?:my\s+|the\s+)?(.+?)(?:\s+folder)?$",
            normalized,
        )
        if list_folder_match:
            return {"intent": "list_folder", "target": list_folder_match.group(1).strip(), "text": text}
        whats_in_match = re.match(r"^what'?s?\s+in\s+(?:my\s+|the\s+)?(.+?)(?:\s+folder)?$", normalized)
        if whats_in_match:
            return {"intent": "list_folder", "target": whats_in_match.group(1).strip(), "text": text}
        browse_match = re.match(r"^browse\s+(?:folder\s+|my\s+|the\s+)*(.+)$", normalized)
        if browse_match:
            return {"intent": "list_folder", "target": browse_match.group(1).strip(), "text": text}

        # "open browser" means the user's actual default browser (whichever app that is),
        # not a literal app named "browser" - must be checked before the generic
        # open_prefixes loop below, which would otherwise send "browser" to open_app()
        # and fail to find any such app.
        browser_terms = {
            "open browser", "open the browser", "open my browser", "open a browser",
            "open default browser", "open the default browser", "open my default browser",
            "open web browser", "open the web browser", "launch browser",
            "launch the browser", "launch my browser", "launch default browser",
        }
        if normalized in browser_terms:
            return {"intent": "open_browser", "text": text}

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
        open_prefixes = (
            "open ", "open my ", "open the ", "go to ", "go to my ", "visit ", "visit my ", "launch ",
            "switch to ", "switch to my ",
        )
        for prefix in open_prefixes:
            if normalized.startswith(prefix):
                target = normalized[len(prefix):].strip()
                # remove leading generic words that users may include
                target = re.sub(r'^(my|the|site|website|page)\s+', '', target)
                # expand shorthand/synonyms (e.g. "insta" -> "instagram")
                target = resolve_alias(target)
                # macOS app keys take priority over websites when both exist (e.g.
                # "whatsapp"/"spotify" have both a native app and a web version installed
                # users almost always mean the app they already have installed)
                if target in MAC_APPS:
                    return {"intent": "open_app", "target": target, "text": text}
                # direct site keys configured in SITES
                if target in SITES:
                    return {"intent": "open_site", "target": target, "text": text}
                # a local file/document (e.g. "report.pdf"), not a domain name
                if os.path.splitext(target)[1].lower() in FILE_EXTENSIONS:
                    return {"intent": "open_file", "target": target, "text": text}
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
