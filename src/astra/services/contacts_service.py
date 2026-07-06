import json
from pathlib import Path

CONTACTS_FILE = Path.home() / ".astra" / "contacts.json"


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _load():
    if not CONTACTS_FILE.exists():
        return {}
    try:
        return json.loads(CONTACTS_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _save(contacts):
    CONTACTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONTACTS_FILE.write_text(json.dumps(contacts, indent=2), encoding="utf-8")


def add_contact(name, email):
    name_clean = (name or "").strip()
    email_clean = (email or "").strip()
    if not name_clean or "@" not in email_clean:
        return _reply("Tell me a name and a valid email address, e.g. 'add contact mom as mom@example.com'.", ok=False)

    contacts = _load()
    contacts[name_clean.lower()] = email_clean
    _save(contacts)
    return _reply(f"Saved {name_clean} as {email_clean}.", action="contact_added")


def resolve_contact(name_or_email):
    """Return a usable email address for a name or raw email, or None if unresolvable."""
    text = (name_or_email or "").strip()
    if not text:
        return None
    if "@" in text:
        return text
    return _load().get(text.lower())


def list_contacts():
    contacts = _load()
    if not contacts:
        return _reply("You do not have any saved contacts yet.", action="contact_list")

    lines = [f"- {name.title()}: {email}" for name, email in sorted(contacts.items())]
    return _reply("Your saved contacts:\n" + "\n".join(lines), action="contact_list")
