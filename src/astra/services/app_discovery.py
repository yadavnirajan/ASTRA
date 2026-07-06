import os
from difflib import SequenceMatcher

APP_DIRECTORIES = [
    "/Applications",
    "/Applications/Utilities",
    "/System/Applications",
    "/System/Applications/Utilities",
    os.path.expanduser("~/Applications"),
]

EXACT_MATCH_SCORE = 1.0
SUBSTRING_MATCH_SCORE = 0.85
# Real single-typo queries score ~0.85-0.93 (e.g. "discrod"->"discord" = 0.857,
# "whatsap"->"whatsapp" = 0.933). Unrelated apps with the same letters in a different
# order (e.g. "xcode" vs an installed "Codex") can still score ~0.8 on pure character
# similarity, so the bar for auto-opening (not just suggesting) sits above that.
MATCH_THRESHOLD = 0.82
SUGGESTION_THRESHOLD = 0.3


def list_installed_apps():
    """Scan the standard macOS app directories and return {normalized_name: real_name}."""
    apps = {}
    for directory in APP_DIRECTORIES:
        try:
            entries = os.listdir(directory)
        except OSError:
            continue
        for entry in entries:
            if not entry.endswith(".app"):
                continue
            name = entry[: -len(".app")]
            apps.setdefault(name.lower(), name)
    return apps


def _score(query, key):
    if query == key:
        return EXACT_MATCH_SCORE
    if query in key or key in query:
        return SUBSTRING_MATCH_SCORE
    return SequenceMatcher(None, query, key).ratio()


def find_app(query):
    """Best-matching real app name installed on this Mac, or None."""
    normalized = (query or "").strip().lower()
    if not normalized:
        return None

    apps = list_installed_apps()
    if normalized in apps:
        return apps[normalized]

    best_score, best_name = 0.0, None
    for key, name in apps.items():
        score = _score(normalized, key)
        if score > best_score:
            best_score, best_name = score, name

    return best_name if best_score >= MATCH_THRESHOLD else None


def search_apps(query, limit=5):
    """Installed app names that loosely match query, best first — for suggestions."""
    normalized = (query or "").strip().lower()
    if not normalized:
        return []

    apps = list_installed_apps()
    scored = [(_score(normalized, key), name) for key, name in apps.items()]
    scored = [pair for pair in scored if pair[0] >= SUGGESTION_THRESHOLD]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [name for _, name in scored[:limit]]
