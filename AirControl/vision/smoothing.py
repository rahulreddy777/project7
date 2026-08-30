"""
vision/smoothing.py
=====================
Exponential Moving Average (EMA) smoothing for hand landmarks.
Raw MediaPipe landmarks jitter frame to frame; smoothing them
before gesture classification makes detection far more stable
without adding perceptible input lag (alpha is tunable).
"""

from typing import Dict, List, Optional, Tuple

from config import CONFIG


class LandmarkSmoother:
    """
    Keeps one EMA state per tracked hand (keyed by handedness label,
    since we generally care about "the left hand" / "the right hand"
    rather than a persistent per-hand ID).
    """

    def __init__(self, alpha: Optional[float] = None):
        self.alpha = alpha if alpha is not None else CONFIG.gesture.landmark_smoothing_alpha
        self._state: Dict[str, List[Tuple[float, float, float]]] = {}

    def smooth(self, key: str, points: List[Tuple[float, float, float]]) -> List[Tuple[float, float, float]]:
        prev = self._state.get(key)
        if prev is None or len(prev) != len(points):
            self._state[key] = list(points)
            return points

        a = self.alpha
        smoothed = [
            (
                a * nx + (1 - a) * px,
                a * ny + (1 - a) * py,
                a * nz + (1 - a) * pz,
            )
            for (nx, ny, nz), (px, py, pz) in zip(points, prev)
        ]
        self._state[key] = smoothed
        return smoothed

    def reset(self, key: Optional[str] = None):
        if key is None:
            self._state.clear()
        else:
            self._state.pop(key, None)
