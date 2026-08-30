# AirControl — Hand Gesture Laptop ↔ Mobile Control

Control your laptop **and your phone** using hand gestures read from your
laptop's webcam. The laptop runs the camera + AI gesture detection; the
phone is a lightweight companion that receives commands over your local
Wi-Fi network.

```
📷 Laptop Camera → MediaPipe → Gesture Engine → Gesture Router
                                                     │
                                     ┌───────────────┼───────────────┐
                                     ▼                                ▼
                              💻 Laptop mouse/keyboard        📱 Phone (WebSocket)
```

## Project layout

```
AirControl/
├── main.py                  # entry point — run this
├── config.py                # every tunable constant lives here
├── requirements.txt
├── vision/                  # webcam → hand landmarks → gesture events
│   ├── hand_tracker.py
│   ├── gesture_engine.py
│   └── smoothing.py
├── input/                   # laptop-side mouse/keyboard/scroll actions
│   ├── mouse_controller.py
│   ├── keyboard_controller.py
│   └── scroll_controller.py
├── mobile/                  # WebSocket server, protocol, pairing
│   ├── server.py
│   ├── protocol.py
│   ├── commands.py
│   └── pairing.py
├── ui/                      # on-screen HUD + virtual keyboard
│   ├── overlay.py
│   ├── virtual_keyboard.py
│   └── mobile_status.py
├── gesture_router.py         # decides: laptop / mobile / both
├── tests/                    # unit tests (27 passing, no camera needed)
└── mobile-app/                # Android Studio project (Kotlin)
```

## Quick start (laptop)

```bash
cd AirControl
pip install -r requirements.txt
python main.py                 # BOTH mode: laptop + mobile
python main.py --mode laptop   # laptop-only, no WebSocket server at all
python main.py --mode mobile   # phone-only, gestures never touch the OS
```

On start you'll see a pairing banner:

```
================================
       AIRCONTROL MOBILE
================================
Server: RUNNING 🟢
IP: 192.168.1.10
Port: 8765
Pairing Code: 483921
================================
```

A QR code pops up in a small window if your environment has a display
(`opencv`'s `imshow`); otherwise an ASCII-art QR prints to the terminal.
Both encode `{host, port, pairing_code}` — no permanent credential, so a
photographed QR code is useless once the code expires
(`NetworkConfig.pairing_token_ttl_seconds`, 5 minutes by default).

**Keyboard shortcuts** (with the camera window focused):
| Key | Action |
|---|---|
| `q` | Quit |
| `m` | Cycle destination: laptop → mobile → both |
| `k` | Toggle the on-screen gesture-driven virtual keyboard |
| `p` | Generate a fresh pairing code / QR |

## Quick start (Android app)

Open `mobile-app/` in Android Studio (Hedgehog+), let Gradle sync, run
on a device on the **same Wi-Fi network** as the laptop. Either:

- Tap **SCAN QR CODE** and point the camera at the laptop's pairing window, or
- Enter the IP, port, and 6-digit pairing code manually.

The first time you connect, Android will ask you to enable AirControl's
Accessibility Service (needed for scroll/swipe/back/home — see
[Platform limitations](#platform-limitations)). The app explains why
before it sends you to Settings; it never enables the service silently.

## Gesture reference

| Gesture | Laptop action | Mobile command |
|---|---|---|
| 👍 Left thumb up | Scroll up | `SCROLL_UP` |
| 👎 Left thumb down | Scroll down | `SCROLL_DOWN` |
| 🤏 Thumb+index pinch | Click | `CLICK` (app treats it as tap or play/pause) |
| ✊ Fist | Back (Alt+Left) | `BACK` |
| ✋ Open palm, held ~1.2s | Show desktop | `HOME` |
| 👉 / 👈 Swipe | Alt+Right / Alt+Left | `SWIPE_RIGHT` / `SWIPE_LEFT` |

All discrete gestures require holding the pose for a few consecutive
frames before they "fire" (`GestureConfig.gesture_confirm_frames`) and
are debounced afterward, so a held pose fires once, not once per frame.
Held gestures like scroll are rate-limited instead of confirm/debounced
(see `mobile/commands.py` and `input/scroll_controller.py`).

## Security model

- Server binds to the local network only; no cloud relay, no port
  forwarding required or suggested.
- Pairing requires a short-lived, single-use numeric code.
- After pairing, a session token is issued for reconnects — the raw
  pairing code is never reused or stored.
- Unknown/duplicate connections are rejected (only one phone at a time
  in this reference implementation).
- All commands are validated against an explicit allow-list
  (`protocol.SUPPORTED_ACTIONS`) before they're ever sent or executed —
  on both the Python and Kotlin sides.
- Heartbeats detect a dead connection; the laptop's core gesture-to-
  laptop-input pipeline keeps working even if the phone drops.

## Platform limitations

Being direct about what is and isn't actually possible:

- **Android**: scroll/swipe/back/home require the user to explicitly
  enable AirControl's Accessibility Service in Settings. This is
  Android's only sanctioned mechanism for one app to perform gestures
  system-wide (the same mechanism screen readers use) — there is no
  way around this, and AirControl doesn't try. The service cannot read
  screen content (`canRetrieveWindowContent="false"`) and does nothing
  unless the phone is actively paired to a running AirControl session.
- **CLICK / video play-pause**: Android has no permission-free way for
  a third-party app to know "is a video currently playing" or to tap
  an arbitrary on-screen element blindly and reliably. AirControl sends
  a standard `KEYCODE_MEDIA_PLAY_PAUSE` media-session event instead —
  the same signal a Bluetooth headset button sends — which virtually
  every video/audio app already supports. This is not a YouTube-
  specific or private-API hack.
- **iOS**: not implemented in this project. Apple does not expose an
  equivalent to Android's Accessibility gesture-dispatch API to
  third-party apps, so an iOS companion app could realistically only
  react to commands *while it is the active foreground app* (e.g. via
  its own in-app scroll view), not perform true system-wide gestures.
  Any iOS port should say this plainly to users rather than imply
  full-device control.
- **The phone must generally be unlocked with the AirControl app
  installed** (foreground or backgrounded with the Accessibility
  Service enabled) for gestures to take effect — this project does not
  attempt to wake, unlock, or otherwise bypass the phone's lock screen.

## Running the tests

```bash
python -m unittest discover tests -v
```

27 tests cover gesture classification (thumb up/down, pinch/click with
no double-fire, fist, hand-loss state reset), the WebSocket JSON
protocol (encode/decode, unsupported-action rejection), rate limiting,
and pairing code lifecycle (single-use, expiry, session tokens). They
run without a camera or a paired phone.
