import eel

from ..commands.handlers import CommandHandler

handler = CommandHandler()


@eel.expose
def playAssistantSound():
    from ..services.sound_service import playAssistantSound as play_sound

    return play_sound()


@eel.expose
def processCommand(command):
    return handler.process_command(command)


@eel.expose
def clearConversation():
    return handler.clear_conversation()


@eel.expose
def getAssistantStatus():
    return handler.get_status()


@eel.expose
def setAiProvider(provider):
    return handler.ai_service.set_provider(provider)


@eel.expose
def setAiModel(model_name):
    return handler.ai_service.set_model(model_name)


@eel.expose
def getAvailableOllamaModels():
    return handler.ai_service.get_available_models()


@eel.expose
def getCurrentAiModel():
    return handler.ai_service.get_model()


@eel.expose
def processCommandStream(command):
    handler.process_command_stream(command)


@eel.expose
def stopGeneration():
    return handler.stop_generation()


@eel.expose
def notifyWakeWord(message):
    from ..services.system_control import notify, show_wake_overlay

    notify(message or "Listening...", title="Astra")
    show_wake_overlay()


@eel.expose
def bringAstraToFront():
    from ..services.system_control import bring_astra_to_front

    bring_astra_to_front(delay=0)


@eel.expose
def getStartupSoundEnabled():
    from ..services.preferences_service import get_startup_sound_enabled

    return get_startup_sound_enabled()


@eel.expose
def setStartupSoundEnabled(enabled):
    from ..services.preferences_service import set_startup_sound_enabled

    return set_startup_sound_enabled(enabled)


def _on_headphones_connected(device_name):
    response = handler.trigger_headphones_prompt(device_name)
    eel.onProactiveAnnouncement(response["message"])


def start_headphones_monitor():
    from ..services.audio_route_service import start_scheduler

    return start_scheduler(_on_headphones_connected)


def _on_battery_low(percent):
    response = handler.trigger_battery_nudge(percent)
    eel.onProactiveAnnouncement(response["message"])


def start_battery_monitor():
    from ..services.battery_monitor_service import start_scheduler

    return start_scheduler(_on_battery_low)


def _on_gesture(gesture_name):
    from ..services.gesture_service import GESTURE_ACTIONS

    action = GESTURE_ACTIONS.get(gesture_name)
    if not action:
        return
    function, message = action
    function()
    # Deliberately not spoken (unlike onProactiveAnnouncement) - gestures are meant
    # for quick, repeated physical control, and the actions themselves already have
    # their own native feedback (volume/brightness OSD, screenshot flash, windows
    # visibly hiding). Speaking a confirmation on every single gesture would be far
    # noisier than a keyboard shortcut is. A visible chat log entry stays transparent
    # without being disruptive.
    eel.onGestureAction(message)


def _on_focus_change(state):
    from ..services.app_focus_service import DND_OFF_SHORTCUT, DND_ON_SHORTCUT
    from ..services.system_control import run_shortcut

    shortcut_name = DND_ON_SHORTCUT if state == "on" else DND_OFF_SHORTCUT
    response = run_shortcut(shortcut_name)
    # Silent (onGestureAction), not spoken (onProactiveAnnouncement) - toggling DND on
    # every VS Code focus/unfocus would be far noisier spoken aloud than a gesture
    # confirmation already is, but should still stay visible in chat for transparency.
    eel.onGestureAction(response["message"])


def start_app_focus_monitor():
    from ..services.app_focus_service import start_scheduler

    return start_scheduler(_on_focus_change)


_stop_gesture_monitor = None


def start_gesture_monitor():
    global _stop_gesture_monitor
    from ..services.gesture_service import start_scheduler

    _stop_gesture_monitor = start_scheduler(_on_gesture)
    return _stop_gesture_monitor


def stop_gesture_monitor(*_args):
    # Accepts/ignores args so it can be passed directly as eel.start()'s
    # close_callback(page, sockets) - see main.py for why this must be called from
    # there, not left to Python's atexit machinery.
    if _stop_gesture_monitor:
        _stop_gesture_monitor()
