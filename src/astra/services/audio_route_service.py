import json
import subprocess
import threading
import time as time_module

_lock = threading.Lock()
_state = {"name": None, "transport": None, "initialized": False}


def _get_default_output_device():
    try:
        result = subprocess.run(
            ["system_profiler", "SPAudioDataType", "-json"],
            capture_output=True, text=True, timeout=10,
        )
    except Exception:
        return None
    try:
        data = json.loads(result.stdout)
    except (ValueError, TypeError):
        return None

    items = (data.get("SPAudioDataType") or [{}])[0].get("_items") or []
    for item in items:
        if item.get("coreaudio_default_audio_output_device") == "spaudio_yes":
            return {"name": item.get("_name"), "transport": item.get("coreaudio_device_transport")}
    return None


def check_headphones_connected():
    """Returns the device name if the default audio output just switched to a
    non-builtin device (e.g. Bluetooth headphones) since the last check, else None.
    The very first call after startup only establishes the baseline and never fires -
    otherwise headphones already connected before Astra launched would be wrongly
    announced as a fresh connection."""
    current = _get_default_output_device()
    if not current:
        return None

    with _lock:
        previous = dict(_state)
        _state["name"] = current.get("name")
        _state["transport"] = current.get("transport")
        was_initialized = _state["initialized"]
        _state["initialized"] = True

    if not was_initialized:
        return None

    is_new_external = (
        current.get("transport") != "coreaudio_device_type_builtin"
        and current.get("name") != previous.get("name")
    )
    return current.get("name") if is_new_external else None


def start_scheduler(on_connected, interval_seconds=5):
    def loop():
        while True:
            try:
                device_name = check_headphones_connected()
                if device_name:
                    on_connected(device_name)
            except Exception:
                pass
            time_module.sleep(interval_seconds)

    thread = threading.Thread(target=loop, daemon=True, name="astra-audio-route-scheduler")
    thread.start()
    return thread
