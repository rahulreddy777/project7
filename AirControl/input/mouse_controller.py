"""
input/mouse_controller.py
============================
Translates gesture events and hand tracking coordinates into real OS mouse
actions on the laptop using pyautogui.
"""

import logging
from typing import Optional
import pyautogui

from config import CONFIG

logger = logging.getLogger("aircontrol.mouse")

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0


class MouseController:
    def __init__(self, enable_cursor_tracking: Optional[bool] = None):
        cfg = CONFIG.mouse
        self.enable_cursor_tracking = (
            enable_cursor_tracking if enable_cursor_tracking is not None else cfg.enable_cursor_tracking
        )
        self._screen_w, self._screen_h = pyautogui.size()
        self._smooth_x: Optional[float] = None
        self._smooth_y: Optional[float] = None

    def click(self):
        try:
            pyautogui.click()
        except pyautogui.FailSafeException:
            pass

    def double_click(self):
        try:
            pyautogui.doubleClick()
        except pyautogui.FailSafeException:
            pass

    def reset(self):
        """Reset smoothing state when hand leaves view."""
        self._smooth_x = None
        self._smooth_y = None

    def move_to_normalized(self, x: float, y: float):
        """x, y in 0..1 (normalized hand position). Maps to screen coordinates
        with active margin calibration and smoothing."""
        if not self.enable_cursor_tracking:
            return

        cfg = CONFIG.mouse
        mx = cfg.active_margin_x
        my = cfg.active_margin_y

        # Scale normalized coordinates with active margin
        clamped_x = max(mx, min(1.0 - mx, x))
        clamped_y = max(my, min(1.0 - my, y))

        norm_x = (clamped_x - mx) / max(1e-4, (1.0 - 2.0 * mx))
        norm_y = (clamped_y - my) / max(1e-4, (1.0 - 2.0 * my))

        # Apply exponential moving average (EMA) smoothing
        alpha = cfg.smoothing_factor
        if self._smooth_x is None:
            self._smooth_x = norm_x
            self._smooth_y = norm_y
        else:
            self._smooth_x = self._smooth_x * (1.0 - alpha) + norm_x * alpha
            self._smooth_y = self._smooth_y * (1.0 - alpha) + norm_y * alpha

        # Clamped pixel coordinates safe from screen corner failsafe triggers
        px = int(max(4, min(self._screen_w - 5, self._smooth_x * self._screen_w)))
        py = int(max(4, min(self._screen_h - 5, self._smooth_y * self._screen_h)))

        try:
            pyautogui.moveTo(px, py, duration=0)
        except pyautogui.FailSafeException:
            pass
