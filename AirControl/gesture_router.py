"""
gesture_router.py
====================
The single place that decides, for every gesture event coming out of
vision/gesture_engine.py, what should actually happen:

    THUMB_UP
       |
       v
    Destination?
       +-- Laptop -> scroll_controller.tick("SCROLL_UP")
       +-- Mobile -> mobile_server.send_command("SCROLL_UP")
       +-- Both   -> both of the above

Routing target is configurable at runtime (LAPTOP / MOBILE / BOTH)
and can be changed from the UI without restarting the app.
"""

import logging
import time
from typing import Callable, Optional

from config import CONFIG, Destination, Mode
from input.keyboard_controller import KeyboardController
from input.mouse_controller import MouseController
from input.scroll_controller import ScrollController
from mobile.commands import CONTINUOUS_GESTURES, RateLimiter, gesture_to_action
from mobile.server import MobileServer
from vision.gesture_engine import GestureEvent

logger = logging.getLogger("aircontrol.router")


class GestureRouter:
    def __init__(self, mobile_server: MobileServer,
                 mouse: Optional[MouseController] = None,
                 keyboard: Optional[KeyboardController] = None,
                 scroll: Optional[ScrollController] = None):
        self.mode: Mode = CONFIG.mode
        self.destination: Destination = CONFIG.default_destination

        self.mobile_server = mobile_server
        self.mouse = mouse or MouseController()
        self.keyboard = keyboard or KeyboardController()
        self.scroll = scroll or ScrollController()

        self._mobile_rate_limiter = RateLimiter()
        self.last_gesture: Optional[str] = None
        self.last_command: Optional[str] = None

        # Media player toggle state for PLAY_PAUSE-vs-CLICK ambiguity
        # described in the spec (section 8): a pinch is CLICK by
        # default, and the mobile app itself decides whether "CLICK"
        # means tap-to-play or tap-to-pause based on what's on screen.
        # We still expose an explicit PLAY_PAUSE action for laptop mode.

    def set_mode(self, mode: Mode):
        self.mode = mode

    def set_destination(self, destination: Destination):
        self.destination = destination

    def handle_event(self, event: GestureEvent):
        self.last_gesture = event.name

        wants_laptop = self.mode in (Mode.LAPTOP, Mode.BOTH) and self.destination in (Destination.LAPTOP, Destination.BOTH)
        wants_mobile = self.mode in (Mode.MOBILE, Mode.BOTH) and self.destination in (Destination.MOBILE, Destination.BOTH)

        if wants_laptop:
            self._handle_laptop(event)
        if wants_mobile:
            self._handle_mobile(event)

    # ------------------------------------------------------------------ #
    # Laptop-mode actions
    # ------------------------------------------------------------------ #

    def _handle_laptop(self, event: GestureEvent):
        name = event.name
        if name == "THUMB_UP":
            self.scroll.tick("SCROLL_UP")
            self.last_command = "SCROLL_UP (laptop)"
        elif name == "THUMB_DOWN":
            self.scroll.tick("SCROLL_DOWN")
            self.last_command = "SCROLL_DOWN (laptop)"
        elif name == "PINCH_START":
            self.mouse.click()
            self.last_command = "CLICK (laptop)"
        elif name == "FIST":
            self.keyboard.back()
            self.last_command = "BACK (laptop)"
        elif name == "HOME_DWELL":
            self.keyboard.go_home_desktop()
            self.last_command = "HOME (laptop)"
        elif name == "SWIPE_LEFT":
            self.keyboard.hotkey("alt", "left")
            self.last_command = "SWIPE_LEFT (laptop)"
        elif name == "SWIPE_RIGHT":
            self.keyboard.hotkey("alt", "right")
            self.last_command = "SWIPE_RIGHT (laptop)"

    # ------------------------------------------------------------------ #
    # Mobile-mode actions
    # ------------------------------------------------------------------ #

    def _handle_mobile(self, event: GestureEvent):
        name = event.name
        action = gesture_to_action(name)
        if action is None:
            return

        now = time.time()

        if name in CONTINUOUS_GESTURES:
            # Throttle held gestures instead of sending every frame.
            interval = CONFIG.scroll.mobile_scroll_interval
            key = f"mobile:{action}"
            if not self._mobile_rate_limiter.allow_key(key, interval, now):
                return
        else:
            if not self._mobile_rate_limiter.allow_global(now):
                logger.debug("Global mobile rate limit hit, dropping %s", action)
                return

        sent = self.mobile_server.send_command(action, confidence=event.confidence)
        if sent:
            self.last_command = f"{action} (mobile)"
