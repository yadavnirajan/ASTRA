import base64
from email.mime.text import MIMEText
from pathlib import Path

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    GOOGLE_LIBS_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    GOOGLE_LIBS_AVAILABLE = False

# Scopes are minimal: create/send mail only, no read access to the inbox.
SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
]

CREDENTIALS_FILE = Path.home() / ".astra" / "gmail_credentials.json"
TOKEN_FILE = Path.home() / ".astra" / "gmail_token.json"

_service_cache = None


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def is_configured():
    return GOOGLE_LIBS_AVAILABLE and CREDENTIALS_FILE.exists()


def _get_credentials():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())

    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
        # Opens the user's browser for a one-time consent screen; blocks until granted.
        creds = flow.run_local_server(port=0)

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _get_service():
    global _service_cache
    if _service_cache is not None:
        return _service_cache
    creds = _get_credentials()
    _service_cache = build("gmail", "v1", credentials=creds)
    return _service_cache


def _build_raw_message(to, subject, body):
    message = MIMEText(body or "")
    message["to"] = to
    message["subject"] = subject or "(no subject)"
    return base64.urlsafe_b64encode(message.as_bytes()).decode()


def _not_configured_reply():
    if not GOOGLE_LIBS_AVAILABLE:
        return _reply(
            "Gmail support isn't installed. Run: pip install -r requirements.txt", ok=False
        )
    return _reply(
        f"Gmail isn't set up yet. Add your OAuth client credentials file at "
        f"{CREDENTIALS_FILE} — see the README for setup steps.",
        ok=False,
    )


def create_draft(to, subject, body):
    to = (to or "").strip()
    if not to or "@" not in to:
        return _reply("Tell me a valid email address to draft this to.", ok=False)
    if not is_configured():
        return _not_configured_reply()

    try:
        service = _get_service()
        raw = _build_raw_message(to, subject, body)
        service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    except Exception as error:
        return _reply(f"Could not create the draft: {error}", ok=False)

    return _reply(
        f"Saved a draft email to {to} with subject '{subject or '(no subject)'}'. "
        "Check Gmail to review and send it.",
        action="draft_email",
    )


def send_email(to, subject, body):
    to = (to or "").strip()
    if not to or "@" not in to:
        return _reply("Tell me a valid email address to send this to.", ok=False)
    if not is_configured():
        return _not_configured_reply()

    try:
        service = _get_service()
        raw = _build_raw_message(to, subject, body)
        service.users().messages().send(userId="me", body={"raw": raw}).execute()
    except Exception as error:
        return _reply(f"Could not send the email: {error}", ok=False)

    return _reply(
        f"Sent an email to {to} with subject '{subject or '(no subject)'}'.",
        action="email_sent",
    )
