# AirControl — Android Companion App

Kotlin companion app for the AirControl laptop gesture-control project.
Connects to the laptop's WebSocket server over local Wi-Fi, authenticates
with a short-lived pairing code, and turns incoming commands into real
phone actions.

## Modules
- `net/Protocol.kt` — mirrors `AirControl/mobile/protocol.py` exactly.
- `net/AirControlClient.kt` — WebSocket client: connect, auth, heartbeat,
  auto-reconnect with backoff.
- `service/AirControlAccessibilityService.kt` — dispatches system-wide
  scroll/swipe/back/home gestures. Requires the user to enable it in
  Settings > Accessibility; never enabled automatically.
- `ui/PermissionsExplainer.kt` — plain-language dialog shown before
  deep-linking to the Accessibility settings screen.
- `MainActivity.kt` — connection UI, QR pairing, command dispatch
  (including CLICK/PLAY_PAUSE/VOLUME, which don't need the accessibility
  service).

## Build
Open this folder in Android Studio (Hedgehog or newer), let Gradle sync,
run on a device on the same Wi-Fi network as the laptop. Min SDK 26.

## Permissions requested
- `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE` — to reach the
  laptop's WebSocket server on the LAN. No mobile data or external
  servers are used.
- `CAMERA` (optional) — only to scan the pairing QR code. You can decline
  it and enter the IP/port/code manually instead.
- Accessibility Service — opt-in via Settings, required for system-wide
  scroll/swipe/back/home. See the in-app explainer before it's requested.

No location, storage, contacts, SMS, or microphone permissions are used.
