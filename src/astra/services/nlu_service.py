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
    "chat",
}

SYSTEM_PROMPT = (
    "You classify a single user utterance sent to a desktop voice assistant called Astra. "
    "Respond with ONLY a compact JSON object, no markdown fences, no explanation. "
    "The JSON must have exactly these keys: "
    '"intent" (one of: open_site, open_app, open_file, open_folder, reveal_in_finder, '
    'reminder, system, time, date, greeting, help, status, clear_chat, chat), '
    '"target" (the site, app, file, or folder name the user means, lowercase, or null), '
    '"reminder_text" (what to be reminded about, or null), '
    '"reminder_time" (the time/date phrase as the user said it, or null), '
    '"confidence" (a number from 0 to 1 for how sure you are). '
    'Intent meanings that are easy to confuse: "system" is for the user\'s computer/OS/hardware '
    '("what OS am I running", "check my system info"). "status" is only for questions about '
    "Astra's own AI chat backend/provider (\"are you using openai or ollama\", \"ai status\"). "
    'Use "chat" for anything conversational, a question, or that does not clearly match '
    "another intent. Never invent a target that was not implied by the text."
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
