import platform
import plistlib
import shutil
import subprocess
import webbrowser
import os
import re
import tempfile
from difflib import SequenceMatcher
from urllib.parse import quote_plus, urlparse

from .app_discovery import APP_DIRECTORIES, find_app, search_apps
from ..config.settings import MAC_APPS, SEARCH_ENGINES, SITES, BASE_DIR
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

    normalized_key = (app_key or "").strip().lower()
    app_name = MAC_APPS.get(normalized_key) or find_app(normalized_key)

    if not app_name:
        suggestions = search_apps(normalized_key)
        if suggestions:
            return _reply(
                f"I could not find an app called '{app_key}'. Did you mean: {', '.join(suggestions)}?",
                ok=False,
            )
        return _reply(f"I could not find an app called '{app_key}' installed on this Mac.", ok=False)

    try:
        result = subprocess.run(
            ["open", "-a", app_name], capture_output=True, text=True, timeout=10
        )
    except Exception as error:
        return _reply(f"Could not open {app_name}: {error}", ok=False)

    if result.returncode != 0:
        # `open` hands the launch request off to launchd and reports failures (app not
        # found, damaged bundle, etc.) via a non-zero exit code and stderr - Popen alone
        # never surfaced this, so a broken launch was silently reported as a success.
        detail = (result.stderr or "").strip() or "unknown error"
        return _reply(f"Could not open {app_name}: {detail}", ok=False)

    return _reply(f"Opening {app_name}.", action="open_app")


def _default_browser_bundle_id():
    plist_path = Path.home() / "Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist"
    try:
        with open(plist_path, "rb") as handle:
            data = plistlib.load(handle)
    except Exception:
        return None
    for handler in data.get("LSHandlers", []):
        if handler.get("LSHandlerURLScheme") == "http":
            return handler.get("LSHandlerRoleAll")
    return None


def _app_name_for_bundle_id(bundle_id):
    if not bundle_id:
        return None
    target = bundle_id.lower()
    for directory in APP_DIRECTORIES:
        try:
            entries = os.listdir(directory)
        except OSError:
            continue
        for entry in entries:
            if not entry.endswith(".app"):
                continue
            try:
                with open(os.path.join(directory, entry, "Contents", "Info.plist"), "rb") as handle:
                    info = plistlib.load(handle)
            except Exception:
                continue
            if (info.get("CFBundleIdentifier") or "").lower() == target:
                return entry[: -len(".app")]
    return None


def open_browser():
    if platform.system() != "Darwin":
        return _reply("Opening the browser is currently configured for macOS only.", ok=False)

    app_name = _app_name_for_bundle_id(_default_browser_bundle_id())
    if app_name:
        # Delegates to open_app(), which already handles the "already running - bring
        # to front" vs. "opening fresh" distinction the same way for any named app.
        return open_app(app_name)

    # Could not resolve which app is the default browser (unusual, but don't just fail -
    # "open" with a URL always launches/activates the real default browser regardless of
    # its name, we just lose the nicer "X is already open" phrasing in this fallback).
    try:
        result = subprocess.run(
            ["open", "http://"], capture_output=True, text=True, timeout=10
        )
    except Exception as error:
        return _reply(f"Could not open your default browser: {error}", ok=False)
    if result.returncode != 0:
        detail = (result.stderr or "").strip() or "unknown error"
        return _reply(f"Could not open your default browser: {detail}", ok=False)
    return _reply("Opening your default browser.", action="open_app")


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


def _battery_status():
    if platform.system() != "Darwin":
        return None
    try:
        output = subprocess.run(
            ["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
    except Exception:
        return None

    match = re.search(r"(\d{1,3})%", output)
    if not match:
        return None
    charging = "charging" in output and "discharging" not in output
    return f"{match.group(1)}% battery{' (charging)' if charging else ''}"


def get_battery_status():
    battery = _battery_status()
    if not battery:
        if platform.system() != "Darwin":
            return _reply("Battery info is only available on macOS.", ok=False)
        return _reply("I could not find a battery on this Mac (likely a desktop).", ok=False)
    return _reply(battery.capitalize() + ".")


def _disk_free_space():
    try:
        usage = shutil.disk_usage(str(Path.home()))
    except OSError:
        return None
    free_gb = usage.free / (1024 ** 3)
    return f"{free_gb:.1f} GB free"


def _uptime():
    try:
        output = subprocess.run(
            ["uptime"], capture_output=True, text=True, timeout=5, check=True
        ).stdout.strip()
    except Exception:
        return None
    match = re.search(r"up\s+(.*?),\s*\d+\s*users?", output)
    if not match:
        return None
    duration = re.sub(r"\s+", " ", match.group(1)).strip()
    return f"up {duration}"


def get_system_info():
    parts = [f"You are running {platform.system()} {platform.release()}."]

    battery = _battery_status()
    if battery:
        parts.append(battery.capitalize() + ".")

    disk = _disk_free_space()
    if disk:
        parts.append(f"{disk} on your home volume.")

    uptime = _uptime()
    if uptime:
        parts.append(f"System has been {uptime}.")

    return _reply(" ".join(parts))


def web_search(query, engine=None):
    q = (query or "").strip()
    if not q:
        return _reply("Tell me what you would like me to search for.", ok=False)

    engine_key = (engine or "google").strip().lower()
    template = SEARCH_ENGINES.get(engine_key, SEARCH_ENGINES["google"])
    url = template.format(query=quote_plus(q))
    webbrowser.open(url)
    return _reply(f'Searching {engine_key.title()} for "{q}".', action="web_search")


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
