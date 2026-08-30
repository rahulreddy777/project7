"""
ui/overlay.py
================
Draws the on-camera-feed HUD: status panel, hand pointers (Left Hand: Mouse,
Right Hand: Keyboard), last gesture + command, and pairing info.
"""

import cv2

GREEN = (80, 220, 120)
CYAN = (230, 200, 50)
AMBER = (50, 200, 255)
RED = (70, 70, 235)
YELLOW = (60, 200, 240)
WHITE = (240, 240, 240)
GRAY = (140, 140, 140)


def draw_hud(frame, *, hands_detected: bool, mobile_connected: bool,
             last_gesture: str, last_command: str, mode: str,
             left_detected: bool = False, right_detected: bool = False,
             hover_key_label: str = "",
             pairing_code: str = "", laptop_ip: str = "", port: int = 0):
    h, w = frame.shape[:2]
    panel_w = 360
    panel_h = 220
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (panel_w, panel_h), (20, 20, 25), -1)
    cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

    y = 26
    line_h = 22

    def line(text, color=WHITE):
        nonlocal y
        cv2.putText(frame, text, (14, y), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 1, cv2.LINE_AA)
        y += line_h

    line("AIRCONTROL — DUAL HAND MODE", WHITE)
    line(f"Mode: {mode}", GRAY)
    line(f"Left Hand (Mouse): {'ACTIVE' if left_detected else 'Searching...'}",
         CYAN if left_detected else GRAY)
    
    right_text = f"Right Hand (Keys): {'HOVER [' + hover_key_label + ']' if hover_key_label else ('ACTIVE' if right_detected else 'Searching...')}"
    line(right_text, GREEN if right_detected else GRAY)

    line(f"Last Command: {last_command or '-'}", YELLOW)
    line(f"Last Gesture: {last_gesture or '-'}", AMBER)

    if not mobile_connected and pairing_code:
        line(f"Pair: {laptop_ip}:{port}  Code: {pairing_code}", WHITE)

    return frame


def draw_hand_pointer(frame, norm_x: float, norm_y: float, label: str, color, is_pinching: bool = False):
    h, w = frame.shape[:2]
    px = int(norm_x * w)
    py = int(norm_y * h)

    # Outer reticle
    radius = 16 if not is_pinching else 10
    thickness = -1 if is_pinching else 2
    cv2.circle(frame, (px, py), radius, color, thickness)
    cv2.circle(frame, (px, py), 4, (255, 255, 255), -1)

    # Crosshairs
    if not is_pinching:
        cv2.line(frame, (px - radius - 6, py), (px - radius, py), color, 2)
        cv2.line(frame, (px + radius, py), (px + radius + 6, py), color, 2)
        cv2.line(frame, (px, py - radius - 6), (px, py - radius), color, 2)
        cv2.line(frame, (px, py + radius), (px, py + radius + 6), color, 2)

    # Label badge
    cv2.putText(frame, label, (px + 18, py - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)


def draw_pinch_indicator(frame, active: bool):
    h, w = frame.shape[:2]
    color = GREEN if active else GRAY
    cv2.circle(frame, (w - 40, 40), 14, color, -1 if active else 2)
