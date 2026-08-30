"""
vision/hand_tracker.py
=======================
Wrapper around MediaPipe Tasks HandLandmarker. Turns raw webcam frames into
per-hand landmark data (21 points per hand, normalized 0..1 plus
handedness label). This module knows nothing about gestures — it
only tracks.
"""

import logging
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from config import CONFIG

logger = logging.getLogger("aircontrol.hand_tracker")

MODEL_DOWNLOAD_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)

# Standard MediaPipe 21 hand landmark connections
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),        # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),        # Index
    (5, 9), (9, 10), (10, 11), (11, 12),   # Middle
    (9, 13), (13, 14), (14, 15), (15, 16), # Ring
    (13, 17), (17, 18), (18, 19), (19, 20),# Pinky
    (0, 17)                                # Palm base
]


@dataclass
class HandLandmarks:
    """21 normalized landmarks for a single detected hand."""
    points: List[tuple]          # [(x, y, z), ...] len == 21, normalized 0..1
    handedness: str              # "Left" or "Right"
    score: float                 # detection confidence


class HandTracker:
    """
    Wraps MediaPipe HandLandmarker and exposes a simple process(frame)
    -> List[HandLandmarks] interface.
    """

    # Landmark index constants (MediaPipe Hands topology)
    WRIST = 0
    THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
    INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
    MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
    RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
    PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

    def __init__(self, model_path: Optional[str] = None):
        mp_cfg = CONFIG.mediapipe
        resolved_model_path = self._ensure_model(model_path)

        base_options = python.BaseOptions(model_asset_path=str(resolved_model_path))
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            num_hands=mp_cfg.max_num_hands,
            min_hand_detection_confidence=mp_cfg.min_detection_confidence,
            min_hand_presence_confidence=mp_cfg.min_tracking_confidence,
            min_tracking_confidence=mp_cfg.min_tracking_confidence,
            running_mode=vision.RunningMode.IMAGE,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)

    @staticmethod
    def _ensure_model(model_path: Optional[str] = None) -> Path:
        if model_path and os.path.exists(model_path):
            return Path(model_path)

        # Look in project models directory or alongside hand_tracker
        models_dir = Path(__file__).resolve().parent.parent / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        target = models_dir / "hand_landmarker.task"

        if not target.exists() or target.stat().st_size == 0:
            logger.info("Downloading hand_landmarker model to %s...", target)
            urllib.request.urlretrieve(MODEL_DOWNLOAD_URL, str(target))
            logger.info("Model download complete.")

        return target

    def process(self, frame_bgr) -> List[HandLandmarks]:
        """Run detection on a BGR frame and return hands found."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect(mp_image)

        hands: List[HandLandmarks] = []
        if not result or not result.hand_landmarks:
            return hands

        for i, landmarks in enumerate(result.hand_landmarks):
            points = [(lm.x, lm.y, lm.z) for lm in landmarks]
            label = "Right"
            score = 0.0
            if i < len(result.handedness) and result.handedness[i]:
                category = result.handedness[i][0]
                label = getattr(category, "category_name", None) or getattr(category, "display_name", "Right")
                score = getattr(category, "score", 0.0)
            hands.append(HandLandmarks(points=points, handedness=label, score=score))

        return hands

    def draw(self, frame_bgr, hands: List[HandLandmarks]):
        """Draw hand landmarks and skeleton connections onto frame."""
        h, w = frame_bgr.shape[:2]
        for hand in hands:
            coords = [(int(pt[0] * w), int(pt[1] * h)) for pt in hand.points]
            for start, end in HAND_CONNECTIONS:
                if start < len(coords) and end < len(coords):
                    cv2.line(frame_bgr, coords[start], coords[end], (200, 200, 200), 2)
            for x, y in coords:
                cv2.circle(frame_bgr, (x, y), 4, (0, 255, 128), -1)

    def close(self):
        if hasattr(self, "_landmarker") and self._landmarker:
            self._landmarker.close()
