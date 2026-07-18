import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from astra.services import gesture_service as gs


class GestureDebouncerTests(unittest.TestCase):
    def test_does_not_fire_before_reaching_required_hits(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.REQUIRED_HITS - 1):
            self.assertIsNone(debouncer.feed("Open_Palm", 0.9))

    def test_fires_once_required_hits_is_reached(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.REQUIRED_HITS - 1):
            debouncer.feed("Open_Palm", 0.9)
        self.assertEqual(debouncer.feed("Open_Palm", 0.9), "Open_Palm")

    def test_tolerates_a_single_missed_frame_within_the_window(self):
        # Real gestures were measured at 0.6-0.73 confidence, right at the edge of
        # MIN_CONFIDENCE - a single dip below threshold during an otherwise-held
        # gesture must not force starting over from zero.
        debouncer = gs._GestureDebouncer()
        debouncer.feed("Open_Palm", 0.9)
        debouncer.feed("Open_Palm", gs.MIN_CONFIDENCE - 0.01)  # one missed frame
        debouncer.feed("Open_Palm", 0.9)
        self.assertEqual(debouncer.feed("Open_Palm", 0.9), "Open_Palm")

    def test_does_not_refire_while_the_same_gesture_is_held(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.REQUIRED_HITS):
            debouncer.feed("Open_Palm", 0.9)
        # already fired by now - holding it steady for more frames must not refire
        for _ in range(10):
            self.assertIsNone(debouncer.feed("Open_Palm", 0.9))

    def test_refires_after_the_gesture_drops_out_of_the_window(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.REQUIRED_HITS):
            debouncer.feed("Open_Palm", 0.9)

        for _ in range(gs.WINDOW_SIZE):
            debouncer.feed(None, 0.0)  # hand drops to neutral, ages the old hits out

        for _ in range(gs.REQUIRED_HITS - 1):
            self.assertIsNone(debouncer.feed("Open_Palm", 0.9))
        self.assertEqual(debouncer.feed("Open_Palm", 0.9), "Open_Palm")

    def test_low_confidence_frames_do_not_count_toward_the_window(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.WINDOW_SIZE + 2):
            result = debouncer.feed("Open_Palm", gs.MIN_CONFIDENCE - 0.01)
            self.assertIsNone(result)

    def test_none_gesture_string_is_treated_as_no_gesture(self):
        # MediaPipe's own classifier literally returns the string "None" for no gesture.
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.WINDOW_SIZE + 2):
            self.assertIsNone(debouncer.feed("None", 0.99))

    def test_different_gesture_after_firing_can_fire_once_it_reaches_required_hits(self):
        debouncer = gs._GestureDebouncer()
        for _ in range(gs.REQUIRED_HITS):
            debouncer.feed("Open_Palm", 0.9)  # fires

        for _ in range(gs.REQUIRED_HITS - 1):
            debouncer.feed("Thumb_Up", 0.9)
        self.assertEqual(debouncer.feed("Thumb_Up", 0.9), "Thumb_Up")

    def test_real_noisy_attempt_from_live_log_now_fires(self):
        # Exact sequence captured from real diagnostic logging (t=100.28-100.78 in
        # the session log): a genuine held Open_Palm attempt that never fired under
        # the original settings (confidence dipping to 0.58, and the classifier's
        # top category flipping to an explicit "None" for two frames mid-gesture).
        # This was the concrete evidence behind loosening WINDOW_SIZE/REQUIRED_HITS/
        # MIN_CONFIDENCE - this exact sequence must now fire.
        debouncer = gs._GestureDebouncer()
        sequence = [
            ("Open_Palm", 0.73),
            ("Open_Palm", 0.79),
            ("None", 0.61),
            ("None", 0.73),
            ("Open_Palm", 0.58),
            ("Open_Palm", 0.75),
        ]
        results = [debouncer.feed(name, confidence) for name, confidence in sequence]
        self.assertIn("Open_Palm", results)


class GestureActionsTests(unittest.TestCase):
    def test_every_gesture_maps_to_a_callable_and_a_message(self):
        expected_gestures = {
            "Closed_Fist", "Open_Palm", "Pointing_Up",
            "Thumb_Down", "Thumb_Up", "Victory", "ILoveYou", "Swipe",
        }
        self.assertEqual(set(gs.GESTURE_ACTIONS.keys()), expected_gestures)
        for gesture_name, (function, message) in gs.GESTURE_ACTIONS.items():
            with self.subTest(gesture=gesture_name):
                self.assertTrue(callable(function))
                self.assertIsInstance(message, str)
                self.assertTrue(message)

    def test_open_palm_and_closed_fist_are_pause_and_play(self):
        # Explicit user feedback after live-testing: pause/play is a more intuitive
        # complementary pair than pause/mute.
        pause_function, pause_message = gs.GESTURE_ACTIONS["Open_Palm"]
        play_function, play_message = gs.GESTURE_ACTIONS["Closed_Fist"]
        self.assertIn("pause", pause_message.lower())
        self.assertIn("resumed", play_message.lower())


class SwipeDetectorTests(unittest.TestCase):
    def test_no_hand_in_frame_never_fires(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        for i in range(10):
            self.assertIsNone(detector.feed(None, None, now + i * 0.1))

    def test_fast_horizontal_movement_fires_a_swipe(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        self.assertIsNone(detector.feed(0.1, 0.5, now))
        # move most of the way across the frame within the history window
        result = detector.feed(0.1 + gs.SWIPE_MIN_DISPLACEMENT + 0.05, 0.5, now + 0.3)
        self.assertEqual(result, "Swipe")

    def test_swipe_right_to_left_also_fires(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        self.assertIsNone(detector.feed(0.9, 0.5, now))
        result = detector.feed(0.9 - gs.SWIPE_MIN_DISPLACEMENT - 0.05, 0.5, now + 0.3)
        self.assertEqual(result, "Swipe")

    def test_small_movement_does_not_fire(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        self.assertIsNone(detector.feed(0.5, 0.5, now))
        self.assertIsNone(detector.feed(0.5 + gs.SWIPE_MIN_DISPLACEMENT - 0.1, 0.5, now + 0.2))

    def test_mostly_vertical_movement_does_not_fire(self):
        # A large but mostly-vertical movement (e.g. raising the hand) shouldn't
        # register as a horizontal swipe.
        detector = gs._SwipeDetector()
        now = 1000.0
        self.assertIsNone(detector.feed(0.5, 0.1, now))
        result = detector.feed(0.55, 0.1 + gs.SWIPE_MIN_DISPLACEMENT + 0.1, now + 0.3)
        self.assertIsNone(result)

    def test_movement_spread_beyond_history_window_does_not_fire(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        detector.feed(0.1, 0.5, now)
        # Same total displacement, but spread out over longer than the history
        # window - old samples should have aged out, so there's nothing to compare
        # the final position against.
        result = detector.feed(
            0.1 + gs.SWIPE_MIN_DISPLACEMENT + 0.05, 0.5, now + gs.SWIPE_HISTORY_SECONDS + 0.5
        )
        self.assertIsNone(result)

    def test_refractory_period_prevents_immediate_refire(self):
        detector = gs._SwipeDetector()
        now = 1000.0
        detector.feed(0.1, 0.5, now)
        self.assertEqual(detector.feed(0.1 + gs.SWIPE_MIN_DISPLACEMENT + 0.05, 0.5, now + 0.3), "Swipe")

        # Immediately swiping back should not refire within the refractory window
        detector.feed(0.1 + gs.SWIPE_MIN_DISPLACEMENT + 0.05, 0.5, now + 0.4)
        result = detector.feed(0.1, 0.5, now + 0.4 + gs.SWIPE_REFRACTORY_SECONDS - 0.1)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
