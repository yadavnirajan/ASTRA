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


def _is_app_active(app_name):
    """Being "running" alone isn't enough - Music.app in particular is often just
    sitting open in the background with nothing loaded (confirmed live: `is running`
    was true with no track ever played, which silently swallowed pause/play commands
    actually meant for a YouTube tab). player state is Music/Spotify's own AppleScript
    verb for playing/paused/stopped - "stopped" means nothing is loaded, so it
    shouldn't be preferred over an actual browser tab."""
    if not _is_app_running(app_name):
        return False
    return _run_osascript(f'tell application "{app_name}" to player state') != "stopped"


def _resolve_browser_app_name():
    return _app_name_for_bundle_id(_default_browser_bundle_id())


_MEDIA_APP_COMMANDS = {
    "playpause": "playpause", "play": "play", "pause": "pause",
    "next": "next track", "previous": "previous track",
}
_MEDIA_VERBS = {
    "playpause": "Toggled playback",
    "play": "Resumed playback",
    "pause": "Paused playback",
    "next": "Skipped to the next track",
    "previous": "Went back to the previous track",
}

# Explicit play/pause (as opposed to a blind spacebar toggle) via a directly injected
# JS call on the page's <video> element - reliable regardless of whether it was already
# playing or paused, unlike a toggle keystroke which can move it the wrong way.
_BROWSER_VIDEO_JS = {
    "play": "(function(){var v=document.querySelector('video');if(!v){return 'no-video';}"
            "v.play().catch(function(){});return v.paused?'paused':'playing';})()",
    "pause": "(function(){var v=document.querySelector('video');if(!v){return 'no-video';}"
             "v.pause();return 'paused';})()",
}

# Two tiers: known specific class names first (fast path), then a scoped scan of the
# player itself for any button whose visible text or aria-label starts with "skip" -
# YouTube has renamed/restructured this button's classes multiple times over the
# years, so relying on class names alone is fragile; scanning by label (but scoped to
# the player element, not the whole page) is far more resilient without risking a
# false-positive click on an unrelated "skip" control elsewhere on the page.
#
# Confirmed live that skipping the visibility check is a real bug, not a theoretical
# one: YouTube keeps a `.ytp-ad-skip-button-slot` element in the DOM at all times, just
# hidden via CSS when no ad is showing - document.querySelector() matches it
# regardless of visibility, so an unguarded click() fired on a normal (ad-free) video
# and falsely reported "skipped". Every candidate must pass a real visibility check
# (non-zero rendered size, not display:none/visibility:hidden) before being clicked.
#
# Does NOT call el.click() itself - confirmed live that a JS-synthesized click reports
# success (returns without error) but doesn't actually skip the ad. Google's ad tech
# treats synthetic (non-isTrusted) clicks as a no-op on this button specifically (the
# same anti-bot defense that stops any script from auto-skipping paid ad impressions).
# Instead this locates the button and returns its real on-screen position (as a page-
# relative rect - see _resolve_screen_point for why not window.screenX/outerWidth),
# which skip_ad() then clicks with a genuine OS-level mouse event via Quartz - the same
# "programmatic state change vs. real input event" fix already applied to fullscreen
# (keystroke) and volume (media-key event) in this codebase.
#
# Also confirmed live: YouTube's player controls (including this button) only render
# at their real size while genuinely hovered - an unhovered check reports a zero-size
# element even when an ad with a skip button is actually showing. skip_ad() sends a
# real mouse-move over the player first for exactly this reason.
_SKIP_AD_JS = (
    "(function(){"
    "function vis(el){if(!el)return false;var r=el.getBoundingClientRect();"
    "if(!(r.width>0&&r.height>0))return false;var cs=window.getComputedStyle(el);"
    "return cs.visibility!=='hidden'&&cs.display!=='none';}"
    "function pt(el){var r=el.getBoundingClientRect();"
    "var cw=document.documentElement.clientWidth,ch=document.documentElement.clientHeight;"
    "return 'rect:'+r.left+','+r.top+','+r.width+','+r.height+','+cw+','+ch;}"
    "var sel=['.ytp-ad-skip-button','.ytp-skip-ad-button','.ytp-ad-skip-button-modern',"
    "'.ytp-ad-skip-button-slot button'];"
    "for (var i=0;i<sel.length;i++){var el=document.querySelector(sel[i]);"
    "if(el&&vis(el)){return pt(el);}}"
    "var player=document.querySelector('.html5-video-player')||document;"
    "var candidates=player.querySelectorAll('button, [role=button]');"
    "for (var j=0;j<candidates.length;j++){var c=candidates[j];"
    "if(!vis(c))continue;"
    "var label=((c.getAttribute('aria-label')||'')+' '+(c.innerText||c.textContent||'')).trim().toLowerCase();"
    "if(label.indexOf('skip')===0||label.indexOf('skip ad')!==-1){return pt(c);}}"
    "var labels=[];for (var k=0;k<candidates.length&&labels.length<15;k++){"
    "if(!vis(candidates[k]))continue;"
    "var lbl=((candidates[k].getAttribute('aria-label')||'')+' '+(candidates[k].innerText||candidates[k].textContent||'')).trim();"
    "if(lbl){labels.push(lbl);}}"
    "return 'no-ad:'+labels.join('|');})()"
)

# Measures the player container itself (not a control that auto-hides) so skip_ad()
# has somewhere real to point a hover event before the skip button becomes measurable.
_PLAYER_RECT_JS = (
    "(function(){var p=document.querySelector('.html5-video-player');if(!p){return 'missing';}"
    "var r=p.getBoundingClientRect();"
    "var cw=document.documentElement.clientWidth,ch=document.documentElement.clientHeight;"
    "return 'rect:'+r.left+','+r.top+','+r.width+','+r.height+','+cw+','+ch;})()"
)


def _move_mouse_to(x, y):
    import Quartz

    move = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (x, y), Quartz.kCGMouseButtonLeft)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)


def _click_at_screen_point(x, y):
    """Posts a genuine OS-level mouse click (not a JS-synthesized one) at absolute
    screen coordinates via Quartz, the same real-input-event technique already used
    for volume's media keys - required because skip_ad's target specifically ignores
    non-trusted clicks. Silently does nothing if the calling process lacks macOS
    Accessibility permission - callers must verify the real-world effect themselves
    rather than trust this returning without an exception."""
    import Quartz

    _move_mouse_to(x, y)
    time.sleep(0.05)
    down = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, (x, y), Quartz.kCGMouseButtonLeft)
    up = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, (x, y), Quartz.kCGMouseButtonLeft)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
    time.sleep(0.05)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)


def _resolve_screen_point(app_name, rect_result):
    """Combines a page-relative element rect (from injected JS) with the browser
    window's real screen bounds (from AppleScript) to compute an element's true
    absolute on-screen center point. Deliberately does NOT use window.screenX/
    window.outerWidth from JS - confirmed live those return values that place a known
    element nowhere near its real position in this AppleScript-injected-JS context
    (window.screenX read back as correct, but outerWidth/outerHeight's chrome-size
    inference was off enough to make every computed point wrong); AppleScript's own
    "bounds of front window" is a native, reliable source for the same information."""
    try:
        left, top, width, height, client_w, client_h = (
            float(p) for p in rect_result[len("rect:"):].split(",")
        )
    except (ValueError, AttributeError):
        return None
    bounds = _run_osascript(f'tell application "{app_name}" to get bounds of front window')
    if not bounds:
        return None
    try:
        x1, y1, x2, y2 = (float(p.strip()) for p in bounds.split(","))
    except ValueError:
        return None
    chrome_w = (x2 - x1) - client_w
    chrome_h = (y2 - y1) - client_h
    return x1 + chrome_w + left + width / 2, y1 + chrome_h + top + height / 2


# Confirmed live that Shift+N (YouTube's own documented "next video" shortcut) does
# NOT reliably go to the video actually shown in the sidebar "up next" position -
# outside of an explicit playlist, YouTube's own autoplay logic can pick a different,
# unrelated video instead, which is exactly the "plays something random" bug reported.
# ytd-watch-next-secondary-results-renderer is YouTube's stable container for that
# sidebar (excludes unrelated carousels/attribute shelves elsewhere on the page,
# confirmed live those appear first in a plain document-wide link search and are NOT
# what's visually the first suggested video) - navigating straight to its first
# video's real href is deterministic and matches exactly what's shown on screen.
# Plain URL navigation (not a click) sidesteps the "trusted click" issue seen with
# skip_ad entirely, since page navigation isn't gated by user-gesture requirements.
_NEXT_VIDEO_JS = (
    "(function(){"
    "var el=document.querySelector('ytd-watch-next-secondary-results-renderer');"
    "if(!el){return 'missing';}"
    "var link=el.querySelector('a[href*=watch]');"
    "if(!link||!link.href){return 'missing';}"
    "window.location.href=link.href;"
    "return 'ok';})()"
)
# There is no reliable "previous video" concept outside an explicit playlist queue -
# browser history back is the closest real equivalent to "the video I was just on",
# and works for playlist navigation too since each song change is a real URL
# navigation that lands in browser history.
_PREVIOUS_VIDEO_JS = "(function(){window.history.back();return 'ok';})()"
_BROWSER_TRACK_JS = {"next": _NEXT_VIDEO_JS, "previous": _PREVIOUS_VIDEO_JS}


def _control_media(action):
    """Controls whatever's currently playing - tries native media apps first (Music,
    then Spotify), falling back to a browser tab (e.g. YouTube) otherwise. play/pause
    set an explicit state via injected JS on the <video> element when possible; when
    JS injection is unavailable, falls back to the spacebar shortcut (a toggle, not an
    explicit state, but better than doing nothing). next/previous have no browser
    fallback - no reliable universal shortcut for those."""
    if platform.system() != "Darwin":
        return _reply("Media controls are currently supported on macOS only.", ok=False)

    command = _MEDIA_APP_COMMANDS[action]
    for app_name in ("Music", "Spotify"):
        if _is_app_active(app_name):
            result = _run_osascript(f'tell application "{app_name}" to {command}')
            if result is not None:
                return _reply(f"{_MEDIA_VERBS[action]} in {app_name}.", action="media_control")

    if action in _BROWSER_VIDEO_JS:
        app_name = _resolve_browser_app_name()
        if app_name:
            _run_osascript(f'tell application "{app_name}" to activate')
            js_result = _run_js_in_browser(app_name, _BROWSER_VIDEO_JS[action])
            if js_result in ("playing", "paused"):
                return _reply(f"{_MEDIA_VERBS[action]}.", action="media_control")
            if _run_osascript('tell application "System Events" to keystroke " "') is not None:
                return _reply(f"{_MEDIA_VERBS[action]}.", action="media_control")
        return _reply("Nothing seems to be playing right now.", ok=False)

    if action == "playpause":
        app_name = _resolve_browser_app_name()
        if app_name:
            _run_osascript(f'tell application "{app_name}" to activate')
            if _run_osascript('tell application "System Events" to keystroke " "') is not None:
                return _reply("Toggled playback.", action="media_control")
        return _reply("Nothing seems to be playing right now.", ok=False)

    if action in _BROWSER_TRACK_JS:
        app_name = _resolve_browser_app_name()
        if app_name:
            _run_osascript(f'tell application "{app_name}" to activate')
            if _run_js_in_browser(app_name, _BROWSER_TRACK_JS[action]) == "ok":
                return _reply(f"{_MEDIA_VERBS[action]}.", action="media_control")
        return _reply("No music app is running to skip a track.", ok=False)

    return _reply("No music app is running to skip a track.", ok=False)


def play_pause():
    return _control_media("playpause")


def pause_media():
    return _control_media("pause")


def resume_media():
    return _control_media("play")


def next_track():
    return _control_media("next")


def previous_track():
    return _control_media("previous")


_ACCESSIBILITY_HINT = (
    "This usually means Astra needs Accessibility permission to click things on your "
    "screen: open System Settings > Privacy & Security > Accessibility, enable the "
    "app you use to run Astra (e.g. Terminal or iTerm), then restart Astra."
)


def skip_ad():
    """Skips a YouTube-style video ad in the active browser tab. Three real-input
    steps, in order, each confirmed live to be necessary (not a theoretical nicety):
    1. A genuine mouse move over the player first - YouTube's controls (including the
       skip button) only render at their real size while genuinely hovered; measuring
       before hovering finds a zero-size, unclickable element even when an ad with a
       skip button is actually showing.
    2. A genuine OS-level click via Quartz at the button's real screen position (not
       page-relative coordinates naively combined with window.screenX/outerWidth,
       which were confirmed live to be unreliable here) - AppleScript/System Events
       has no concept of "the ad" to target directly, and a JS-synthesized click()
       was confirmed live to report success without actually skipping anything (the
       same "fake success" failure class as the AXFullScreen and volume-key-code
       bugs elsewhere in this codebase).
    3. A re-check that the button is actually gone before claiming success - a real
       click can also silently do nothing if the process running Astra lacks macOS
       Accessibility permission, so "no exception was raised" is not proof it worked.
    """
    if platform.system() != "Darwin":
        return _reply("Skipping ads is currently supported on macOS only.", ok=False)

    app_name = _resolve_browser_app_name()
    if not app_name:
        return _reply("I could not find a browser window to skip the ad in.", ok=False)

    _run_osascript(f'tell application "{app_name}" to activate')

    player_rect = _run_js_in_browser(app_name, _PLAYER_RECT_JS)
    player_point = _resolve_screen_point(app_name, player_rect) if player_rect and player_rect.startswith("rect:") else None
    if player_point:
        _move_mouse_to(*player_point)
        time.sleep(0.4)

    result = _run_js_in_browser(app_name, _SKIP_AD_JS)
    _log(f"skip_ad locate result={result!r}")

    if result is not None and result.startswith("no-ad"):
        return _reply("There is no skippable ad right now.", action="skip_ad", ok=False)

    if not (result and result.startswith("rect:")):
        return _reply(
            'I could not skip the ad - make sure "Allow JavaScript from Apple Events" is '
            "enabled in the browser's Develop menu.",
            ok=False,
        )

    click_point = _resolve_screen_point(app_name, result)
    if not click_point:
        return _reply("I found the skip button but could not click it.", ok=False)

    _click_at_screen_point(*click_point)
    time.sleep(0.4)

    verify = _run_js_in_browser(app_name, _SKIP_AD_JS)
    _log(f"skip_ad verify result={verify!r}")
    if verify is not None and verify.startswith("no-ad"):
        return _reply("Skipped the ad.", action="skip_ad")

    return _reply(f"I found the skip button but the click did not register. {_ACCESSIBILITY_HINT}", ok=False)
