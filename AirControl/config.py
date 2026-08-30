"""
AirControl — Global Configuration
==================================
Central place for every tunable constant used across the project.
Edit these values instead of hunting through the codebase.
"""

from dataclasses import dataclass, field
from enum import Enum


class Mode(str, Enum):
    LAPTOP = "LAPTOP"
    MOBILE = "MOBILE"
    BOTH = "BOTH"


class Destination(str, Enum):
    LAPTOP = "laptop"
    MOBILE = "mobile"
    BOTH = "both"


@dataclass
class CameraConfig:
    device_index: int = 0
    width: int = 1280
    height: int = 720
    fps_target: int = 30
    mirror: bool = True


@dataclass
class MouseConfig:
    enable_cursor_tracking: bool = True
    active_margin_x: float = 0.10
    active_margin_y: float = 0.10
    smoothing_factor: float = 0.45  # EMA factor: 0.0 (very smooth) to 1.0 (raw)


@dataclass
class MediaPipeConfig:
    max_num_hands: int = 2
    min_detection_confidence: float = 0.7
    min_tracking_confidence: float = 0.6
    model_complexity: int = 1  # 0=lite/fast, 1=full/accurate


@dataclass
class GestureConfig:
    # Pinch (thumb tip <-> index tip) distance is normalized to the
    # hand's own size (wrist->middle_mcp) so it works at any distance
    # from the camera.
    pinch_threshold: float = 0.35
    pinch_release_threshold: float = 0.45  # hysteresis to avoid flicker

    # Thumb up/down is judged by thumb-tip vs thumb-mcp vertical offset
    # relative to hand size, plus "other fingers curled" check.
    thumb_vertical_threshold: float = 0.15

    # Swipe: horizontal wrist displacement over a short time window.
    swipe_min_velocity: float = 0.55      # normalized units / second
    swipe_window_seconds: float = 0.35

    # Fist (BACK gesture): all fingertips folded near the palm.
    fist_curl_threshold: float = 0.55

    # HOME gesture requires an open palm held still for a dwell time
    # to prevent accidental activation.
    home_dwell_seconds: float = 1.2
    home_dwell_max_movement: float = 0.03

    # Temporal smoothing / debouncing
    landmark_smoothing_alpha: float = 0.4       # EMA smoothing factor
    gesture_debounce_seconds: float = 0.25      # min gap between same discrete gesture
    gesture_confirm_frames: int = 3             # frames a gesture must persist to "fire"


@dataclass
class ScrollConfig:
    laptop_scroll_step: int = 3          # OS scroll "clicks" per tick
    laptop_scroll_interval: float = 0.08  # seconds between repeated scroll ticks while held
    mobile_scroll_interval: float = 0.12  # seconds between SCROLL_UP/DOWN commands while held


@dataclass
class NetworkConfig:
    host: str = "0.0.0.0"          # bind address for the WS server
    port: int = 8765
    heartbeat_interval: float = 5.0
    heartbeat_timeout: float = 15.0
    pairing_code_length: int = 6
    pairing_token_ttl_seconds: int = 300     # short-lived token, must re-pair after this
    max_commands_per_second: float = 20.0    # global rate limit safety valve
    reconnect_backoff_seconds: float = 2.0


@dataclass
class AppConfig:
    mode: Mode = Mode.BOTH
    default_destination: Destination = Destination.LAPTOP
    camera: CameraConfig = field(default_factory=CameraConfig)
    mouse: MouseConfig = field(default_factory=MouseConfig)
    mediapipe: MediaPipeConfig = field(default_factory=MediaPipeConfig)
    gesture: GestureConfig = field(default_factory=GestureConfig)
    scroll: ScrollConfig = field(default_factory=ScrollConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    show_overlay: bool = True
    enable_virtual_keyboard: bool = True


CONFIG = AppConfig()
