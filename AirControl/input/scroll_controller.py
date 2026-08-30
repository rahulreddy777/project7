"""
input/scroll_controller.py
=============================
Continuous scrolling while THUMB_UP / THUMB_DOWN is held, rate-limited
so a held gesture doesn't flood the OS with scroll events.
"""

import time

import pyautogui

from config import CONFIG


class ScrollController:
    def __init__(self):
        self.cfg = CONFIG.scroll
        self._last_scroll_time = 0.0

    def tick(self, direction: str):
        """Call once per frame while the scroll gesture is active.
        Internally rate-limited to `laptop_scroll_interval`."""
        now = time.time()
        if now - self._last_scroll_time < self.cfg.laptop_scroll_interval:
            return
        self._last_scroll_time = now

        amount = self.cfg.laptop_scroll_step
        if direction == "SCROLL_UP":
            pyautogui.scroll(amount)
        elif direction == "SCROLL_DOWN":
            pyautogui.scroll(-amount)
