import queue
import time as time_module
import urllib.request
from pathlib import Path

import gevent
from gevent.threadpool import ThreadPool

from .music_service import next_track, pause_media, resume_media
from .system_control import adjust_volume, show_desktop, switch_to_next_app, take_screenshot

_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
    "gesture_recognizer/float16/1/gesture_recognizer.task"
)
_MODEL_PATH = Path.home() / ".astra" / "models" / "gesture_recognizer.task"

# How many of the last WINDOW_SIZE frames must classify as the same gesture before
# it fires. Confirmed via real diagnostic logging (not a guess) that a single
# successful detection IS fast (~0.2s from first frame to fire) - the actual "slow"
# complaint was most attempts never registering at all: real held-gesture confidence
# ranged 0.50-0.85 across a single attempt, frequently dipping below the old 0.6
# floor, and MediaPipe's classifier sometimes flipped its TOP category to an
# explicit "None" entirely for a frame or two mid-gesture (its own confidence
# 0.5-0.7 for that "None" call) even while the hand stayed in roughly the same
# pose. The previous 3-of-4-frames (75%) window couldn't absorb that much noise, so
# most real attempts died before reaching enough hits, forcing repeated re-tries -
# which is what actually felt slow, not per-detection latency. Loosened to 3-of-6
# (50%) and dropped the confidence floor to 0.5 (still above the observed idle-noise
# floor of 0.0 in the same log - no evidence of false-positive Open_Palm blips while
# not gesturing, at any confidence level).
WINDOW_SIZE = 6
REQUIRED_HITS = 3
MIN_CONFIDENCE = 0.5

# Frame rate cap for the camera-read loop - kept modest (not maxed out) to limit
# CPU/battery cost and to give gevent's cooperative scheduler (this whole app runs
# under gevent.monkey.patch_all()) regular chances to yield to the rest of Astra
# between frames - safe to push faster now that the loop runs on a genuine OS thread
# via gevent.threadpool.ThreadPool (see start_scheduler), not a greenlet-based
# thread that would block the app while catching up, and now that live benchmarking
# confirmed inference itself only takes 22-50ms, leaving headroom for a tighter loop.
FRAME_INTERVAL_SECONDS = 0.05

# Swipe is a MOTION gesture (hand moving across frame), not a static pose - unlike
# the 7 gestures above, it isn't one of GestureRecognizer's pre-trained categories,
# so it's detected separately from the raw wrist landmark position the same result
# already includes (confirmed live: GestureRecognizerResult.hand_landmarks is
# populated alongside .gestures from the same single inference call - no second
# model/extra inference needed). Coordinates are normalized 0-1 relative to frame size.
SWIPE_HISTORY_SECONDS = 0.6   # how far back to look for a swipe
SWIPE_MIN_DISPLACEMENT = 0.28  # horizontal movement required, as a fraction of frame width
SWIPE_MAX_VERTICAL_DRIFT = 0.15  # keeps a swipe mostly horizontal, not just any large movement
SWIPE_REFRACTORY_SECONDS = 1.0  # avoid re-firing repeatedly from one continuous motion

# Every entry reuses a function that already exists elsewhere in this codebase - this
# feature adds no new action logic, only the camera/gesture detection pipeline that
# feeds into it. (function, spoken/logged message).
# Open_Palm/Closed_Fist as pause/play (not mute) - a more intuitive complementary
# pair, per explicit user feedback after live-testing the first version.
GESTURE_ACTIONS = {
    "Open_Palm": (pause_media, "Paused playback."),
    "Closed_Fist": (resume_media, "Resumed playback."),
    "Thumb_Up": (lambda: adjust_volume("up"), "Volume turned up."),
    "Thumb_Down": (lambda: adjust_volume("down"), "Volume turned down."),
    "Victory": (next_track, "Skipped to the next track."),
    "Pointing_Up": (take_screenshot, "Took a screenshot."),
    "ILoveYou": (show_desktop, "Showing the desktop."),
    "Swipe": (switch_to_next_app, "Switched to the next app."),
}


def _log(message):
    print(f"[Astra Gesture] {message}", flush=True)


def _ensure_model_downloaded():
    """The Gesture Recognizer .task model (~8MB) isn't bundled with the mediapipe
    pip package - downloads it once to ~/.astra/models/ (same convention as
    notes.txt/preferences.json) if not already present. Returns the local path, or
    None on failure."""
    if _MODEL_PATH.exists():
        return _MODEL_PATH
    try:
        _MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(_MODEL_URL, str(_MODEL_PATH))
    except Exception as error:
        _log(f"failed to download gesture model: {error!r}")
        return None
    return _MODEL_PATH


class _GestureDebouncer:
    """Fires once a gesture appears in at least REQUIRED_HITS of the last WINDOW_SIZE
    frames - tolerant of an occasional missed/low-confidence frame (real gestures'
    confidence hovers close to MIN_CONFIDENCE, so a single dip shouldn't cost the
    whole streak), while still requiring a real, sustained gesture. Requires seeing a
    window with no majority gesture before the SAME gesture can fire again - holding
    a gesture steady fires its action once, not on every frame while held."""

    def __init__(self):
        self._recent = []
        self._last_fired = None

    def feed(self, gesture_name, confidence):
        name = gesture_name if (gesture_name and gesture_name != "None" and confidence >= MIN_CONFIDENCE) else None
        self._recent.append(name)
        if len(self._recent) > WINDOW_SIZE:
            self._recent.pop(0)

        if name is None:
            return None

        if self._recent.count(name) >= REQUIRED_HITS:
            if self._last_fired == name:
                return None
            self._last_fired = name
            return name

        # A window with no gesture reaching REQUIRED_HITS - if the last-fired gesture
        # isn't even the majority anymore, allow it to fire again next time it is.
        if self._recent.count(self._last_fired) < REQUIRED_HITS:
            self._last_fired = None
        return None


class _SwipeDetector:
    """Tracks the wrist landmark's x position over a short rolling time window and
    fires when it moves far enough, fast enough, and mostly horizontally to look
    like a deliberate swipe rather than incidental hand movement."""

    def __init__(self):
        self._history = []  # list of (timestamp, x, y)
        self._last_fired_at = 0.0

    def feed(self, x, y, now):
        if x is None:
            self._history = []
            return None

        self._history.append((now, x, y))
        cutoff = now - SWIPE_HISTORY_SECONDS
        self._history = [sample for sample in self._history if sample[0] >= cutoff]

        if now - self._last_fired_at < SWIPE_REFRACTORY_SECONDS:
            return None
        if len(self._history) < 2:
            return None

        oldest_t, oldest_x, oldest_y = self._history[0]
        dx = x - oldest_x
        dy = abs(y - oldest_y)
        if abs(dx) >= SWIPE_MIN_DISPLACEMENT and dy <= SWIPE_MAX_VERTICAL_DRIFT:
            self._last_fired_at = now
            self._history = []
            return "Swipe"
        return None


def start_scheduler(on_gesture):
    # Confirmed live: cv2.VideoCapture.read() and MediaPipe's inference call are
    # native, blocking calls that gevent's monkey-patched (greenlet-based)
    # threading.Thread cannot preempt around - running the camera loop that way
    # stalled the ENTIRE app (voice commands, UI) for up to 2 full seconds at a time
    # in a live responsiveness test. gevent's ThreadPool runs this on a genuine OS
    # thread instead, which real OS-level preemption keeps from blocking the rest of
    # Astra. Results cross back into the gevent-managed world via a thread-safe
    # queue.Queue, drained by a normal gevent-cooperative greenlet - on_gesture (which
    # calls into eel) must run in that context, not directly from the raw worker
    # thread, since eel's internals aren't guaranteed thread-safe against being
    # invoked from outside the gevent hub.
    result_queue = queue.Queue()
    # Plain mutable flag, not a lock/Event - a single boolean read/write like this is
    # safe across the real OS thread (ThreadPool worker) and gevent's greenlets
    # without needing an extra synchronization primitive.
    stop_flag = {"stop": False}

    def loop():
        model_path = _ensure_model_downloaded()
        if not model_path:
            _log("no model available, gesture tracking disabled")
            return

        # MediaPipe has its own internal (Google "Clearcut") anonymous usage-logging
        # system baked into the compiled library, unrelated to anything Astra does -
        # it periodically tries to phone home and, when that fails, logs a scary-
        # looking "Failed to send to clearcut" error to stderr. Confirmed harmless
        # (gestures keep firing correctly around it) but confirmed NOT suppressible
        # via GLOG_minloglevel - tried that, verified live over a 65s window (long
        # enough to cross its retry interval) that the error still appears regardless.
        # This logging call is hardcoded deep in the compiled library, bypassing the
        # normal verbosity gate. No known fix short of process-wide stderr
        # redirection, which risks hiding real errors too - leaving as known,
        # cosmetic-only noise rather than shipping a fix that doesn't actually work.
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except ImportError as error:
            _log(f"mediapipe/opencv not available: {error!r}")
            return

        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = vision.GestureRecognizerOptions(base_options=base_options, num_hands=1)
        recognizer = vision.GestureRecognizer.create_from_options(options)

        capture = cv2.VideoCapture(0)
        if not capture.isOpened():
            _log("could not open camera, gesture tracking disabled")
            recognizer.close()
            return
        _log("camera opened, gesture tracking started")

        debouncer = _GestureDebouncer()
        swipe_detector = _SwipeDetector()
        try:
            while not stop_flag["stop"]:
                ok, frame = capture.read()
                if not ok:
                    time_module.sleep(FRAME_INTERVAL_SECONDS)
                    continue

                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                result = recognizer.recognize(mp_image)

                gesture_name, confidence = None, 0.0
                if result.gestures:
                    top = result.gestures[0][0]
                    gesture_name, confidence = top.category_name, top.score

                fired = debouncer.feed(gesture_name, confidence)
                if fired and fired in GESTURE_ACTIONS:
                    _log(f"fired: {fired}")
                    result_queue.put(fired)

                # Wrist (landmark 0) x/y, normalized 0-1 - same inference call the
                # gesture classification above already used, no extra cost.
                wrist_x = wrist_y = None
                if result.hand_landmarks:
                    wrist = result.hand_landmarks[0][0]
                    wrist_x, wrist_y = wrist.x, wrist.y
                swipe_fired = swipe_detector.feed(wrist_x, wrist_y, time_module.time())
                if swipe_fired and swipe_fired in GESTURE_ACTIONS:
                    result_queue.put(swipe_fired)

                time_module.sleep(FRAME_INTERVAL_SECONDS)
        finally:
            # Closing recognizer/capture here, from inside the same worker thread
            # that's been using them, and only once the loop has genuinely stopped.
            capture.release()
            recognizer.close()
            _log("gesture tracking stopped")

    pool = ThreadPool(1)
    worker = pool.spawn(loop)

    def consumer():
        while True:
            gesture_name = result_queue.get()
            try:
                on_gesture(gesture_name)
            except Exception as error:
                _log(f"on_gesture callback raised: {error!r}")

    consumer_greenlet = gevent.spawn(consumer)

    def stop():
        # Confirmed live this needs to be called explicitly from eel's close_callback
        # (see eel_bridge.py/main.py), NOT via Python's atexit module: atexit handlers
        # run in LIFO order, and mediapipe registers its own internal executor-teardown
        # atexit hook lazily (the first time it's actually used) - meaning it can end
        # up running BEFORE this one regardless of stop-signal timing, since it was
        # registered later. Reproduced live: an atexit-based version of this still hit
        # "RuntimeError: cannot schedule new futures after interpreter shutdown" from
        # both recognize() and close(), because mediapipe's own executor could already
        # be torn down by the time this ran. eel's close_callback fires during normal
        # operation (when the window closes), well before any atexit machinery, which
        # sidesteps the ordering race entirely.
        stop_flag["stop"] = True
        try:
            worker.get(timeout=2)
        except Exception:
            pass
        consumer_greenlet.kill()

    return stop
