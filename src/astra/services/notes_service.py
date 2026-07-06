import datetime as dt

from ..config.settings import NOTES_FILE


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def add_note(text):
    note_text = (text or "").strip()
    if not note_text:
        return _reply("Tell me what you'd like me to note down.", ok=False)

    NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with NOTES_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {note_text}\n")

    return _reply(f"Noted: {note_text}", action="note_add")


def list_notes(limit=10):
    if not NOTES_FILE.exists():
        return _reply("You do not have any notes yet.", action="note_list")

    lines = [line.strip() for line in NOTES_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        return _reply("You do not have any notes yet.", action="note_list")

    recent = lines[-limit:]
    body = "\n".join(f"- {line}" for line in reversed(recent))
    return _reply(f"Your recent notes:\n{body}", action="note_list")


def clear_notes():
    if NOTES_FILE.exists():
        NOTES_FILE.unlink()
    return _reply("Cleared all your notes.", action="note_clear")
