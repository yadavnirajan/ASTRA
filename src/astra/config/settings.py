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
CREATOR_NAME = os.getenv("ASTRA_CREATOR_NAME", "Nirajan Yadav")
NLU_ENABLED = os.getenv("NLU_ENABLED", "true").strip().lower() not in {"0", "false", "no"}
NLU_CLASSIFY_TIMEOUT = float(os.getenv("NLU_CLASSIFY_TIMEOUT", "18"))
NLU_COOLDOWN_SECONDS = float(os.getenv("NLU_COOLDOWN_SECONDS", "20"))
NLU_CONFIDENCE_THRESHOLD = float(os.getenv("NLU_CONFIDENCE_THRESHOLD", "0.5"))
# A reasoning/"thinking" chat model (e.g. deepseek-r1) is slow and inconsistent for
# structured classification. Lets the classifier use a smaller/faster model than chat.
OLLAMA_NLU_MODEL = os.getenv("OLLAMA_NLU_MODEL", OLLAMA_MODEL)
# Ollama unloads an idle model from memory after ~5 minutes by default, so the very next
# request pays a slow "cold start" reload - this has repeatedly caused real, user-visible
# failures (classification timing out and falling back to chat, chat itself then timing
# out, or the small model hallucinating a nonsense answer under pressure). Keeping the
# model resident for longer during a session avoids paying that cost more than once.
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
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
    "whatsapp": "WhatsApp",
    "discord": "Discord",
    "zoom": "Zoom",
    "telegram": "Telegram",
    "viber": "Viber",
    "messenger": "Messenger",
    "signal": "Signal",
    "skype": "Skype",
    "teams": "Microsoft Teams",
    "wechat": "WeChat",
    "notion": "Notion",
    "figma": "Figma",
    "vlc": "VLC",
    "camera": "Photo Booth",
    "photo booth": "Photo Booth",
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
    "fb messenger": "messenger",
    "facebook messenger": "messenger",
    "ms teams": "teams",
    "microsoft teams": "teams",
}


def resolve_alias(target):
    normalized = (target or "").strip().lower()
    return ALIASES.get(normalized, normalized)


# macOS System Settings deep-link panes (best effort; bundle IDs vary a bit by OS version).
SETTINGS_PANES = {
    "wifi": "com.apple.preference.network",
    "network": "com.apple.preference.network",
    "bluetooth": "com.apple.preferences.Bluetooth",
    "sound": "com.apple.preference.sound",
    "display": "com.apple.preference.displays",
    "battery": "com.apple.preference.battery",
    "general": "com.apple.preference.general",
    "privacy": "com.apple.preference.security",
    "security": "com.apple.preference.security",
    "storage": "com.apple.preference.general",
}

SEARCH_ENGINES = {
    "google": "https://www.google.com/search?q={query}",
    "youtube": "https://www.youtube.com/results?search_query={query}",
    "github": "https://github.com/search?q={query}",
    "amazon": "https://www.amazon.com/s?k={query}",
    "bing": "https://www.bing.com/search?q={query}",
    "duckduckgo": "https://duckduckgo.com/?q={query}",
}

NOTES_FILE = Path.home() / ".astra" / "notes.txt"
PREFERENCES_FILE = Path.home() / ".astra" / "preferences.json"

# Extensions that mean "this is a local file", not a domain name, even though it has a dot
# in it (e.g. "open report.pdf" should not be treated like "open facebook.com").
FILE_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt", ".md", ".csv", ".json", ".xlsx", ".xls",
    ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".zip", ".rar",
    ".py", ".js", ".html", ".css", ".mp3", ".mp4", ".mov", ".log", ".rtf",
    ".pages", ".key", ".numbers", ".xml", ".yaml", ".yml",
}
