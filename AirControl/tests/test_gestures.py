"""
tests/test_gestures.py
=========================
Unit tests for GestureEngine using synthetic landmark data (no camera
or MediaPipe runtime required) so these run fast in CI.

Landmark layout reference (MediaPipe Hands, 21 points):
  0 wrist, 1-4 thumb, 5-8 index, 9-12 middle, 13-16 ring, 17-20 pinky
"""

import time
import unittest

from vision.gesture_engine import GestureEngine
from vision.hand_tracker import HandLandmarks


def _flat_hand(handedness="Right"):
    """21 landmarks forming a loosely open flat hand, fingers extended
    upward from the wrist, used as a base to mutate per-test."""
    pts = [(0.5, 0.9, 0)] * 21
    # wrist
    pts[0] = (0.5, 0.9, 0)
    # thumb (cmc, mcp, ip, tip) angled to the side
    pts[1] = (0.46, 0.85, 0)
    pts[2] = (0.42, 0.80, 0)
    pts[3] = (0.40, 0.75, 0)
    pts[4] = (0.38, 0.70, 0)
    # index (mcp, pip, dip, tip) extended up
    pts[5] = (0.48, 0.75, 0)
    pts[6] = (0.48, 0.65, 0)
    pts[7] = (0.48, 0.55, 0)
    pts[8] = (0.48, 0.45, 0)
    # middle
    pts[9] = (0.50, 0.75, 0)
    pts[10] = (0.50, 0.63, 0)
    pts[11] = (0.50, 0.52, 0)
    pts[12] = (0.50, 0.40, 0)
    # ring
    pts[13] = (0.52, 0.75, 0)
    pts[14] = (0.52, 0.64, 0)
    pts[15] = (0.52, 0.54, 0)
    pts[16] = (0.52, 0.45, 0)
    # pinky
    pts[17] = (0.54, 0.76, 0)
    pts[18] = (0.54, 0.68, 0)
    pts[19] = (0.54, 0.60, 0)
    pts[20] = (0.54, 0.52, 0)
    return HandLandmarks(points=pts, handedness=handedness, score=0.95)


def _thumbs_up_hand(handedness="Left"):
    hand = _flat_hand(handedness)
    pts = list(hand.points)
    # curl the four fingers close to the wrist
    for tip, mcp in [(8, 5), (12, 9), (16, 13), (20, 17)]:
        mx, my, mz = pts[mcp]
        pts[tip] = (mx, my - 0.02, mz)  # tip barely past mcp -> "curled"
    # thumb tip clearly above (smaller y) the thumb mcp -> THUMB_UP
    pts[2] = (0.40, 0.78, 0)
    pts[4] = (0.40, 0.55, 0)
    hand.points = pts
    return hand


def _thumbs_down_hand(handedness="Left"):
    hand = _thumbs_up_hand(handedness)
    pts = list(hand.points)
    pts[2] = (0.40, 0.55, 0)
    pts[4] = (0.40, 0.80, 0)  # tip below mcp -> THUMB_DOWN
    hand.points = pts
    return hand


def _pinch_hand(handedness="Right", pinched=True):
    hand = _flat_hand(handedness)
    pts = list(hand.points)
    if pinched:
        pts[4] = (0.48, 0.46, 0)   # thumb tip
        pts[8] = (0.48, 0.45, 0)   # index tip, right next to thumb tip
    else:
        pts[4] = (0.38, 0.70, 0)
        pts[8] = (0.48, 0.45, 0)
    hand.points = pts
    return hand


def _fist_hand(handedness="Right"):
    hand = _flat_hand(handedness)
    pts = list(hand.points)
    wrist = pts[0]
    # Curl the four fingers close to the wrist.
    for tip in (8, 12, 16, 20):
        pts[tip] = (wrist[0], wrist[1] - 0.05, 0)
    # In a real fist the thumb tucks to the side across the folded
    # fingers rather than landing exactly on the index tip — offset
    # it so this fixture doesn't also read as a PINCH.
    pts[4] = (wrist[0] - 0.10, wrist[1] - 0.04, 0)
    hand.points = pts
    return hand


class TestThumbGestures(unittest.TestCase):
    def test_thumb_up_confirms_after_n_frames(self):
        engine = GestureEngine()
        engine.cfg.gesture_confirm_frames = 3
        now = time.time()
        fired = []
        for i in range(3):
            events = engine.update([_thumbs_up_hand()], now=now + i * 0.03)
            fired.extend(e.name for e in events)
        self.assertIn("THUMB_UP", fired)

    def test_thumb_down_detected(self):
        engine = GestureEngine()
        engine.cfg.gesture_confirm_frames = 2
        now = time.time()
        fired = []
        for i in range(3):
            events = engine.update([_thumbs_down_hand()], now=now + i * 0.03)
            fired.extend(e.name for e in events)
        self.assertIn("THUMB_DOWN", fired)

    def test_no_thumb_gesture_on_open_flat_hand(self):
        engine = GestureEngine()
        events = engine.update([_flat_hand()], now=time.time())
        names = [e.name for e in events]
        self.assertNotIn("THUMB_UP", names)
        self.assertNotIn("THUMB_DOWN", names)


class TestPinchGesture(unittest.TestCase):
    def test_pinch_start_then_release(self):
        engine = GestureEngine()
        now = time.time()
        e1 = engine.update([_pinch_hand(pinched=True)], now=now)
        self.assertTrue(any(e.name == "PINCH_START" for e in e1))

        # Holding should emit PINCH_HOLD, not another PINCH_START
        e2 = engine.update([_pinch_hand(pinched=True)], now=now + 0.05)
        self.assertTrue(any(e.name == "PINCH_HOLD" for e in e2))
        self.assertFalse(any(e.name == "PINCH_START" for e in e2))

        e3 = engine.update([_pinch_hand(pinched=False)], now=now + 0.1)
        self.assertTrue(any(e.name == "PINCH_RELEASE" for e in e3))

    def test_pinch_does_not_repeat_click_while_held(self):
        engine = GestureEngine()
        now = time.time()
        starts = 0
        for i in range(10):
            events = engine.update([_pinch_hand(pinched=True)], now=now + i * 0.02)
            starts += sum(1 for e in events if e.name == "PINCH_START")
        self.assertEqual(starts, 1, "PINCH_START must fire exactly once while held")


class TestFistGesture(unittest.TestCase):
    def test_fist_confirms_as_back(self):
        engine = GestureEngine()
        engine.cfg.gesture_confirm_frames = 2
        now = time.time()
        fired = []
        for i in range(3):
            events = engine.update([_fist_hand()], now=now + i * 0.03)
            fired.extend(e.name for e in events)
        self.assertIn("FIST", fired)


class TestHandDisappearResetsState(unittest.TestCase):
    def test_state_cleared_when_hand_leaves_frame(self):
        engine = GestureEngine()
        engine.update([_pinch_hand(pinched=True)], now=time.time())
        self.assertIn("Right", engine._states)
        engine.update([], now=time.time() + 0.1)  # no hands visible
        self.assertNotIn("Right", engine._states)


if __name__ == "__main__":
    unittest.main()
