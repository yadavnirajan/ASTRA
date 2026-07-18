import datetime as dt
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .app_discovery import find_app, search_apps
from ..config.settings import MAC_APPS, SETTINGS_PANES, SITES, resolve_alias

_WAKE_OVERLAY_SCRIPT = Path(__file__).resolve().parent.parent / "wake_overlay.py"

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


def notify(message, title="Astra"):
    """Fire a native macOS notification banner. Best-effort - failures are swallowed
    since a missing notification should never block the caller's actual work."""
    if platform.system() != "Darwin":
        return
    safe_message = (message or "").replace('"', "'").replace("\\", "")
    safe_title = (title or "Astra").replace('"', "'").replace("\\", "")
    script = f'display notification "{safe_message}" with title "{safe_title}" sound name "Glass"'
    try:
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True, timeout=10)
    except Exception as error:
        _log(f"notify: failed to show notification: {error!r}")


def bring_astra_to_front(delay=0):
    """Eel launches its app-mode Chrome window via a plain subprocess call, which on
    macOS does not automatically steal focus from whatever launched it (a terminal or
    IDE) - the app can start up sitting silently behind that window instead of in
    front. Called from the frontend (eel.bringAstraToFront()) as soon as the page
    loads, rather than on a blind delay from the Python side - that's the actual
    signal that the window exists and is ready to be activated, no guessing needed."""
    if platform.system() != "Darwin":
        return
    time.sleep(delay)
    try:
        subprocess.run(
            ["osascript", "-e", 'tell application "Google Chrome" to activate'],
            capture_output=True, timeout=5,
        )
    except Exception:
        pass


def show_wake_overlay():
    """Briefly float Astra's orb over whatever else is on screen. Spawned as its own
    short-lived process (not a thread) since its tkinter mainloop and Eel's gevent
    event loop both want the OS main thread - best-effort, failures are swallowed."""
    if platform.system() != "Darwin":
        return
    try:
        proc = subprocess.Popen([sys.executable, str(_WAKE_OVERLAY_SCRIPT)])
        _log(f"show_wake_overlay: spawned pid={proc.pid}")
    except Exception as error:
        _log(f"show_wake_overlay: failed to spawn: {error!r}")


_NX_KEYTYPE_SOUND_UP = 0
_NX_KEYTYPE_SOUND_DOWN = 1


def _post_media_key(key_code):
    """Post a genuine macOS system-defined media-key event (NX_KEYTYPE_*) via Quartz -
    the same event type the physical volume/brightness keys send. Confirmed live that
    AppleScript's `key code`/`set volume` only ever change state directly without
    producing this real hardware-key event, which is specifically what triggers the
    native on-screen volume HUD (System Events' `key code` command posts standard HID
    keycodes, not NX_KEYTYPE consumer keys - the two are different event families)."""
    import AppKit
    import Quartz

    def _send(key_down):
        event = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            AppKit.NSEventTypeSystemDefined,
            (0, 0),
            0xA00 if key_down else 0xB00,
            0,
            0,
            0,
            8,
            (key_code << 16) | ((0xA if key_down else 0xB) << 8),
            -1,
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event.CGEvent())

    _send(True)
    _send(False)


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


def adjust_volume(direction):
    unsupported = _require_macos("Volume control")
    if unsupported:
        return unsupported

    key_code = _NX_KEYTYPE_SOUND_UP if direction == "up" else _NX_KEYTYPE_SOUND_DOWN
    try:
        _post_media_key(key_code)
    except Exception as error:
        return _reply(f"Could not change the volume: {error}", ok=False)
    return _reply(f"Volume turned {direction}.", action="volume")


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


def get_volume_status():
    unsupported = _require_macos("Volume control")
    if unsupported:
        return unsupported
    try:
        result = subprocess.run(
            ["osascript", "-e", "get volume settings"],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except Exception as error:
        return _reply(f"Could not check the volume: {error}", ok=False)

    settings = result.stdout.strip()
    level_match = re.search(r"output volume:(\d+)", settings)
    muted = "output muted:true" in settings
    if not level_match:
        return _reply(f"Could not check the volume: unexpected output {settings!r}", ok=False)

    level = level_match.group(1)
    if muted:
        return _reply(f"Volume is muted (was at {level} percent).", action="volume")
    return _reply(f"Volume is at {level} percent.", action="volume")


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
        return adjust_volume("up")
    if any(word in text for word in ("down", "decrease", "lower", "quieter")):
        return adjust_volume("down")

    return _reply(f"I did not understand the volume request: {raw_target}", ok=False)


def adjust_brightness(direction):
    unsupported = _require_macos("Brightness control")
    if unsupported:
        return unsupported

    key_code = "144" if direction == "up" else "145"
    try:
        _run(["osascript", "-e", f'tell application "System Events" to key code {key_code}'])
    except Exception as error:
        return _reply(f"Could not change brightness: {error}", ok=False)
    return _reply(f"Brightness turned {direction}.", action="brightness")


def _capture_screen(path):
    """Runs the actual screencapture command to the given path. Returns an error
    reply, or None on success."""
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
    return None


def capture_screen_to_temp():
    """Captures the screen to a temp file for programmatic use (e.g. AI vision
    analysis) - unlike take_screenshot(), no Desktop clutter and no Finder reveal,
    since the caller doesn't want a kept file, just a look at what's on screen right
    now. Returns (path, None) on success or (None, error_reply) on failure - the
    caller owns deleting the file when done."""
    unsupported = _require_macos("Screenshots")
    if unsupported:
        return None, unsupported

    fd, path = tempfile.mkstemp(suffix=".png", prefix="astra_screen_")
    os.close(fd)

    error = _capture_screen(path)
    if error:
        Path(path).unlink(missing_ok=True)
        return None, error
    return path, None


def take_screenshot():
    unsupported = _require_macos("Screenshots")
    if unsupported:
        return unsupported

    filename = f"astra_screenshot_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    path = str(Path.home() / "Desktop" / filename)

    error = _capture_screen(path)
    if error:
        return error

    try:
        subprocess.Popen(["open", "-R", path])
    except Exception:
        pass

    return _reply(
        f"Saved a screenshot to {path}.",
        action="screenshot",
        path=path,
        speech="Saved a screenshot to your Desktop.",
    )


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
        # A common false alarm: the user opened this as a website (no matching native
        # app), not an installed app, so "quit" doesn't apply - fuzzy-matching against
        # installed apps here would just produce unrelated noise (e.g. suggesting
        # Keynote for "youtube"). Say so plainly instead of guessing.
        if resolve_alias(normalized_key) in SITES:
            return _reply(
                f"'{app_key}' opened as a website, not an app, so there is nothing to quit. "
                "Close the browser tab to dismiss it.",
                ok=False,
            )
        suggestions = search_apps(normalized_key)
        if suggestions:
            return _reply(
                f"I could not find an app called '{app_key}'. Did you mean: {', '.join(suggestions)}?",
                ok=False,
            )
        return _reply(f"I could not find an app called '{app_key}' installed on this Mac.", ok=False)

    try:
        _run(["osascript", "-e", f'tell application "{app_name}" to quit'])
    except Exception:
        # osascript can report a non-zero exit even when the app DID quit
        # successfully - the Apple Event connection can drop mid-acknowledgment if
        # the app (especially a fast-exiting Electron app like Viber, confirmed live)
        # has already torn itself down by the time osascript expects a reply.
        # Verify the real state instead of trusting the reported failure - but a
        # single immediate check isn't enough either (confirmed live: Viber was
        # still mid-teardown right after the failed call and briefly still showed
        # up as running), so poll a few times over up to ~1.5s before giving up.
        for _ in range(3):
            if app_name not in _running_process_names():
                return _reply(f"Quit {app_name}.", action="quit_app")
            time.sleep(0.5)
        return _reply(f"Could not quit {app_name}.", ok=False)
    return _reply(f"Quit {app_name}.", action="quit_app")


def _running_process_names():
    try:
        result = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of every process'],
            capture_output=True, text=True, timeout=10,
        )
    except Exception:
        return []
    if result.returncode != 0:
        return []
    return [name.strip() for name in result.stdout.split(", ") if name.strip()]


def _match_running_process(app_name):
    """Some apps (notably Electron-based ones like VS Code) run under a process name
    that differs from their .app display name (e.g. "Visual Studio Code" shows up in
    System Events as just "Code") - targeting the display name with "tell process"
    fails with a confusing, unrelated-looking AppleScript error instead of a clean
    "not found". Falls back to the display name itself if no better match exists."""
    running = _running_process_names()
    if not running or app_name in running:
        return app_name
    lowered = app_name.lower()
    exact_ci = next((p for p in running if p.lower() == lowered), None)
    if exact_ci:
        return exact_ci
    substring_match = next((p for p in running if p.lower() in lowered or lowered in p.lower()), None)
    return substring_match or app_name


def _log(message):
    print(f"[Astra Window] {message}", flush=True)


def _is_astra_frontmost():
    """True if Astra's own window currently has focus. Astra runs inside a browser in
    app mode (eel.start(..., mode="chrome")), which shares its process name (e.g.
    "Google Chrome") with the user's regular browser windows - "frontmost" would
    otherwise silently resolve to Astra itself (very likely right after the user just
    spoke/typed a command to it) rather than whatever app they actually mean, instead
    of a clean error.

    Checking the window TITLE ("Astra") is not reliable enough on its own - it collides
    with any unrelated window that happens to share that title too (e.g. a VS Code or
    Terminal window with this project folder open is also titled "Astra", confirmed
    live). The active tab's URL - Eel's own local address - is a far more specific,
    collision-free signal.
    """
    script = (
        'tell application "System Events" to set frontName to name of '
        '(first process whose frontmost is true)\n'
        'if frontName is not "Google Chrome" then return "NOT_CHROME:" & frontName\n'
        'tell application "Google Chrome" to return URL of active tab of front window'
    )
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
    except Exception as error:
        _log(f"_is_astra_frontmost: osascript raised {error!r}")
        return False
    if result.returncode != 0:
        _log(f"_is_astra_frontmost: osascript exited {result.returncode}, stderr={result.stderr.strip()!r}")
        return False
    url = result.stdout.strip()
    is_astra = url.startswith("http://localhost:") and "index.html" in url
    _log(f"_is_astra_frontmost: raw result={url!r} -> {is_astra}")
    return is_astra


def _resolve_window_process(app_name):
    """Returns (applescript_clause, display_name) for targeting a window via System
    Events, or (None, None) if app_name was given but not found on this Mac. A bare
    (no app_name) call targets whatever's currently frontmost."""
    if not app_name:
        return "(first process whose frontmost is true)", None
    resolved = MAC_APPS.get(app_name.strip().lower()) or find_app(app_name)
    if not resolved:
        return None, None
    process_name = _match_running_process(resolved)
    safe_name = process_name.replace('"', "'").replace("\\", "")
    return f'process "{safe_name}"', resolved


def _find_fullscreen_processes():
    """Every currently-running app whose window 1 is in full screen right now - lets a
    bare "exit full screen" resolve unambiguously without the app being named, since
    there's rarely more than one fullscreen window at a time."""
    script = (
        'tell application "System Events"\n'
        "set fsProcs to {}\n"
        "repeat with p in (every process whose visible is true)\n"
        "  try\n"
        '    if value of attribute "AXFullScreen" of window 1 of p is true then\n'
        "      set end of fsProcs to name of p\n"
        "    end if\n"
        "  end try\n"
        "end repeat\n"
        "return fsProcs\n"
        "end tell"
    )
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    except Exception as error:
        _log(f"_find_fullscreen_processes: osascript raised {error!r}")
        return []
    if result.returncode != 0:
        _log(f"_find_fullscreen_processes: osascript exited {result.returncode}, stderr={result.stderr.strip()!r}")
        return []
    raw = result.stdout.strip()
    procs = [name.strip() for name in raw.split(", ") if name.strip()] if raw else []
    _log(f"_find_fullscreen_processes: {procs!r}")
    return procs


def _resolve_target_process(app_name, verb, allow_fullscreen_fallback=False):
    """Resolves app_name (or the ambiguous bare/"frontmost" case) into an AppleScript
    process clause + display name for window actions. Returns (clause, display_name,
    error_reply) - error_reply is None on success."""
    _log(f"_resolve_target_process: app_name={app_name!r} allow_fullscreen_fallback={allow_fullscreen_fallback}")
    if not app_name and _is_astra_frontmost():
        if allow_fullscreen_fallback:
            fullscreen_procs = _find_fullscreen_processes()
            if len(fullscreen_procs) == 1:
                app_name = fullscreen_procs[0]
        if not app_name:
            return None, None, _reply(
                f"Please say which app to {verb} - I cannot tell which window you mean "
                "while Astra itself is the active window.",
                ok=False,
            )

    clause, display_name = _resolve_window_process(app_name)
    if clause is None:
        return None, None, _reply(f"I could not find an app called '{app_name}' installed on this Mac.", ok=False)
    _log(f"_resolve_target_process: resolved clause={clause!r} display_name={display_name!r}")
    return clause, display_name, None


def _get_window_attribute(clause, attribute):
    script = f'tell application "System Events" to tell {clause} to get value of attribute "{attribute}" of window 1'
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    except Exception:
        _log(f"_get_window_attribute({clause!r}, {attribute!r}): osascript raised")
        return None
    value = result.stdout.strip() if result.returncode == 0 else None
    _log(f"_get_window_attribute({clause!r}, {attribute!r}) -> {value!r} (stderr={result.stderr.strip()!r})")
    return value


def _set_window_attribute(clause, display_name, attribute, value, verb):
    """Sets an Accessibility attribute (AXMinimized/AXFullScreen) on window 1 of an
    already-resolved target process clause. Returns an error reply, or None on success."""
    script = (
        f'tell application "System Events" to tell {clause} '
        f'to set value of attribute "{attribute}" of window 1 to {value}'
    )
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    _log(f"_set_window_attribute({clause!r}, {attribute!r}, {value!r}) -> returncode={result.returncode} stderr={result.stderr.strip()!r}")
    if result.returncode != 0:
        who = display_name or "That"
        if "Invalid index" in (result.stderr or ""):
            return _reply(f"{who} does not have an open window to {verb}.", ok=False)
        return _reply(f"Could not {verb} {who}: {(result.stderr or '').strip() or 'unknown error'}", ok=False)
    return None


def _toggle_fullscreen_via_keystroke(display_name):
    """Toggle full screen with the real macOS shortcut (Control+Command+F) instead of
    writing the AXFullScreen attribute directly. Confirmed live: a direct attribute
    write reports success (returncode 0, no stderr) without actually triggering the
    real fullscreen transition - the same class of issue as the YouTube autoplay bug,
    where only a genuine input event (not a programmatic state change) reliably works.
    Returns an error reply, or None on success."""
    if display_name:
        safe_name = display_name.replace('"', "'").replace("\\", "")
        activate = subprocess.run(
            ["osascript", "-e", f'tell application "{safe_name}" to activate'],
            capture_output=True, text=True, timeout=10,
        )
        _log(f"_toggle_fullscreen_via_keystroke: activate {safe_name!r} -> returncode={activate.returncode}")
        time.sleep(0.3)

    script = 'tell application "System Events" to keystroke "f" using {control down, command down}'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    _log(f"_toggle_fullscreen_via_keystroke: keystroke -> returncode={result.returncode} stderr={result.stderr.strip()!r}")
    if result.returncode != 0:
        return _reply(f"Could not toggle full screen: {(result.stderr or '').strip() or 'unknown error'}", ok=False)
    return None


def minimize_window(app_name=None):
    unsupported = _require_macos("Minimizing windows")
    if unsupported:
        return unsupported

    clause, display_name, error = _resolve_target_process(app_name, "minimize")
    if error:
        return error
    who = display_name or "the window"

    # A window in native full screen (its own Space) has no minimize control at all -
    # macOS simply won't minimize it in that state. Exit full screen first so a single
    # "minimize X" works even while X is currently full screen, instead of silently
    # doing nothing.
    exited_fullscreen = False
    if _get_window_attribute(clause, "AXFullScreen") == "true":
        error = _toggle_fullscreen_via_keystroke(display_name)
        if error:
            return error
        time.sleep(0.6)
        exited_fullscreen = True

    error = _set_window_attribute(clause, display_name, "AXMinimized", "true", "minimize")
    if error:
        return error
    if exited_fullscreen:
        return _reply(f"Exited full screen and minimized {who}.", action="minimize_window")
    return _reply(f"Minimized {who}.", action="minimize_window")


def set_fullscreen(app_name=None, enabled=True):
    unsupported = _require_macos("Full screen control")
    if unsupported:
        return unsupported

    verb = "full-screen" if enabled else "exit full screen for"
    clause, display_name, error = _resolve_target_process(app_name, verb, allow_fullscreen_fallback=not enabled)
    if error:
        return error
    who = display_name or "the window"

    desired = "true" if enabled else "false"
    current = _get_window_attribute(clause, "AXFullScreen")
    if current == desired:
        if enabled:
            return _reply(f"{who} is already full screen.", action="maximize_window")
        return _reply(f"{who} is not full screen.", action="exit_fullscreen")

    error = _toggle_fullscreen_via_keystroke(display_name)
    if error:
        return error
    time.sleep(0.5)

    if enabled:
        return _reply(f"{who} is now full screen.", action="maximize_window")
    return _reply(f"Exited full screen for {who}.", action="exit_fullscreen")


def close_window():
    unsupported = _require_macos("Closing windows")
    if unsupported:
        return unsupported
    if _is_astra_frontmost():
        # Cmd+W here would close Astra's own window/tab, not whatever app the user
        # means - "close this window" only makes sense once Astra isn't in the way.
        return _reply(
            "I cannot close this window while Astra itself is the active window - "
            "switch to the app first, then say it again.",
            ok=False,
        )
    try:
        _run(["osascript", "-e", 'tell application "System Events" to keystroke "w" using {command down}'])
    except Exception as error:
        return _reply(f"Could not close the window: {error}", ok=False)
    return _reply("Closed the window.", action="close_window")


def switch_to_next_app():
    unsupported = _require_macos("Switching apps")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 48 using {command down}'])
    except Exception as error:
        return _reply(f"Could not switch apps: {error}", ok=False)
    return _reply("Switched to the next app.", action="switch_app")


def show_desktop():
    unsupported = _require_macos("Showing the desktop")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 103'])
    except Exception as error:
        return _reply(f"Could not show the desktop: {error}", ok=False)
    return _reply("Showing the desktop.", action="show_desktop")


def open_spotlight():
    unsupported = _require_macos("Opening Spotlight")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 49 using {command down}'])
    except Exception as error:
        return _reply(f"Could not open Spotlight: {error}", ok=False)
    return _reply("Opening Spotlight.", action="open_spotlight")


def mission_control():
    unsupported = _require_macos("Opening Mission Control")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 126 using {control down}'])
    except Exception as error:
        return _reply(f"Could not open Mission Control: {error}", ok=False)
    return _reply("Opening Mission Control.", action="mission_control")


def open_launchpad():
    unsupported = _require_macos("Opening Launchpad")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 131'])
    except Exception as error:
        return _reply(f"Could not open Launchpad: {error}", ok=False)
    return _reply("Opening Launchpad.", action="open_launchpad")


def _dismiss_overlay(friendly_label, action_name):
    """Spotlight/Mission Control/Launchpad are toggle overlays, not apps - there is
    nothing for quit_app() to find, which is exactly what made "close launchpad"
    fall through to app-name fuzzy matching and fail (confirmed live). Escape is
    the universal dismiss key for all three."""
    unsupported = _require_macos(f"Closing {friendly_label}")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", f'tell application "System Events" to key code {_KEY_CODES["escape"]}'])
    except Exception as error:
        return _reply(f"Could not close {friendly_label}: {error}", ok=False)
    return _reply(f"Closed {friendly_label}.", action=action_name)


def close_launchpad():
    return _dismiss_overlay("Launchpad", "close_launchpad")


def close_spotlight():
    return _dismiss_overlay("Spotlight", "close_spotlight")


def close_mission_control():
    return _dismiss_overlay("Mission Control", "close_mission_control")


def hide_app():
    unsupported = _require_macos("Hiding apps")
    if unsupported:
        return unsupported
    if _is_astra_frontmost():
        # Cmd+H here would hide Astra's own window, not whatever app the user means -
        # same reasoning as close_window()'s frontmost guard.
        return _reply(
            "I cannot hide this app while Astra itself is the active window - "
            "switch to the app first, then say it again.",
            ok=False,
        )
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 4 using {command down}'])
    except Exception as error:
        return _reply(f"Could not hide the app: {error}", ok=False)
    return _reply("Hid the current app.", action="hide_app")


def hide_others():
    unsupported = _require_macos("Hiding other apps")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "System Events" to key code 4 using {command down, option down}'])
    except Exception as error:
        return _reply(f"Could not hide other apps: {error}", ok=False)
    return _reply("Hid other apps.", action="hide_others")


def switch_space(direction):
    unsupported = _require_macos("Switching desktops")
    if unsupported:
        return unsupported
    key_code = "124" if direction == "next" else "123"
    try:
        _run(["osascript", "-e", f'tell application "System Events" to key code {key_code} using {{control down}}'])
    except Exception as error:
        return _reply(f"Could not switch desktops: {error}", ok=False)
    return _reply(f"Switched to the {direction} desktop.", action="switch_space")


def new_finder_window():
    unsupported = _require_macos("Opening Finder windows")
    if unsupported:
        return unsupported
    try:
        _run(["osascript", "-e", 'tell application "Finder" to make new Finder window'])
        _run(["osascript", "-e", 'tell application "Finder" to activate'])
    except Exception as error:
        return _reply(f"Could not open a new Finder window: {error}", ok=False)
    return _reply("Opened a new Finder window.", action="new_finder_window")


def force_quit(app_key):
    unsupported = _require_macos("Force quitting apps")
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

    process_name = _match_running_process(app_name)
    try:
        _run(["killall", "-9", process_name])
    except Exception as error:
        return _reply(f"Could not force quit {app_name}: {error}", ok=False)
    return _reply(f"Force quit {app_name}.", action="force_quit")


def run_shortcut(name):
    """Runs a pre-existing Shortcuts.app automation by name via the `shortcuts` CLI
    (standard since macOS Monterey). There is no public API to author a shortcut's
    contents from code - only to invoke one that already exists - which is why
    Focus/Do Not Disturb toggling (unlike everything else in this file) requires the
    user to have created the named shortcut themselves beforehand."""
    unsupported = _require_macos("Running shortcuts")
    if unsupported:
        return unsupported
    try:
        _run(["shortcuts", "run", name])
    except Exception as error:
        _log(f"run_shortcut: failed to run {name!r}: {error!r}")
        return _reply(f"Could not run the '{name}' shortcut: {error}", ok=False)
    return _reply(f"Ran the '{name}' shortcut.", action="run_shortcut")


def type_text(text):
    query = (text or "").strip()
    if not query:
        return _reply("Tell me what to type.", ok=False)

    unsupported = _require_macos("Typing text")
    if unsupported:
        return unsupported

    # Real escaping (not the lossy quote-to-apostrophe substitution notify() uses) -
    # dictated content should come through exactly as spoken, including any quotes.
    safe_text = query.replace("\\", "\\\\").replace('"', '\\"')
    try:
        _run(["osascript", "-e", f'tell application "System Events" to keystroke "{safe_text}"'])
    except Exception as error:
        return _reply(f"Could not type that: {error}", ok=False)
    return _reply(f'Typed "{query}".', action="type_text")


_KEY_CODES = {"enter": "36", "escape": "53", "page_up": "116", "page_down": "121"}
_KEY_LABELS = {
    "enter": "Pressed enter.",
    "escape": "Pressed escape.",
    "tab": "Pressed tab.",
    "shift_tab": "Pressed shift tab.",
    "page_up": "Scrolled up.",
    "page_down": "Scrolled down.",
}


def press_key(key_name):
    unsupported = _require_macos("Sending keyboard shortcuts")
    if unsupported:
        return unsupported

    key = (key_name or "").strip().lower()
    if key == "tab":
        script = 'tell application "System Events" to key code 48'
    elif key == "shift_tab":
        script = 'tell application "System Events" to key code 48 using {shift down}'
    elif key in _KEY_CODES:
        script = f'tell application "System Events" to key code {_KEY_CODES[key]}'
    else:
        return _reply(f"I do not know how to press '{key_name}'.", ok=False)

    try:
        _run(["osascript", "-e", script])
    except Exception as error:
        return _reply(f"Could not press {key}: {error}", ok=False)
    return _reply(_KEY_LABELS.get(key, f"Pressed {key}."), action="keyboard_action")


def _finder_window_names():
    try:
        result = subprocess.run(
            ["osascript", "-e", 'tell application "Finder" to get name of every window'],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except Exception:
        return []
    raw = result.stdout.strip()
    if not raw:
        return []
    return [name.strip() for name in raw.split(", ") if name.strip()]


def close_folder(target):
    unsupported = _require_macos("Closing folder windows")
    if unsupported:
        return unsupported

    query = re.sub(r"\s+folder$", "", (target or "").strip().lower()).strip()

    names = _finder_window_names()
    if not names:
        return _reply("There are no folder windows open.", ok=False)

    if not query:
        try:
            _run(["osascript", "-e", 'tell application "Finder" to close window 1'])
        except Exception as error:
            return _reply(f"Could not close the folder window: {error}", ok=False)
        return _reply(f"Closed the {names[0]} folder window.", action="close_folder")

    match = next((name for name in names if name.lower() == query), None)
    if not match:
        match = next((name for name in names if query in name.lower()), None)
    if not match:
        open_list = ", ".join(names)
        return _reply(
            f"I could not find an open folder window called '{target}'. "
            f"Open folder windows: {open_list}.",
            ok=False,
        )

    safe_name = match.replace('"', "'").replace("\\", "")
    try:
        _run(["osascript", "-e", f'tell application "Finder" to close window "{safe_name}"'])
    except Exception as error:
        return _reply(f"Could not close the {match} folder window: {error}", ok=False)
    return _reply(f"Closed the {match} folder window.", action="close_folder")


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
