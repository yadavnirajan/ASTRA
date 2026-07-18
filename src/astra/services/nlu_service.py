import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None

from ..config.settings import (
    NLU_CLASSIFY_TIMEOUT,
    NLU_COOLDOWN_SECONDS,
    NLU_CONFIDENCE_THRESHOLD,
    NLU_ENABLED,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NLU_MODEL,
    OPENAI_MODEL,
)

KNOWN_INTENTS = {
    "open_site",
    "open_app",
    "open_browser",
    "open_file",
    "open_folder",
    "reveal_in_finder",
    "reminder",
    "system",
    "battery",
    "time",
    "date",
    "greeting",
    "help",
    "status",
    "clear_chat",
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
    "send_email",
    "draft_email",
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
    "chat",
}

SYSTEM_PROMPT = (
    "Classify one utterance for the desktop assistant Astra. Reply with ONLY compact JSON, "
    "no markdown, no explanation. Keys exactly: intent, target, reminder_text, reminder_time, "
    "email_subject, email_body, confidence.\n"
    "intent: open_site, open_app, open_browser, open_file, open_folder, reveal_in_finder, reminder, reminder_list, "
    "reminder_cancel, system, battery, time, date, greeting, help, status, clear_chat, volume, volume_status, "
    "screenshot, lock_screen, sleep_display, power_action, empty_trash, quit_app, close_folder, "
    "open_settings_pane, note_add, note_list, note_clear, copy_last_reply, play_song, web_search, "
    "summarize_file, summarize_screen, list_folder, creator, identity, activity_status, wellbeing, listening_check, send_email, draft_email, "
    "minimize_window, maximize_window, exit_fullscreen, close_window, switch_app, media_control, "
    "skip_ad, type_text, keyboard_action, brightness, show_desktop, open_spotlight, close_spotlight, "
    "mission_control, close_mission_control, open_launchpad, close_launchpad, hide_app, hide_others, "
    "switch_space, new_finder_window, force_quit, chat.\n"
    "target (lowercase, or null): site/app/file/folder name for open_*; 0-100 or up/down/mute/unmute "
    "for volume; app name for quit_app; folder name for close_folder (null if the user did not name "
    "one, e.g. just \"close this folder\"); pane (wifi/bluetooth/sound/display/battery/general) for "
    "open_settings_pane; note text for note_add; search phrase for web_search; restart/shut down/"
    "log out for power_action; which reminder to cancel for reminder_cancel; file name to summarize "
    "for summarize_file; summarize_screen has no target (always null); folder name for list_folder; "
    "recipient name or email address for "
    "send_email/draft_email; app name or null for minimize_window/maximize_window/exit_fullscreen "
    "(null means whatever is currently frontmost); play/pause/playpause/next/previous for "
    "media_control; skip_ad has no target (always null); the exact text to type for type_text; "
    "enter/escape/tab/shift_tab/page_up/page_down for keyboard_action; up/down for brightness; "
    "next/previous for switch_space; app name for force_quit; show_desktop/open_spotlight/"
    "close_spotlight/mission_control/close_mission_control/open_launchpad/close_launchpad/hide_app/"
    "hide_others/new_finder_window all have no target (always null). close_spotlight/"
    "close_mission_control/close_launchpad = dismissing that overlay (e.g. \"close launchpad\") - "
    "these are NOT quit_app, since Spotlight/Mission Control/Launchpad are toggle overlays, not "
    "apps to quit.\n"
    "reminder_text, reminder_time: only set for intent=reminder (a NEW reminder being created), "
    "else null. reminder_list is for viewing existing reminders, never set reminder_text/reminder_time "
    "for it.\n"
    "email_subject, email_body: only set for send_email/draft_email, else null. email_body is the "
    "message content the user dictated; email_subject is a short subject line - infer a reasonable "
    "one from the body if the user did not state one explicitly. send_email = the user wants it "
    'sent right now (e.g. "send an email to X saying Y", "email X about Y"). draft_email = the '
    'user explicitly wants a draft/review first, not sent yet (e.g. "draft an email to X", "write '
    'an email to X but don\'t send it"). Default to send_email when it is ambiguous whether they '
    "want it sent immediately.\n"
    "confidence: 0-1.\n"
    "system = general computer/OS overview questions (e.g. \"system info\", \"about this "
    'computer\") - a broad summary, NOT specifically about the battery. battery = ONLY '
    'battery/charge questions (e.g. "battery percentage", "how much battery do I have", '
    '"battery status") - use battery instead of system whenever battery/charge is the '
    "specific thing asked about, so the reply is just that, not a whole system rundown. "
    'status = ONLY Astra\'s own AI chat provider, e.g. "are you using openai or ollama", '
    '"ai status" - NEVER battery, disk, or any hardware question, even though the word '
    '"status" sounds similar to "battery status" - a battery question is always battery, '
    'never status. volume_status = ONLY asking what the CURRENT speaker/output volume '
    'level is (e.g. "what is the volume percentage", "how loud is it", "current volume") - '
    "this is never battery, even though both can be phrased as \"what is the X "
    "percentage\" - volume is about sound loudness, battery is about charge remaining, "
    "these are never the same question no matter how similarly worded. volume (not "
    "volume_status) is for SETTING/adjusting volume (up/down/mute/a number), never for "
    "asking what it currently is. open_browser = the user wants their default web browser opened, "
    'without naming a specific one (e.g. "open browser", "open my default browser") - '
    "target is null. If they name a specific browser (e.g. \"open chrome\", \"open "
    'safari"), that is open_app instead, not open_browser. '
    'identity = asking what/who Astra IS (e.g. "who are you", "what are you", "what is your '
    'name") - a one-time introduction question. activity_status = asking what Astra is '
    'CURRENTLY DOING right now (e.g. "what are you doing", "what are you up to") - these '
    'look similar ("what are you" vs "what are you doing") but are different questions: '
    "identity answers who/what Astra is, activity_status answers what it is doing at this "
    "moment - never classify an activity_status phrasing as identity just because it starts "
    'with "what are you". '
    "power_action = restart/shutdown/logout ONLY, never sleep_display "
    "or lock_screen. close_folder = closing an already-open Finder folder window "
    '(e.g. "close the downloads folder", "close this folder window") - target is the folder\'s '
    "name, or null if unspecified. This is NOT quit_app: quit_app fully quits an application "
    "(e.g. \"close photos\", \"quit spotify\"), close_folder only dismisses a Finder window "
    "showing a folder's contents. web_search = ONLY when the user explicitly asks to search/google/look something "
    'up in a browser (e.g. "search google for X", "look up X"). A general-knowledge question Astra '
    'can just answer directly (e.g. "what is the capital of France") is chat, NOT web_search. '
    'play_song = the user wants a NEW, unspecified song played (e.g. "play a song", "play '
    'some music", "put on a song for me"), whether or not they name a specific song yet - '
    "target is always null for this (Astra asks for the song name as a separate follow-up "
    "turn, it is never parsed out of this utterance). This is NOT media_control: media_control "
    'controls whatever is ALREADY playing (e.g. "pause", "resume", "next track", "play next '
    'song", "play previous track") - it never opens anything new, even though phrases like '
    '"play next song" start with the word "play". The presence of "next"/"previous"/"last" is '
    "the deciding signal: with one of those, it is always media_control (target next/previous), "
    "never play_song, regardless of the leading verb. play_song is only for starting something "
    'brand new with no next/previous direction implied. The article matters too: "play A song"/'
    '"play SOME music" (indefinite - nothing specific in mind yet) is play_song, but "play/resume '
    'THE music"/"THE song"/"THE video" (definite - referring to something already known, e.g. a '
    'paused video) is media_control target play - the user wants to continue what is already '
    "there, not start something unrelated. skip_ad = specifically "
    'skipping a video advertisement (e.g. "skip", "skip the ad", "click skip", "click on '
    'skip") - this is NOT media_control\'s "next" target: skip_ad clicks a video player\'s '
    "ad-skip button, it never advances to a different song/track. minimize_window/"
    "maximize_window/exit_fullscreen = window management, not quitting an app - this is NOT "
    'quit_app: "minimize photos" leaves Photos running, just hides its window, while "quit '
    'photos"/"close photos" ends the app entirely. close_window = closes only the frontmost '
    'window (e.g. "close this window") - distinct from close_folder (a Finder folder window '
    "specifically) and quit_app (the whole application). show_desktop = hiding EVERY window at "
    'once to reveal the desktop (e.g. "show desktop", "take me to the desktop", "minimize all '
    'windows", "minimize all tabs") - target is always null. This is NOT minimize_window: '
    "minimize_window always affects exactly one specific app (named, or the current frontmost "
    "one), while show_desktop always affects everything at once with no single app in mind - "
    'if the phrase says "all" or names no particular app, it is show_desktop. force_quit = '
    "forcibly terminating an UNRESPONSIVE/frozen app with no chance to save its work (e.g. "
    '"force quit photoshop", "force close this frozen app") - target is the app name. This is '
    'NOT quit_app: quit_app ("quit photos", "close spotify") is the normal, graceful quit '
    "already handled elsewhere - only use force_quit when the user explicitly says "
    '"force quit"/"force close", or clearly describes the app as frozen/unresponsive/not '
    "responding. type_text = the user is dictating "
    'literal text to be typed into whatever app/field currently has focus (e.g. "type hello '
    'world", "dictate this is a test") - target is the exact text, preserving their wording, '
    "never summarized or altered. keyboard_action = pressing a specific key "
    '(enter/escape/tab/shift+tab) or scrolling (page up/down), e.g. "press enter", "scroll '
    'down". '
    "summarize_file = the user wants the CONTENT/overview/gist of one specific file read and "
    'summarized (e.g. "summarize report.pdf", "give me an overview of the notes file") - target '
    'is always the named file. summarize_screen = the user wants to know what is CURRENTLY '
    'VISIBLE on their screen right now (e.g. "what\'s on my screen", "summarize my screen", '
    '"what am I looking at") - target is always null, this never names a file; if a file/document '
    "is named, it is summarize_file instead, never summarize_screen. "
    "list_folder = the user wants to see what files/items EXIST inside a folder/directory "
    '(e.g. "what\'s in my downloads folder", "list files in Documents"). If the target sounds '
    "like a single document (has or implies a file extension, or is called \"file\"/\"document\"), "
    "it is summarize_file, not list_folder. "
    'creator = the user asks who built/made/created/developed Astra itself (e.g. "who made '
    'you", "who is your developer", "who built this app"). This is different from status, '
    "which is about the AI provider/model, not who built the assistant. "
    'identity = the user asks what/who Astra IS, its name, or purpose (e.g. "who are you", '
    '"what are you", "tell me about yourself", "what is your name"). identity is NOT the same '
    'as creator: "who are you" asks about Astra itself, "who made you"/"who built you" asks '
    "about the developer. Never classify a bare \"who are you\" as creator. "
    'wellbeing = a casual check-in on how Astra is doing (e.g. "how are you", "how are you '
    'doing", "are you okay"). wellbeing is NOT identity: identity asks WHAT Astra is (its '
    'nature/name/purpose), wellbeing asks HOW it is feeling right now - small talk, not a '
    "request for a description of the assistant. "
    'listening_check = the user is checking whether Astra is actively listening/paying '
    'attention (e.g. "are you listening", "are you there", "can you hear me") - this is '
    "NOT wellbeing, even though both start with \"are you\" - wellbeing asks how Astra "
    "feels, listening_check asks whether it is currently hearing/paying attention. Never "
    'classify "are you listening" as wellbeing. '
    "chat = conversational or anything unmatched. Never invent a target."
)

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(raw_text):
    if not raw_text:
        return None
    match = _JSON_BLOCK.search(raw_text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except ValueError:
        return None


def _normalize_result(payload):
    if not isinstance(payload, dict):
        return None

    intent = str(payload.get("intent") or "").strip().lower()
    if intent not in KNOWN_INTENTS:
        return None

    try:
        confidence = float(payload.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0

    target = payload.get("target")
    target = str(target).strip().lower() if target else None

    return {
        "intent": intent,
        "target": target,
        "reminder_text": (payload.get("reminder_text") or None),
        "reminder_time": (payload.get("reminder_time") or None),
        "email_subject": (payload.get("email_subject") or None),
        "email_body": (payload.get("email_body") or None),
        "confidence": confidence,
    }


class NluService:
    """LLM-backed intent classifier used to catch natural phrasing the regex parser misses.

    Uses whichever provider the given AIService is currently set to, so runtime
    `use openai` / `use ollama` switches apply here too. Fails soft: any error,
    timeout, or low-confidence result returns None so the caller can fall back
    to plain chat instead of guessing wrong.
    """

    def __init__(self, ai_service):
        self.ai_service = ai_service
        self._unavailable_until = 0.0

    def _on_cooldown(self):
        return time.monotonic() < self._unavailable_until

    def _start_cooldown(self):
        self._unavailable_until = time.monotonic() + NLU_COOLDOWN_SECONDS

    def classify(self, text):
        if not NLU_ENABLED or not (text or "").strip():
            return None
        if self._on_cooldown():
            return None

        provider = self.ai_service.get_provider()
        try:
            if provider == "ollama":
                result = self._classify_ollama(text)
            else:
                result = self._classify_openai(text)
        except Exception:
            self._start_cooldown()
            return None

        if result is None:
            self._start_cooldown()
            return None

        if result["confidence"] < NLU_CONFIDENCE_THRESHOLD:
            return None

        return result

    def _get_classifier_model(self):
        return os.getenv("OLLAMA_NLU_MODEL", OLLAMA_NLU_MODEL)

    def _classify_ollama(self, text):
        payload = {
            "model": self._get_classifier_model(),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            "format": "json",
            "think": False,  # skip chain-of-thought on reasoning models; we only need a label
            "stream": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
        }
        request = Request(
            f"{self.ai_service._get_ollama_host()}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=NLU_CLASSIFY_TIMEOUT) as response:
                content = response.read().decode("utf-8")
        except (HTTPError, URLError, TimeoutError):
            return None

        try:
            body = json.loads(content) if content else {}
        except ValueError:
            return None

        raw_text = body.get("message", {}).get("content", "")
        return _normalize_result(_extract_json(raw_text))

    def _classify_openai(self, text):
        if OpenAI is None:
            return None

        client = OpenAI(timeout=NLU_CLASSIFY_TIMEOUT)
        response = client.responses.create(
            model=OPENAI_MODEL,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        )

        raw_text = getattr(response, "output_text", "") or ""
        return _normalize_result(_extract_json(raw_text))
