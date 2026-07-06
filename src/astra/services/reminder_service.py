import json
import re
import subprocess
import threading
import time as time_module
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import dateparser
from dateparser.search import search_dates

REMINDERS_FILE = Path.home() / ".astra" / "reminders.json"
_lock = threading.Lock()

RECURRENCE_PHRASES = {
    "daily": ("every day", "each day", "daily"),
    "weekly": ("every week", "each week", "weekly"),
}

_TRAILING_FILLER = re.compile(r"\s+(?:next|this|on|at|for|in|that|to)\s*$", re.IGNORECASE)
_LEADING_FILLER = re.compile(r"^(?:that|to)\s+", re.IGNORECASE)


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _load():
    if not REMINDERS_FILE.exists():
        return []
    try:
        return json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []


def _save(reminders):
    REMINDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    REMINDERS_FILE.write_text(json.dumps(reminders, indent=2), encoding="utf-8")


def _detect_recurrence(text):
    lowered = (text or "").lower()
    for recurrence, phrases in RECURRENCE_PHRASES.items():
        for phrase in phrases:
            if phrase in lowered:
                cleaned = re.sub(re.escape(phrase), "", text or "", flags=re.IGNORECASE)
                return recurrence, cleaned
    return None, text


def _clean_task(text):
    cleaned = (text or "").strip()
    while True:
        stripped = _TRAILING_FILLER.sub("", cleaned)
        if stripped == cleaned:
            break
        cleaned = stripped
    cleaned = _LEADING_FILLER.sub("", cleaned)
    return cleaned.strip(" ,.")


def _dateparser_settings():
    return {"PREFER_DATES_FROM": "future", "RELATIVE_BASE": datetime.now()}


def _parse_due(text, time_phrase):
    settings = _dateparser_settings()

    if time_phrase:
        due = dateparser.parse(time_phrase, settings=settings)
        return due, _clean_task(text)

    found = search_dates(text or "", settings=settings)
    if not found:
        return None, _clean_task(text)

    # Re-parse the located phrase directly rather than trusting search_dates' own
    # returned value: it can badly mis-resolve combined weekday+time phrases
    # (e.g. "monday at 9am" -> months in the future) even though dateparser.parse
    # on that exact substring is correct.
    phrase, _unused = found[-1]
    due = dateparser.parse(phrase, settings=settings)
    remaining = (text or "").replace(phrase, "").strip()
    return due, _clean_task(remaining)


def add_reminder(text, time_phrase=None):
    recurrence, text_without_recurrence = _detect_recurrence(text)
    if time_phrase:
        _, time_phrase_wo = _detect_recurrence(time_phrase)
        time_phrase = time_phrase_wo or time_phrase

    due, task = _parse_due(text_without_recurrence, time_phrase)

    if not task:
        return _reply("Tell me what to remind you about.", ok=False)
    if not due:
        return _reply(
            f'I could not figure out when to remind you about "{task}". Try something like '
            '"remind me to call mom at 5pm" or "remind me to stretch in 30 minutes".',
            ok=False,
        )
    if due <= datetime.now():
        due = due + timedelta(days=1)

    reminder = {
        "id": uuid.uuid4().hex[:8],
        "text": task,
        "due": due.isoformat(),
        "recurrence": recurrence,
    }

    with _lock:
        reminders = _load()
        reminders.append(reminder)
        _save(reminders)

    when = due.strftime("%A, %B %d at %I:%M %p")
    suffix = f" (repeats {recurrence})" if recurrence else ""
    return _reply(f'Okay, I will remind you to "{task}" on {when}{suffix}.', action="reminder_added")


def list_reminders():
    with _lock:
        reminders = sorted(_load(), key=lambda r: r["due"])

    if not reminders:
        return _reply("You do not have any upcoming reminders.", action="reminder_list")

    lines = []
    for reminder in reminders:
        due = datetime.fromisoformat(reminder["due"])
        suffix = f" (repeats {reminder['recurrence']})" if reminder.get("recurrence") else ""
        lines.append(f"- {reminder['text']} — {due.strftime('%a %b %d, %I:%M %p')}{suffix}")

    return _reply("Your upcoming reminders:\n" + "\n".join(lines), action="reminder_list")


def cancel_reminder(query):
    query_text = (query or "").strip().lower()
    if not query_text:
        return _reply("Tell me which reminder to cancel.", ok=False)

    with _lock:
        reminders = _load()
        matches = [r for r in reminders if query_text in r["text"].lower()]
        if not matches:
            return _reply(f'I could not find a reminder matching "{query}".', ok=False)
        remaining = [r for r in reminders if r not in matches]
        _save(remaining)

    names = ", ".join(m["text"] for m in matches)
    return _reply(f"Cancelled reminder(s): {names}.", action="reminder_cancelled")


def _notify(reminder):
    message = reminder["text"].replace('"', "'").replace("\\", "")
    script = f'display notification "{message}" with title "Astra Reminder" sound name "Glass"'
    try:
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True, timeout=10)
    except Exception:
        pass


def check_due_reminders(now=None):
    """Fire notifications for anything due, reschedule recurring ones, drop one-off ones. Returns how many fired."""
    now = now or datetime.now()
    fired = 0

    with _lock:
        reminders = _load()
        changed = False
        remaining = []
        for reminder in reminders:
            due = datetime.fromisoformat(reminder["due"])
            if due > now:
                remaining.append(reminder)
                continue

            _notify(reminder)
            fired += 1
            changed = True

            if reminder.get("recurrence") == "daily":
                reminder["due"] = (due + timedelta(days=1)).isoformat()
                remaining.append(reminder)
            elif reminder.get("recurrence") == "weekly":
                reminder["due"] = (due + timedelta(weeks=1)).isoformat()
                remaining.append(reminder)
            # one-off reminders are simply dropped after firing

        if changed:
            _save(remaining)

    return fired


def start_scheduler(interval_seconds=20):
    def loop():
        while True:
            try:
                check_due_reminders()
            except Exception:
                pass
            time_module.sleep(interval_seconds)

    thread = threading.Thread(target=loop, daemon=True, name="astra-reminder-scheduler")
    thread.start()
    return thread
