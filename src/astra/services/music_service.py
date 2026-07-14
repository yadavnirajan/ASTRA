import platform
import re
import subprocess
import time
import webbrowser
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from .system_service import _app_name_for_bundle_id, _default_browser_bundle_id

_VIDEO_ID_PATTERN = re.compile(r'"videoId":"([a-zA-Z0-9_-]{11})"')
# How long to wait for the video page to load before nudging playback. A fixed delay
# is a heuristic, not a real "page loaded" signal - long enough for a typical load,
# short enough not to feel sluggish.
_PLAYBACK_NUDGE_DELAY_SECONDS = 2.5


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _find_first_video_id(query):
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    # YouTube's search results page embeds each result's data as inline JSON: the first
    # "videoId" occurrence in that markup is reliably the top search result. This isn't
    # an official API - it's reading the same HTML a browser would - so it can silently
    # break if YouTube changes their page structure; a plain search-results fallback
    # covers that case.
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(request, timeout=10) as response:
            html = response.read().decode("utf-8", errors="ignore")
    except Exception:
        return None
    match = _VIDEO_ID_PATTERN.search(html)
    return match.group(1) if match else None


def _log(message):
    print(f"[Astra Music] {message}", flush=True)


def _run_osascript(script, timeout=5):
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except Exception as error:
        _log(f"osascript raised {error!r} for script: {script}")
        return None
    if result.returncode != 0:
        _log(f"osascript exited {result.returncode}, stderr={result.stderr.strip()!r} for script: {script}")
        return None
    return result.stdout.strip()


def _run_js_in_browser(app_name, js_code):
    """Execute JS in the browser's active tab via AppleScript. Requires "Allow
    JavaScript from Apple Events" enabled in that browser's Develop menu - returns
    None (rather than raising) if that's off or anything else fails, so callers can
    fall back to a plain keystroke instead."""
    if app_name == "Safari":
        script = f'tell application "Safari" to do JavaScript "{js_code}" in document 1'
    elif app_name == "Google Chrome":
        script = f"tell application \"Google Chrome\" to execute front window's active tab javascript \"{js_code}\""
    else:
        _log(f"no JS dialect known for app_name={app_name!r}")
        return None
    result = _run_osascript(script)
    _log(f"_run_js_in_browser({app_name!r}) -> {result!r}")
    return result


def _nudge_playback(app_name):
    """Get the just-opened video actually playing without a manual click.

    Browsers block *programmatic* autoplay (a page calling .play() with no user
    interaction), which is why the autoplay=1 URL param alone isn't reliable. Two
    layered attempts, both best-effort:
    1. Call .play() directly via injected JS and focus the <video> element - some
       browsers trust AppleEvent-injected JS enough to bypass the autoplay gate, and
       focusing it (regardless of whether play() itself worked) ensures the keystroke
       below reaches the player, not the sidebar or other browser chrome.
    2. If it's still paused after that, send a real space-bar keystroke (YouTube's own
       play/pause shortcut) - a genuine synthesized keystroke satisfies the "user
       activation" requirement browsers check for, unlike a page's own .play() call.
    Silently no-ops on any failure (missing permissions/settings, no video element,
    etc.) - the video page is still open either way, just needing one manual click.
    """
    js = (
        "(function(){var v=document.querySelector('video');"
        "if(!v){return 'no-video';}"
        "v.focus();v.play().catch(function(){});"
        "return v.paused ? 'paused' : 'playing';})()"
    )
    result = _run_js_in_browser(app_name, js)
    if result == "playing":
        _log("JS play() succeeded, skipping keystroke fallback")
        return
    _log("JS play() did not confirm playing, sending keystroke fallback")
    keystroke_result = _run_osascript('tell application "System Events" to keystroke " "')
    _log(f"keystroke result: {keystroke_result!r}")


def _play_video(video_id):
    webbrowser.open(f"https://www.youtube.com/watch?v={video_id}&autoplay=1")

    if platform.system() != "Darwin":
        _log("not macOS, skipping playback nudge")
        return
    app_name = _app_name_for_bundle_id(_default_browser_bundle_id())
    _log(f"resolved default browser app_name={app_name!r}")
    if app_name:
        activate_result = _run_osascript(f'tell application "{app_name}" to activate')
        _log(f"activate result: {activate_result!r}")
    else:
        _log("could not resolve a browser app_name, skipping activate")
    time.sleep(_PLAYBACK_NUDGE_DELAY_SECONDS)
    _nudge_playback(app_name)


def play_song(song_name):
    query = (song_name or "").strip()
    if not query:
        return _reply("I did not catch a song name. What would you like me to play?", ok=False)

    video_id = _find_first_video_id(query)
    if not video_id:
        webbrowser.open(f"https://www.youtube.com/results?search_query={quote_plus(query)}")
        return _reply(
            f'I could not find a specific video for "{query}", but here are the YouTube search results.',
            action="play_song",
        )

    _play_video(video_id)
    return _reply(f'Playing "{query}" on YouTube.', action="play_song")


def _is_app_running(app_name):
    return _run_osascript(f'application "{app_name}" is running') == "true"


_MEDIA_APP_COMMANDS = {"playpause": "playpause", "next": "next track", "previous": "previous track"}
_MEDIA_VERBS = {
    "playpause": "Toggled playback",
    "next": "Skipped to the next track",
    "previous": "Went back to the previous track",
}


def _control_media(action):
    """Controls whatever's currently playing - tries native media apps first (Music,
    then Spotify), falling back to nudging a browser tab (e.g. YouTube) for play/pause
    only, since there's no reliable universal browser shortcut for next/previous."""
    if platform.system() != "Darwin":
        return _reply("Media controls are currently supported on macOS only.", ok=False)

    command = _MEDIA_APP_COMMANDS[action]
    for app_name in ("Music", "Spotify"):
        if _is_app_running(app_name):
            result = _run_osascript(f'tell application "{app_name}" to {command}')
            if result is not None:
                return _reply(f"{_MEDIA_VERBS[action]} in {app_name}.", action="media_control")

    if action == "playpause":
        app_name = _app_name_for_bundle_id(_default_browser_bundle_id())
        if app_name:
            _run_osascript(f'tell application "{app_name}" to activate')
            if _run_osascript('tell application "System Events" to keystroke " "') is not None:
                return _reply("Toggled playback.", action="media_control")
        return _reply("Nothing seems to be playing right now.", ok=False)

    return _reply("No music app is running to skip a track.", ok=False)


def play_pause():
    return _control_media("playpause")


def next_track():
    return _control_media("next")


def previous_track():
    return _control_media("previous")
