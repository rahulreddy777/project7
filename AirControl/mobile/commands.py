"""
mobile/commands.py
=====================
Maps gesture names to mobile command actions, and enforces rate
limiting / validation before anything is sent over the wire.

Two separate rate-limiting strategies, matching the spec:
  * Discrete gestures (pinch/click, swipe, back, home) -> fire once,
    debounced upstream in the gesture engine, and additionally
    capped here so a bug elsewhere can never spam the socket.
  * Continuous gestures (thumb up/down -> scroll) -> throttled to a
    steady interval while the gesture is held, not sent every frame.
"""

import time
from dataclasses import dataclass
from typing import Dict, Optional

from config import CONFIG
from mobile.protocol import SUPPORTED_ACTIONS, ProtocolError


# Gesture name (from gesture_engine.py) -> mobile command action.
# This is intentionally separate from the laptop-mode mapping in
# gesture_router.py so the two destinations can diverge if needed.
GESTURE_TO_MOBILE_ACTION = {
    "THUMB_UP": "SCROLL_UP",
    "THUMB_DOWN": "SCROLL_DOWN",
    "PINCH_START": "CLICK",          # click / play-pause, decided by the app itself
    "FIST": "BACK",
    "HOME_DWELL": "HOME",
    "SWIPE_LEFT": "SWIPE_LEFT",
    "SWIPE_RIGHT": "SWIPE_RIGHT",
}

# Gestures that represent a *held* state rather than a one-shot event.
CONTINUOUS_GESTURES = {"THUMB_UP", "THUMB_DOWN"}


class RateLimiter:
    """Simple token-bucket style limiter: at most `max_per_second`
    events per rolling second, plus an optional fixed minimum
    interval for a specific key (used for continuous scroll)."""

    def __init__(self, max_per_second: Optional[float] = None):
        self.max_per_second = max_per_second or CONFIG.network.max_commands_per_second
        self._timestamps = []
        self._last_by_key: Dict[str, float] = {}

    def allow_global(self, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        window_start = now - 1.0
        self._timestamps = [t for t in self._timestamps if t >= window_start]
        if len(self._timestamps) >= self.max_per_second:
            return False
        self._timestamps.append(now)
        return True

    def allow_key(self, key: str, min_interval: float, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        last = self._last_by_key.get(key, 0.0)
        if now - last < min_interval:
            return False
        self._last_by_key[key] = now
        return True


def gesture_to_action(gesture_name: str) -> Optional[str]:
    """Returns the mobile command action for a gesture, or None if
    that gesture has no mobile mapping."""
    return GESTURE_TO_MOBILE_ACTION.get(gesture_name)


def validate_action(action: str) -> None:
    if action not in SUPPORTED_ACTIONS:
        raise ProtocolError(f"Refusing to send unsupported action: {action}")


@dataclass
class ScrollThrottle:
    """Wraps RateLimiter specifically for the continuous scroll case
    described in the spec (section 17)."""
    limiter: RateLimiter

    def should_send(self, direction: str, now: Optional[float] = None) -> bool:
        interval = CONFIG.scroll.mobile_scroll_interval
        return self.limiter.allow_key(f"scroll:{direction}", interval, now)
