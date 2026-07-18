import os

import eel

from .bridge import eel_bridge
from .config.settings import BASE_DIR
from .services.preferences_service import get_startup_sound_enabled
from .services.reminder_service import start_scheduler
from .services.sound_service import playAssistantSound


def _on_window_closed(page, sockets):
    # close_callback stops gesture tracking when the window closes, during normal
    # operation - confirmed live this must happen here, not via Python's atexit
    # module: atexit handlers run LIFO, and mediapipe registers its own internal
    # cleanup lazily (on first use), so it can end up running before a handler
    # registered earlier regardless of stop-signal timing, causing "RuntimeError:
    # cannot schedule new futures after interpreter shutdown" every time Astra quit.
    eel_bridge.stop_gesture_monitor()
    # eel's local web server doesn't shut itself down just because the one browser
    # window/websocket disconnected - without this, the process (and whatever
    # terminal launched it) hangs until manually interrupted (confirmed live).
    # Gesture tracking is already stopped above, so it's safe to terminate
    # immediately - os._exit() skips the normal atexit/interpreter-teardown
    # sequence entirely, avoiding any risk of re-triggering the same class of
    # shutdown-ordering issue the gesture cleanup above was built to avoid.
    os._exit(0)


def start():
    eel.init(str(BASE_DIR / "frontend"))
    if get_startup_sound_enabled():
        playAssistantSound()
    start_scheduler()
    eel_bridge.start_headphones_monitor()
    eel_bridge.start_battery_monitor()
    eel_bridge.start_gesture_monitor()
    eel_bridge.start_app_focus_monitor()
    # Focus is brought to front from the frontend (main.js calls eel.bringAstraToFront()
    # as soon as the page loads) rather than here on a blind delay - a fixed Python-side
    # timer isn't correlated with how long Chrome actually takes to launch, and firing
    # it too late made the window pop to front audibly after the intro had already
    # started speaking instead of before.
    eel.start(
        "index.html", mode="chrome", host="localhost", block=True,
        close_callback=_on_window_closed,
    )


if __name__ == "__main__":
    start()
