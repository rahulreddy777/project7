"""
ui/mobile_status.py
======================
Formats and prints the mobile pairing banner shown on server start,
and (if a display is available) pops up the QR code image for fast
phone-side scanning. Keeping this separate from mobile/server.py so
the server module stays UI-agnostic and testable headlessly.
"""

import cv2
import numpy as np

from mobile.pairing import PairingManager


def print_pairing_banner(host: str, port: int, pairing_code: str):
    banner = f"""
================================
       AIRCONTROL MOBILE
================================

Server: RUNNING 🟢

IP:
{host}

Port:
{port}

Pairing Code:
{pairing_code}

Scan the QR code with the AirControl Android app,
or enter the IP + code manually.
Code expires shortly — restart pairing if it times out.
================================
"""
    print(banner)


def show_qr_window(pairing: PairingManager, host: str, port: int, pairing_code: str, window_name: str = "AirControl Pairing"):
    """Best-effort QR popup. Silently no-ops if qrcode/opencv can't
    render (e.g. headless server) — the printed banner is always the
    reliable fallback."""
    payload = pairing.build_qr_payload(host, port, pairing_code)
    png_bytes = pairing.render_qr_png_bytes(payload)
    if png_bytes is None:
        print(pairing.render_qr_ascii(payload))
        return

    arr = np.frombuffer(png_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return
    img = cv2.resize(img, (300, 300), interpolation=cv2.INTER_NEAREST)
    try:
        cv2.imshow(window_name, img)
        cv2.waitKey(1)
    except cv2.error:
        # No GUI backend available (headless environment) — that's fine.
        pass
