"""
tests/test_commands.py
=========================
Tests for mobile/commands.py (gesture->action mapping, rate limiting)
and mobile/pairing.py (code generation/verification, token issuance).
"""

import time
import unittest

from mobile.commands import RateLimiter, gesture_to_action, validate_action
from mobile.pairing import PairingManager
from mobile.protocol import ProtocolError


class TestGestureMapping(unittest.TestCase):
    def test_known_gestures_map_to_actions(self):
        self.assertEqual(gesture_to_action("THUMB_UP"), "SCROLL_UP")
        self.assertEqual(gesture_to_action("THUMB_DOWN"), "SCROLL_DOWN")
        self.assertEqual(gesture_to_action("PINCH_START"), "CLICK")
        self.assertEqual(gesture_to_action("FIST"), "BACK")
        self.assertEqual(gesture_to_action("HOME_DWELL"), "HOME")

    def test_unmapped_gesture_returns_none(self):
        self.assertIsNone(gesture_to_action("PINCH_HOLD"))
        self.assertIsNone(gesture_to_action("NOT_A_REAL_GESTURE"))

    def test_validate_action_rejects_unknown(self):
        with self.assertRaises(ProtocolError):
            validate_action("DELETE_ALL_PHOTOS")


class TestRateLimiter(unittest.TestCase):
    def test_global_limit_blocks_after_threshold(self):
        limiter = RateLimiter(max_per_second=3)
        now = time.time()
        results = [limiter.allow_global(now) for _ in range(5)]
        self.assertEqual(results, [True, True, True, False, False])

    def test_global_limit_resets_after_window(self):
        limiter = RateLimiter(max_per_second=2)
        now = time.time()
        self.assertTrue(limiter.allow_global(now))
        self.assertTrue(limiter.allow_global(now))
        self.assertFalse(limiter.allow_global(now))
        self.assertTrue(limiter.allow_global(now + 1.1))

    def test_keyed_min_interval(self):
        limiter = RateLimiter()
        now = time.time()
        self.assertTrue(limiter.allow_key("scroll:up", 0.1, now))
        self.assertFalse(limiter.allow_key("scroll:up", 0.1, now + 0.05))
        self.assertTrue(limiter.allow_key("scroll:up", 0.1, now + 0.11))


class TestPairing(unittest.TestCase):
    def test_generate_and_verify_code(self):
        pm = PairingManager()
        session = pm.generate_code()
        self.assertEqual(len(session.code), 6)
        self.assertTrue(pm.verify_code(session.code))

    def test_code_is_single_use(self):
        pm = PairingManager()
        session = pm.generate_code()
        self.assertTrue(pm.verify_code(session.code))
        self.assertFalse(pm.verify_code(session.code))  # consumed already

    def test_wrong_code_rejected(self):
        pm = PairingManager()
        pm.generate_code()
        self.assertFalse(pm.verify_code("000000"))

    def test_expired_code_rejected(self):
        pm = PairingManager()
        session = pm.generate_code()
        session.created_at = time.time() - 10_000  # force expiry
        self.assertFalse(pm.verify_code(session.code))

    def test_session_token_issued_and_verified(self):
        pm = PairingManager()
        token = pm.issue_session_token()
        self.assertTrue(pm.verify_session_token(token))
        self.assertFalse(pm.verify_session_token("not-a-real-token"))


if __name__ == "__main__":
    unittest.main()
