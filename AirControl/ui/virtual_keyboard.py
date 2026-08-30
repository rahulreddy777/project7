"""
ui/virtual_keyboard.py
=========================
A responsive on-screen virtual keyboard rendered into the OpenCV window.
The right hand's index finger hovers over keys, and a right-hand pinch
triggers the key press without interfering with the left hand's mouse control.
"""

import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2

from input.keyboard_controller import KeyboardController

ROWS = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl"),
    list("zxcvbnm"),
    ["SPACE", "BACKSPACE", "ENTER"],
]


@dataclass
class Key:
    label: str
    x1: int
    y1: int
    x2: int
    y2: int

    def contains(self, px: int, py: int) -> bool:
        return self.x1 <= px <= self.x2 and self.y1 <= py <= self.y2


class VirtualKeyboard:
    def __init__(self, frame_w: int, frame_h: int, keyboard_controller: Optional[KeyboardController] = None):
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.kb = keyboard_controller or KeyboardController()
        self.visible = True
        self.keys: List[Key] = []
        self._last_pressed_key: Optional[str] = None
        self._last_pressed_time: float = 0.0
        self._layout()

    def _layout(self):
        top = int(self.frame_h * 0.52)
        row_h = int(self.frame_h * 0.09)
        self.keys = []
        for r, row in enumerate(ROWS):
            key_w = self.frame_w // max(len(row), 1)
            for c, label in enumerate(row):
                x1 = c * key_w + 3
                x2 = (c + 1) * key_w - 3
                y1 = top + r * row_h + 3
                y2 = top + (r + 1) * row_h - 3
                self.keys.append(Key(label, x1, y1, x2, y2))

    def toggle(self):
        self.visible = not self.visible

    def hit_test(self, norm_x: float, norm_y: float) -> Optional[Key]:
        px, py = int(norm_x * self.frame_w), int(norm_y * self.frame_h)
        for key in self.keys:
            if key.contains(px, py):
                return key
        return None

    def press(self, key: Key):
        self._last_pressed_key = key.label
        self._last_pressed_time = time.time()

        if key.label == "SPACE":
            self.kb.press_key("space")
        elif key.label == "BACKSPACE":
            self.kb.press_key("backspace")
        elif key.label == "ENTER":
            self.kb.press_key("enter")
        else:
            self.kb.press_key(key.label)

    def draw(self, frame, hover_key: Optional[Key] = None):
        if not self.visible:
            return frame

        # Draw semi-transparent background tray for keyboard
        overlay = frame.copy()
        top_y = int(self.frame_h * 0.50)
        cv2.rectangle(overlay, (0, top_y), (self.frame_w, self.frame_h), (25, 25, 30), -1)
        cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

        now = time.time()
        is_flashing = (now - self._last_pressed_time) < 0.22

        for key in self.keys:
            # Default key color
            bg_color = (60, 60, 65)
            border_color = (100, 100, 110)
            text_color = (240, 240, 240)

            # Pressed flash
            if is_flashing and key.label == self._last_pressed_key:
                bg_color = (50, 210, 240)      # Bright gold/cyan flash
                border_color = (255, 255, 255)
                text_color = (10, 10, 10)
            # Hovered key
            elif hover_key is key:
                bg_color = (80, 180, 90)       # Emerald hover
                border_color = (120, 240, 140)
                text_color = (255, 255, 255)

            cv2.rectangle(frame, (key.x1, key.y1), (key.x2, key.y2), bg_color, -1)
            cv2.rectangle(frame, (key.x1, key.y1), (key.x2, key.y2), border_color, 2)

            label = key.label
            font_scale = 0.45 if len(label) > 3 else 0.6
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
            cx = (key.x1 + key.x2) // 2 - tw // 2
            cy = (key.y1 + key.y2) // 2 + th // 2
            cv2.putText(frame, label, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, font_scale, text_color, 1, cv2.LINE_AA)

        return frame
