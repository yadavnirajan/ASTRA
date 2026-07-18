import platform
import re
import subprocess
import threading
import time as time_module

_lock = threading.Lock()
_state = {"notified": False}

LOW_BATTERY_THRESHOLD = 15  # percent


def _get_battery_state():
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
    return {"percent": int(match.group(1)), "charging": charging}


def check_battery_low():
    """Returns the current battery percent if it's at or below
    LOW_BATTERY_THRESHOLD while unplugged and this episode hasn't already been
    notified about, else None. Fires once per "episode" - the notified flag resets
    as soon as the battery goes back above the threshold or starts charging, so a
    later drop below the threshold fires again. Unlike audio_route_service's
    headphones check, this DOES fire on the very first poll if already low - a low
    battery is still worth surfacing whenever discovered, unlike "headphones were
    already connected" which isn't a new event worth announcing retroactively."""
    state = _get_battery_state()
    if not state:
        return None

    if state["charging"] or state["percent"] > LOW_BATTERY_THRESHOLD:
        with _lock:
            _state["notified"] = False
        return None

    with _lock:
        if _state["notified"]:
            return None
        _state["notified"] = True
    return state["percent"]


def start_scheduler(on_low, interval_seconds=60):
    def loop():
        while True:
            try:
                percent = check_battery_low()
                if percent is not None:
                    on_low(percent)
            except Exception:
                pass
            time_module.sleep(interval_seconds)

    thread = threading.Thread(target=loop, daemon=True, name="astra-battery-monitor-scheduler")
    thread.start()
    return thread
