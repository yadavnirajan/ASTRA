import platform
import subprocess
import webbrowser
import os
import re
import tempfile
from difflib import SequenceMatcher
from urllib.parse import urlparse

from ..config.settings import MAC_APPS, SITES, BASE_DIR
from pathlib import Path

# Locations to search when a bare filename is provided. Can be overridden in tests.
HOME = str(Path.home())
SEARCH_LOCATIONS = [
    os.getcwd(),
    str(BASE_DIR),
    HOME,
    os.path.join(HOME, "Desktop"),
    os.path.join(HOME, "Downloads"),
    os.path.join(HOME, "Documents"),
    tempfile.gettempdir(),
]


def _normalize_text(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _tokenize(text):
    return [token for token in _normalize_text(text).split() if token]


def _score_path(query, path):
    query_norm = _normalize_text(query)
    if not query_norm:
        return 0.0

    name = os.path.basename(path.rstrip(os.sep))
    name_norm = _normalize_text(name)
    full_norm = _normalize_text(path)
    query_tokens = set(_tokenize(query_norm))
    name_tokens = set(_tokenize(name_norm))

    if not name_norm:
        return 0.0

    if query_norm == name_norm:
        return 1.0
    if name_norm.startswith(query_norm) or query_norm.startswith(name_norm):
        return 0.9
    if query_norm in name_norm or name_norm in query_norm:
        return 0.75

    overlap = len(query_tokens & name_tokens)
    ratio = SequenceMatcher(None, query_norm, name_norm).ratio()
    parent_overlap = len(query_tokens & set(_tokenize(full_norm)))
    return min(0.99, 0.55 * ratio + 0.15 * overlap + 0.05 * parent_overlap)


def _search_related_paths(query, path_type="any", limit=8):
    if not query:
        return []

    query_text = (query or "").strip()
    if query_text.startswith("http://") or query_text.startswith("https://"):
        return []

    matches = []
    seen = set()
    for base in SEARCH_LOCATIONS:
        if not base or not os.path.exists(base):
            continue
        try:
            for current_dir, dirs, files in os.walk(base):
                if current_dir in seen:
                    continue
                seen.add(current_dir)
                if path_type in {"any", "folder"}:
                    for name in dirs:
                        full_path = os.path.abspath(os.path.join(current_dir, name))
                        if not os.path.exists(full_path):
                            continue
                        score = _score_path(query_text, full_path)
                        if score >= 0.25:
                            matches.append((score, "folder", full_path))
                if path_type in {"any", "file"}:
                    for name in files:
                        full_path = os.path.abspath(os.path.join(current_dir, name))
                        if not os.path.exists(full_path):
                            continue
                        score = _score_path(query_text, full_path)
                        if score >= 0.25:
                            matches.append((score, "file", full_path))
        except OSError:
            continue

    matches.sort(key=lambda item: item[0], reverse=True)
    return matches[:limit]


def _resolve_path(p, path_type="any", allow_fuzzy=True):
    """Resolve a user-provided path or bare name to an existing filesystem path.

    - If p is absolute or contains a path separator, expanduser and return if exists.
    - If p is a bare name, search through SEARCH_LOCATIONS for an exact match first.
    - When allow_fuzzy is True, it can fall back to fuzzy related matches.
    Returns the first matching absolute path or None if not found.
    """
    if not p:
        return None

    p = p.strip()
    if p.startswith("http://") or p.startswith("https://"):
        return None

    expanded = os.path.expanduser(p)
    if os.path.isabs(expanded) or os.path.sep in p:
        candidate = os.path.abspath(expanded)
        if os.path.exists(candidate):
            return candidate
        return None

    for base in SEARCH_LOCATIONS:
        candidate = os.path.join(base, p)
        if os.path.exists(candidate):
            return os.path.abspath(candidate)

    if allow_fuzzy:
        related = _search_related_paths(p, path_type=path_type, limit=1)
        if related:
            return related[0][2]
    return None


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _format_suggestions(matches):
    return [
        {"name": os.path.basename(item[2]), "path": item[2], "type": item[1]}
        for item in (matches or [])
    ]


def open_app(app_key):
    if platform.system() != "Darwin":
        return _reply("Opening apps is currently configured for macOS only.", ok=False)

    app_name = MAC_APPS.get(app_key)
    if not app_name:
        apps = ", ".join(sorted(MAC_APPS))
        return _reply(f"I can open these apps right now: {apps}.", ok=False)

    subprocess.Popen(["open", "-a", app_name])
    return _reply(f"Opening {app_name}.", action="open_app")


def open_site(site_key):
    normalized = (site_key or "").strip().lower()
    if not normalized:
        return _reply("Please tell me which site you want to open.", ok=False)

    if normalized.startswith("http://") or normalized.startswith("https://"):
        url = normalized
        label = normalized
    else:
        url = SITES.get(normalized)
        label = normalized
        if not url:
            if "." in normalized:
                url = f"https://{normalized}" if not normalized.startswith("http") else normalized
            else:
                sites = ", ".join(sorted(SITES))
                return _reply(f"I can open these sites right now: {sites}.", ok=False)

    webbrowser.open(url)
    if label.startswith(("http://", "https://")):
        display_name = urlparse(label).netloc.replace("www.", "", 1)
    else:
        display_name = label
    return _reply(f"Opening {display_name.title()}.", action="open_site")


def get_system_info():
    return _reply(f"You are running {platform.system()} {platform.release()}.")


def open_file(path):
    p = (path or "").strip()
    if not p:
        return _reply("Please specify a file to open.", ok=False)

    resolved = _resolve_path(p, path_type="file", allow_fuzzy=False)
    if not resolved:
        suggestions = _search_related_paths(p, path_type="file", limit=5)
        if suggestions:
            items = "\n".join(f"- {os.path.basename(item[2])}" for item in suggestions)
            return _reply(
                f"I found these related files:\n{items}",
                action="search_results",
                ok=False,
                suggestions=_format_suggestions(suggestions),
            )
        return _reply(f"Could not find file: {p}", ok=False)

    try:
        subprocess.Popen(["open", resolved])
        return _reply(f"Opening file {resolved}.", action="open_file")
    except Exception as e:
        return _reply(f"Failed to open file: {e}", ok=False)


def open_folder(path):
    p = (path or "").strip()
    if not p:
        return _reply("Please specify a folder to open.", ok=False)

    resolved = _resolve_path(p, path_type="folder", allow_fuzzy=False)
    if not resolved:
        suggestions = _search_related_paths(p, path_type="folder", limit=5)
        if suggestions:
            items = "\n".join(f"- {os.path.basename(item[2])}" for item in suggestions)
            return _reply(
                f"I found these related folders:\n{items}",
                action="search_results",
                ok=False,
                suggestions=_format_suggestions(suggestions),
            )
        return _reply(f"Could not find folder: {p}", ok=False)

    try:
        subprocess.Popen(["open", resolved])
        return _reply(f"Opening folder {resolved}.", action="open_folder")
    except Exception as e:
        return _reply(f"Failed to open folder: {e}", ok=False)


def reveal_in_finder(path):
    p = (path or "").strip()
    if not p:
        return _reply("Please specify a file or folder to reveal.", ok=False)

    resolved = _resolve_path(p, path_type="any", allow_fuzzy=False)
    if not resolved:
        suggestions = _search_related_paths(p, path_type="any", limit=5)
        if suggestions:
            items = "\n".join(f"- {os.path.basename(item[2])}" for item in suggestions)
            return _reply(
                f"I found these related items:\n{items}",
                action="search_results",
                ok=False,
                suggestions=_format_suggestions(suggestions),
            )
        return _reply(f"Could not find item to reveal: {p}", ok=False)

    try:
        subprocess.Popen(["open", "-R", resolved])
        return _reply(f"Revealing {resolved} in Finder.", action="reveal_in_finder")
    except Exception as e:
        return _reply(f"Failed to reveal item: {e}", ok=False)
