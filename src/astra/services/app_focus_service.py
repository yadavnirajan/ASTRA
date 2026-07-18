import subprocess
import threading
import time as time_module

_lock = threading.Lock()
_state = {"is_on_trigger_app": None}  # None until the first successful poll

TRIGGER_APP_PROCESS_NAME = "Code"  # VS Code's real System Events process name
DND_ON_SHORTCUT = "Astra DND On"
DND_OFF_SHORTCUT = "Astra DND Off"


def _get_frontmost_process_name():
    try:
        result = subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to get name of (first process whose frontmost is true)'],
            capture_output=True, text=True, timeout=5,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None
    name = result.stdout.strip()
    return name or None


def check_focus_change():
    """Returns "on" when the frontmost process transitions to VS Code, "off" when it
    transitions away from VS Code, or None in the steady state. Unlike
    audio_route_service's headphones check, this DOES fire on the very first poll if
    VS Code is already frontmost - "VS Code is focused right now" is a real, current
    condition worth acting on immediately, the same reasoning already used for the
    battery poller."""
    name = _get_frontmost_process_name()
    if name is None:
        return None

    is_on_trigger_app = name == TRIGGER_APP_PROCESS_NAME

    with _lock:
        previous = _state["is_on_trigger_app"]
        _state["is_on_trigger_app"] = is_on_trigger_app

    if previous is None:
        # First poll: only a real event if VS Code is already frontmost. Landing on
        # some other app first isn't a "transition away" from anything - there's
        # nothing to turn off yet.
        return "on" if is_on_trigger_app else None

    if is_on_trigger_app == previous:
        return None
    return "on" if is_on_trigger_app else "off"


def start_scheduler(on_change, interval_seconds=3):
    def loop():
        while True:
            try:
                state = check_focus_change()
                if state:
                    on_change(state)
            except Exception:
                pass
            time_module.sleep(interval_seconds)

    thread = threading.Thread(target=loop, daemon=True, name="astra-app-focus-scheduler")
    thread.start()
    return thread
