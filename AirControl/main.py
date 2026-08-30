"""
AirControl — main.py
=======================
Entry point. Wires together:

    webcam -> HandTracker -> LandmarkSmoother -> GestureEngine
        -> GestureRouter -> (laptop input controllers | MobileServer)

Dual-hand control mode:
    - LEFT HAND : Controls OS mouse cursor position (Index Tip) & Click/Scroll gestures
    - RIGHT HAND: Controls on-screen Virtual Keyboard (Hover & Pinch-to-Type)

Run:
    python main.py                 # BOTH mode (laptop + mobile), default
    python main.py --mode laptop   # laptop-only, no WebSocket server
    python main.py --mode mobile   # mobile-only, gestures never touch the OS
    python main.py --no-overlay    # hide the HUD for lower CPU use

Keyboard shortcuts (window focused):
    q        quit
    m        cycle destination: laptop -> mobile -> both
    k        toggle on-screen virtual keyboard
    p        generate a new pairing code / QR
"""

import argparse
import logging
import time

import cv2

from config import CONFIG, Destination, Mode
from gesture_router import GestureRouter
from input.keyboard_controller import KeyboardController
from input.mouse_controller import MouseController
from input.scroll_controller import ScrollController
from mobile.server import MobileServer
from ui import mobile_status, overlay
from ui.virtual_keyboard import VirtualKeyboard
from vision.gesture_engine import GestureEngine
from vision.hand_tracker import HandTracker
from vision.smoothing import LandmarkSmoother

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("aircontrol.main")


def parse_args():
    p = argparse.ArgumentParser(description="AirControl — hand gesture laptop/mobile control")
    p.add_argument("--mode", choices=["laptop", "mobile", "both"], default="both")
    p.add_argument("--no-overlay", action="store_true")
    p.add_argument("--camera-index", type=int, default=CONFIG.camera.device_index)
    return p.parse_args()


def main():
    args = parse_args()
    CONFIG.mode = Mode(args.mode.upper())
    CONFIG.show_overlay = not args.no_overlay
    CONFIG.camera.device_index = args.camera_index

    cap = cv2.VideoCapture(CONFIG.camera.device_index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CONFIG.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CONFIG.camera.height)
    if not cap.isOpened():
        logger.error("Could not open camera index %s", CONFIG.camera.device_index)
        return

    tracker = HandTracker()
    smoother = LandmarkSmoother()
    engine = GestureEngine()

    mobile_server = MobileServer()
    if CONFIG.mode in (Mode.MOBILE, Mode.BOTH):
        mobile_server.start()
        session = mobile_server.new_pairing_code()
        mobile_status.print_pairing_banner(mobile_server.host, mobile_server.port, session.code)

    mouse = MouseController(enable_cursor_tracking=True)
    router = GestureRouter(
        mobile_server=mobile_server,
        mouse=mouse,
        keyboard=KeyboardController(),
        scroll=ScrollController(),
    )
    router.set_mode(CONFIG.mode)

    vkeyboard = None
    pinch_active = False

    logger.info("AirControl running. Left Hand: Mouse Cursor | Right Hand: Virtual Keyboard.")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                logger.warning("Camera frame read failed, retrying...")
                time.sleep(0.05)
                continue

            if CONFIG.camera.mirror:
                frame = cv2.flip(frame, 1)

            if vkeyboard is None:
                h, w = frame.shape[:2]
                vkeyboard = VirtualKeyboard(w, h, router.keyboard)

            raw_hands = tracker.process(frame)
            smoothed_hands = []
            left_hand = None
            right_hand = None

            for hand in raw_hands:
                hand.points = smoother.smooth(hand.handedness, hand.points)
                smoothed_hands.append(hand)
                if hand.handedness == "Left":
                    left_hand = hand
                elif hand.handedness == "Right":
                    right_hand = hand

            # -------------------------------------------------------------
            # 1. Left Hand -> Mouse Cursor Tracking
            # -------------------------------------------------------------
            if left_hand:
                l_index = left_hand.points[HandTracker.INDEX_TIP]
                mouse.move_to_normalized(l_index[0], l_index[1])
            else:
                mouse.reset()

            # -------------------------------------------------------------
            # 2. Right Hand -> Virtual Keyboard Hover
            # -------------------------------------------------------------
            hover_key = None
            if right_hand and vkeyboard and vkeyboard.visible:
                r_index = right_hand.points[HandTracker.INDEX_TIP]
                hover_key = vkeyboard.hit_test(r_index[0], r_index[1])

            # -------------------------------------------------------------
            # 3. Gesture Events & Actions
            # -------------------------------------------------------------
            events = engine.update(smoothed_hands)
            for event in events:
                # Right Hand: typing on Virtual Keyboard
                if event.hand == "Right":
                    if vkeyboard and vkeyboard.visible and event.name == "PINCH_START":
                        if hover_key:
                            vkeyboard.press(hover_key)
                            router.last_command = f"TYPE '{hover_key.label}'"
                            router.last_gesture = f"PINCH ({hover_key.label})"
                            continue
                    # Route other right-hand gestures in mobile mode
                    if CONFIG.mode in (Mode.MOBILE, Mode.BOTH):
                        router.handle_event(event)

                # Left Hand: mouse clicks & OS navigation gestures
                elif event.hand == "Left":
                    if event.name == "PINCH_START":
                        pinch_active = True
                    elif event.name == "PINCH_RELEASE":
                        pinch_active = False
                    router.handle_event(event)

                else:
                    router.handle_event(event)

            # -------------------------------------------------------------
            # 4. Rendering & HUD
            # -------------------------------------------------------------
            if CONFIG.show_overlay:
                # Draw hand skeleton connections
                tracker.draw(frame, smoothed_hands)

                # Draw Virtual Keyboard
                if vkeyboard:
                    vkeyboard.draw(frame, hover_key)

                # Draw Left Hand pointer
                if left_hand:
                    l_pt = left_hand.points[HandTracker.INDEX_TIP]
                    overlay.draw_hand_pointer(
                        frame, l_pt[0], l_pt[1], "MOUSE (L)", overlay.CYAN, is_pinching=pinch_active
                    )

                # Draw Right Hand pointer
                if right_hand:
                    r_pt = right_hand.points[HandTracker.INDEX_TIP]
                    badge = f"KEY [{hover_key.label}]" if hover_key else "KEYBOARD (R)"
                    overlay.draw_hand_pointer(
                        frame, r_pt[0], r_pt[1], badge, overlay.GREEN
                    )

                # Draw Main Status HUD
                overlay.draw_hud(
                    frame,
                    hands_detected=bool(smoothed_hands),
                    mobile_connected=mobile_server.is_connected(),
                    last_gesture=router.last_gesture or "-",
                    last_command=router.last_command or "-",
                    mode=router.mode.value,
                    left_detected=bool(left_hand),
                    right_detected=bool(right_hand),
                    hover_key_label=(hover_key.label if hover_key else ""),
                    pairing_code=(mobile_server.pairing._current.code if mobile_server.pairing._current else ""),
                    laptop_ip=mobile_server.host,
                    port=mobile_server.port,
                )
                overlay.draw_pinch_indicator(frame, pinch_active)

                cv2.imshow("AirControl", frame)

            # -------------------------------------------------------------
            # 5. Hotkeys
            # -------------------------------------------------------------
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('m'):
                order = [Destination.LAPTOP, Destination.MOBILE, Destination.BOTH]
                idx = order.index(router.destination)
                router.set_destination(order[(idx + 1) % len(order)])
                logger.info("Destination -> %s", router.destination.value)
            elif key == ord('k'):
                if vkeyboard:
                    vkeyboard.toggle()
            elif key == ord('p') and CONFIG.mode in (Mode.MOBILE, Mode.BOTH):
                session = mobile_server.new_pairing_code()
                mobile_status.print_pairing_banner(mobile_server.host, mobile_server.port, session.code)

    finally:
        cap.release()
        cv2.destroyAllWindows()
        tracker.close()
        mobile_server.stop()
        logger.info("AirControl stopped.")


if __name__ == "__main__":
    main()
