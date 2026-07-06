import datetime as dt
import platform
import re
import subprocess
from pathlib import Path

from .app_discovery import find_app, search_apps
from ..config.settings import MAC_APPS, SETTINGS_PANES

# Reliable, permission-free screen lock on macOS (no Accessibility access needed,
# unlike simulating a keystroke). Widely used/documented system binary.
_CG_SESSION = "/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession"


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _require_macos(action_name):
    if platform.system() != "Darwin":
        return _reply(f"{action_name} is currently supported on macOS only.", ok=False)
    return None


def _run(cmd, timeout=10):
    subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)


def _get_current_volume():
    result = subprocess.run(
        ["osascript", "-e", "output volume of (get volume settings)"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    return int(result.stdout.strip())


def set_volume(level):
    unsupported = _require_macos("Volume control")
    if unsupported:
        return unsupported

    level = max(0, min(100, int(level)))
    try:
        _run(["osascript", "-e", f"set volume output volume {level}"])
    except Exception as error:
        return _reply(f"Could not change the volume: {error}", ok=False)
    return _reply(f"Volume set to {level} percent.", action="volume")


def adjust_volume(delta):
    try:
        current = _get_current_volume()
    except Exception:
        current = 50
    return set_volume(current + delta)


def mute():
    unsupported = _require_macos("Volume control")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", "set volume output muted true"])
    except Exception as error:
        return _reply(f"Could not mute: {error}", ok=False)
    return _reply("Muted.", action="volume")


def unmute():
    unsupported = _require_macos("Volume control")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", "set volume output muted false"])
    except Exception as error:
        return _reply(f"Could not unmute: {error}", ok=False)
    return _reply("Unmuted.", action="volume")


def handle_volume(raw_target):
    text = (raw_target or "").strip().lower()
    if not text:
        return _reply("Tell me a volume level, or say mute, unmute, up, or down.", ok=False)

    if "unmute" in text:
        return unmute()
    if "mute" in text:
        return mute()

    digits = re.search(r"(\d{1,3})", text)
    if digits:
        return set_volume(int(digits.group(1)))

    if any(word in text for word in ("up", "increase", "raise", "louder")):
        return adjust_volume(10)
    if any(word in text for word in ("down", "decrease", "lower", "quieter")):
        return adjust_volume(-10)

    return _reply(f"I did not understand the volume request: {raw_target}", ok=False)


def take_screenshot():
    unsupported = _require_macos("Screenshots")
    if unsupported:
        return unsupported

    filename = f"astra_screenshot_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    path = str(Path.home() / "Desktop" / filename)

    try:
        _run(["screencapture", "-x", path], timeout=15)
    except Exception as error:
        return _reply(f"Could not take a screenshot: {error}", ok=False)

    if not Path(path).exists():
        return _reply(
            "Screenshot command ran, but no file was created. "
            "Check that this app has Screen Recording permission in System Settings.",
            ok=False,
        )

    try:
        subprocess.Popen(["open", "-R", path])
    except Exception:
        pass

    return _reply(f"Saved a screenshot to {path}.", action="screenshot", path=path)


def lock_screen():
    unsupported = _require_macos("Locking the screen")
    if unsupported:
        return unsupported
    try:
        _run([_CG_SESSION, "-suspend"])
    except Exception as error:
        return _reply(f"Could not lock the screen: {error}", ok=False)
    return _reply("Locking your screen.", action="lock_screen")


def sleep_display():
    unsupported = _require_macos("Sleeping the display")
    if unsupported:
        return unsupported
    try:
        _run(["pmset", "displaysleepnow"])
    except Exception as error:
        return _reply(f"Could not sleep the display: {error}", ok=False)
    return _reply("Turning off the display.", action="sleep_display")


_POWER_SCRIPTS = {
    "restart": 'tell application "System Events" to restart',
    "shut down": 'tell application "System Events" to shut down',
    "log out": 'tell application "System Events" to log out',
}


def power_action(action):
    unsupported = _require_macos("Power actions")
    if unsupported:
        return unsupported

    script = _POWER_SCRIPTS.get(action)
    if not script:
        return _reply(f"I do not know how to {action}.", ok=False)

    try:
        _run(["osascript", "-e", script])
    except Exception as error:
        return _reply(f"Could not {action}: {error}", ok=False)
    return _reply(f"Okay, I'm going to {action} now.", action="power_action")


def empty_trash():
    unsupported = _require_macos("Emptying the Trash")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "Finder" to empty trash'], timeout=20)
    except Exception as error:
        return _reply(f"Could not empty the Trash: {error}", ok=False)
    return _reply("Trash emptied.", action="empty_trash")


def quit_app(app_key):
    unsupported = _require_macos("Quitting apps")
    if unsupported:
        return unsupported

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
        _run(["osascript", "-e", f'tell application "{app_name}" to quit'])
    except Exception as error:
        return _reply(f"Could not quit {app_name}: {error}", ok=False)
    return _reply(f"Quit {app_name}.", action="quit_app")


def open_settings_pane(pane_key):
    unsupported = _require_macos("Opening System Settings panes")
    if unsupported:
        return unsupported

    key = (pane_key or "general").strip().lower()
    bundle = SETTINGS_PANES.get(key, SETTINGS_PANES["general"])
    try:
        subprocess.Popen(["open", f"x-apple.systempreferences:{bundle}"])
    except Exception as error:
        return _reply(f"Could not open settings: {error}", ok=False)
    return _reply(f"Opening {key} settings.", action="open_settings_pane")


def copy_to_clipboard(text):
    if not (text or "").strip():
        return _reply("There is nothing to copy yet.", ok=False)

    unsupported = _require_macos("Clipboard access")
    if unsupported:
        return unsupported

    try:
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, timeout=5)
    except Exception as error:
        return _reply(f"Could not copy to clipboard: {error}", ok=False)
    return _reply("Copied to your clipboard.", action="copy_last_reply")
