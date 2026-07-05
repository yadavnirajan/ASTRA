from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[3]
START_SOUND = BASE_DIR / "frontend" / "assets" / "audio" / "start_sound.mp3"
ENV_FILE = BASE_DIR / ".env"


def load_env_file():
    if not ENV_FILE.exists():
        return

    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        clean_line = line.strip()
        if not clean_line or clean_line.startswith("#") or "=" not in clean_line:
            continue
        key, value = clean_line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5")
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").strip().lower()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MAX_HISTORY_ITEMS = 12
PLACEHOLDER_KEYS = {"", "your_api_key_here", "sk-your-api-key-here"}
NLU_ENABLED = os.getenv("NLU_ENABLED", "true").strip().lower() not in {"0", "false", "no"}
NLU_CLASSIFY_TIMEOUT = float(os.getenv("NLU_CLASSIFY_TIMEOUT", "10"))
NLU_COOLDOWN_SECONDS = float(os.getenv("NLU_COOLDOWN_SECONDS", "20"))
NLU_CONFIDENCE_THRESHOLD = float(os.getenv("NLU_CONFIDENCE_THRESHOLD", "0.5"))
# A reasoning/"thinking" chat model (e.g. deepseek-r1) is slow and inconsistent for
# structured classification. Lets the classifier use a smaller/faster model than chat.
OLLAMA_NLU_MODEL = os.getenv("OLLAMA_NLU_MODEL", OLLAMA_MODEL)
SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
    "whatsapp": "https://web.whatsapp.com",
    "maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
    "docs": "https://docs.google.com",
    "sheets": "https://sheets.google.com",
    "chatgpt": "https://chat.openai.com",
    "amazon": "https://www.amazon.com",
    "spotify": "https://open.spotify.com",
}
MAC_APPS = {
    "calculator": "Calculator",
    "calendar": "Calendar",
    "notes": "Notes",
    "terminal": "Terminal",
    "safari": "Safari",
    "finder": "Finder",
    "mail": "Mail",
    "messages": "Messages",
    "music": "Music",
    "photos": "Photos",
    "preview": "Preview",
    "reminders": "Reminders",
    "xcode": "Xcode",
    "slack": "Slack",
    "spotify": "Spotify",
    "chrome": "Google Chrome",
    "vscode": "Visual Studio Code",
    "word": "Microsoft Word",
    "excel": "Microsoft Excel",
    "powerpoint": "Microsoft PowerPoint",
    "system settings": "System Settings",
}

# Shorthand/synonyms users commonly say, mapped to a canonical SITES/MAC_APPS key.
ALIASES = {
    "insta": "instagram",
    "ig": "instagram",
    "fb": "facebook",
    "yt": "youtube",
    "li": "linkedin",
    "gh": "github",
    "tw": "twitter",
    "wa": "whatsapp",
    "gpt": "chatgpt",
    "chat gpt": "chatgpt",
    "code": "vscode",
    "vs code": "vscode",
    "visual studio code": "vscode",
    "code editor": "vscode",
    "my code editor": "vscode",
    "google chrome": "chrome",
    "google drive": "drive",
    "google docs": "docs",
    "google sheets": "sheets",
    "google maps": "maps",
    "settings": "system settings",
    "preferences": "system settings",
}


def resolve_alias(target):
    normalized = (target or "").strip().lower()
    return ALIASES.get(normalized, normalized)
