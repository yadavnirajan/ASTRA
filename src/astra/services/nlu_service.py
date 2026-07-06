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
    OLLAMA_NLU_MODEL,
    OPENAI_MODEL,
)

KNOWN_INTENTS = {
    "open_site",
    "open_app",
    "open_file",
    "open_folder",
    "reveal_in_finder",
    "reminder",
    "system",
    "time",
    "date",
    "greeting",
    "help",
    "status",
    "clear_chat",
    "volume",
    "screenshot",
    "lock_screen",
    "sleep_display",
    "power_action",
    "empty_trash",
    "quit_app",
    "open_settings_pane",
    "note_add",
    "note_list",
    "note_clear",
    "copy_last_reply",
    "web_search",
    "reminder_list",
    "reminder_cancel",
    "summarize_file",
    "list_folder",
    "creator",
    "identity",
    "send_email",
    "draft_email",
    "chat",
}

SYSTEM_PROMPT = (
    "Classify one utterance for the desktop assistant Astra. Reply with ONLY compact JSON, "
    "no markdown, no explanation. Keys exactly: intent, target, reminder_text, reminder_time, "
    "email_subject, email_body, confidence.\n"
    "intent: open_site, open_app, open_file, open_folder, reveal_in_finder, reminder, reminder_list, "
    "reminder_cancel, system, time, date, greeting, help, status, clear_chat, volume, screenshot, "
    "lock_screen, sleep_display, power_action, empty_trash, quit_app, open_settings_pane, note_add, "
    "note_list, note_clear, copy_last_reply, web_search, summarize_file, list_folder, creator, "
    "identity, send_email, draft_email, chat.\n"
    "target (lowercase, or null): site/app/file/folder name for open_*; 0-100 or up/down/mute/unmute "
    "for volume; app name for quit_app; pane (wifi/bluetooth/sound/display/battery/general) for "
    "open_settings_pane; note text for note_add; search phrase for web_search; restart/shut down/"
    "log out for power_action; which reminder to cancel for reminder_cancel; file name to summarize "
    "for summarize_file; folder name for list_folder; recipient name or email address for "
    "send_email/draft_email.\n"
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
    "system = computer/OS/hardware questions only. status = Astra's own AI provider only, e.g. "
    '"are you using openai or ollama". power_action = restart/shutdown/logout ONLY, never sleep_display '
    "or lock_screen. web_search = ONLY when the user explicitly asks to search/google/look something "
    'up in a browser (e.g. "search google for X", "look up X"). A general-knowledge question Astra '
    'can just answer directly (e.g. "what is the capital of France") is chat, NOT web_search. '
    "summarize_file = the user wants the CONTENT/overview/gist of one specific file read and "
    'summarized (e.g. "summarize report.pdf", "give me an overview of the notes file"). '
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
