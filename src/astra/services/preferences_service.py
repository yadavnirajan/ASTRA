import json

from ..config.settings import PREFERENCES_FILE

_DEFAULTS = {"startup_sound_enabled": True}


def _load():
    if not PREFERENCES_FILE.exists():
        return dict(_DEFAULTS)
    try:
        data = json.loads(PREFERENCES_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return dict(_DEFAULTS)
    if not isinstance(data, dict):
        return dict(_DEFAULTS)
    merged = dict(_DEFAULTS)
    merged.update(data)
    return merged


def _save(data):
    PREFERENCES_FILE.parent.mkdir(parents=True, exist_ok=True)
    PREFERENCES_FILE.write_text(json.dumps(data), encoding="utf-8")


def get_startup_sound_enabled():
    return bool(_load()["startup_sound_enabled"])


def set_startup_sound_enabled(enabled):
    data = _load()
    data["startup_sound_enabled"] = bool(enabled)
    _save(data)
    return data["startup_sound_enabled"]
