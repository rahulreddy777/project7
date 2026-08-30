"""
vision/gesture_engine.py
==========================
Turns smoothed hand landmarks into discrete, debounced gesture events:

    THUMB_UP, THUMB_DOWN, PINCH_START, PINCH_HOLD, PINCH_RELEASE,
    SWIPE_LEFT, SWIPE_RIGHT, FIST (BACK), OPEN_PALM_HOLD (HOME)

Design notes
------------
* All distances are normalized by hand size (wrist -> middle_mcp)
  so gestures work whether the hand is close to or far from the
  camera.
* Every discrete gesture goes through:
    raw classification -> N-frame confirmation -> debounce timer
  before it is emitted, which is what makes detection feel accurate
  instead of flickery.
* This module has ZERO knowledge of what a gesture *does* — it only
  emits GestureEvent objects. gesture_router.py decides the action.
"""

import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from config import CONFIG
from vision.hand_tracker import HandLandmarks, HandTracker


@dataclass
class GestureEvent:
    name: str                 # e.g. "THUMB_UP", "PINCH_START"
    hand: str                 # "Left" / "Right"
    confidence: float
    timestamp: float = field(default_factory=time.time)
    meta: dict = field(default_factory=dict)


def _dist(p1: Tuple[float, float, float], p2: Tuple[float, float, float]) -> float:
    return math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)


class _HandState:
    """Per-hand rolling state used for temporal gestures (swipe, dwell, pinch)."""

    def __init__(self):
        self.wrist_history: Deque[Tuple[float, float, float]] = deque(maxlen=30)
        self.pinching = False
        self.last_fire_time: Dict[str, float] = {}
        # Per-gesture-name confirm counters (NOT shared across gesture
        # types) — e.g. THUMB_DOWN and FIST must each track their own
        # consecutive-frame count, or classifying a different gesture
        # on one frame would reset an unrelated gesture's progress.
        self.pending_counts: Dict[str, int] = {}
        self.palm_still_since: Optional[float] = None
        self.palm_anchor: Optional[Tuple[float, float]] = None


class GestureEngine:
    def __init__(self):
        self._states: Dict[str, _HandState] = {}
        self.cfg = CONFIG.gesture

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def update(self, hands: List[HandLandmarks], now: Optional[float] = None) -> List[GestureEvent]:
        """Feed one frame's worth of (smoothed) hands, get back any
        gesture events that fired this frame."""
        now = now if now is not None else time.time()
        events: List[GestureEvent] = []
        seen_hands = set()

        for hand in hands:
            seen_hands.add(hand.handedness)
            state = self._states.setdefault(hand.handedness, _HandState())
            events.extend(self._process_hand(hand, state, now))

        # Drop state for hands no longer visible so a re-entering hand
        # starts fresh (avoids stale pinch/palm state).
        for label in list(self._states.keys()):
            if label not in seen_hands:
                del self._states[label]

        return events

    # ------------------------------------------------------------------ #
    # Internal — per-hand classification
    # ------------------------------------------------------------------ #

    def _process_hand(self, hand: HandLandmarks, state: _HandState, now: float) -> List[GestureEvent]:
        pts = hand.points
        events: List[GestureEvent] = []

        hand_size = _dist(pts[HandTracker.WRIST], pts[HandTracker.MIDDLE_MCP]) or 1e-6
        state.wrist_history.append(pts[HandTracker.WRIST])

        seen_this_frame = set()

        # --- Thumb up / down -------------------------------------------------
        thumb_gesture = self._classify_thumb(pts, hand_size)
        if thumb_gesture:
            seen_this_frame.add(thumb_gesture)
            ev = self._confirm_and_debounce(thumb_gesture, hand, state, now)
            if ev:
                events.append(ev)

        # --- Pinch (click) -----------------------------------------------------
        pinch_events = self._classify_pinch(pts, hand_size, hand, state, now)
        events.extend(pinch_events)

        # --- Fist (BACK) ---------------------------------------------------------
        # A fist and a pinch can briefly overlap geometrically; only
        # treat it as FIST if we're not mid-pinch, so a closing hand
        # doesn't fire both.
        if self._is_fist(pts, hand_size) and not state.pinching:
            seen_this_frame.add("FIST")
            ev = self._confirm_and_debounce("FIST", hand, state, now)
            if ev:
                events.append(ev)

        self._decay_unseen_confirms(state, seen_this_frame)

        # --- Open palm dwell (HOME) ---------------------------------------------
        home_event = self._classify_home_dwell(pts, hand_size, hand, state, now)
        if home_event:
            events.append(home_event)

        # --- Swipe (based on wrist velocity) -------------------------------------
        swipe_event = self._classify_swipe(state, hand, now)
        if swipe_event:
            events.append(swipe_event)

        return events

    def _classify_thumb(self, pts, hand_size: float) -> Optional[str]:
        """THUMB_UP / THUMB_DOWN: thumb extended vertically away from the
        palm while the other four fingers are curled (i.e. not an open
        palm / not a fist)."""
        other_tips = [HandTracker.INDEX_TIP, HandTracker.MIDDLE_TIP,
                      HandTracker.RING_TIP, HandTracker.PINKY_TIP]
        other_mcps = [HandTracker.INDEX_MCP, HandTracker.MIDDLE_MCP,
                      HandTracker.RING_MCP, HandTracker.PINKY_MCP]

        curled = all(
            _dist(pts[tip], pts[HandTracker.WRIST]) < _dist(pts[mcp], pts[HandTracker.WRIST]) * 1.15
            for tip, mcp in zip(other_tips, other_mcps)
        )
        if not curled:
            return None

        thumb_tip = pts[HandTracker.THUMB_TIP]
        thumb_mcp = pts[HandTracker.THUMB_MCP]
        vertical_offset = (thumb_mcp[1] - thumb_tip[1]) / hand_size  # image y grows downward

        if vertical_offset > self.cfg.thumb_vertical_threshold:
            return "THUMB_UP"
        if vertical_offset < -self.cfg.thumb_vertical_threshold:
            return "THUMB_DOWN"
        return None

    def _classify_pinch(self, pts, hand_size: float, hand: HandLandmarks,
                         state: _HandState, now: float) -> List[GestureEvent]:
        events: List[GestureEvent] = []
        distance = _dist(pts[HandTracker.THUMB_TIP], pts[HandTracker.INDEX_TIP]) / hand_size

        if not state.pinching and distance < self.cfg.pinch_threshold:
            state.pinching = True
            events.append(GestureEvent("PINCH_START", hand.handedness, hand.score, now))
        elif state.pinching and distance < self.cfg.pinch_threshold:
            events.append(GestureEvent("PINCH_HOLD", hand.handedness, hand.score, now))
        elif state.pinching and distance > self.cfg.pinch_release_threshold:
            state.pinching = False
            events.append(GestureEvent("PINCH_RELEASE", hand.handedness, hand.score, now))

        return events

    def _is_fist(self, pts, hand_size: float) -> bool:
        tips = [HandTracker.THUMB_TIP, HandTracker.INDEX_TIP, HandTracker.MIDDLE_TIP,
                HandTracker.RING_TIP, HandTracker.PINKY_TIP]
        avg_dist = sum(_dist(pts[t], pts[HandTracker.WRIST]) for t in tips) / len(tips)
        return (avg_dist / hand_size) < self.cfg.fist_curl_threshold

    def _classify_home_dwell(self, pts, hand_size: float, hand: HandLandmarks,
                              state: _HandState, now: float) -> Optional[GestureEvent]:
        """Open palm (all fingers extended) held nearly still for a
        deliberate dwell period. Prevents accidental HOME triggers."""
        tips = [HandTracker.INDEX_TIP, HandTracker.MIDDLE_TIP,
                HandTracker.RING_TIP, HandTracker.PINKY_TIP]
        mcps = [HandTracker.INDEX_MCP, HandTracker.MIDDLE_MCP,
                HandTracker.RING_MCP, HandTracker.PINKY_MCP]
        open_palm = all(
            _dist(pts[t], pts[HandTracker.WRIST]) > _dist(pts[m], pts[HandTracker.WRIST]) * 1.4
            for t, m in zip(tips, mcps)
        )

        palm_center = pts[HandTracker.MIDDLE_MCP]
        if not open_palm:
            state.palm_still_since = None
            state.palm_anchor = None
            return None

        if state.palm_anchor is None:
            state.palm_anchor = (palm_center[0], palm_center[1])
            state.palm_still_since = now
            return None

        moved = math.sqrt(
            (palm_center[0] - state.palm_anchor[0]) ** 2 +
            (palm_center[1] - state.palm_anchor[1]) ** 2
        )
        if moved > self.cfg.home_dwell_max_movement:
            # Hand drifted too much — restart the dwell timer.
            state.palm_anchor = (palm_center[0], palm_center[1])
            state.palm_still_since = now
            return None

        elapsed = now - (state.palm_still_since or now)
        if elapsed >= self.cfg.home_dwell_seconds:
            last = state.last_fire_time.get("HOME", 0)
            if now - last >= self.cfg.gesture_debounce_seconds:
                state.last_fire_time["HOME"] = now
                state.palm_still_since = now  # reset so it doesn't repeat-fire every frame
                return GestureEvent("HOME_DWELL", hand.handedness, hand.score, now)
        return None

    def _classify_swipe(self, state: _HandState, hand: HandLandmarks, now: float) -> Optional[GestureEvent]:
        history = state.wrist_history
        if len(history) < 2:
            return None

        window = self.cfg.swipe_window_seconds
        # Use timestamps implicitly via frame count is imprecise; approximate
        # using stored recent points over the maxlen buffer (assume ~30fps).
        recent = list(history)[-8:]
        if len(recent) < 4:
            return None

        dx = recent[-1][0] - recent[0][0]
        dt = max(len(recent) / 30.0, 1e-3)  # approx seconds for this many frames
        velocity = dx / dt

        last = state.last_fire_time.get("SWIPE", 0)
        if now - last < self.cfg.gesture_debounce_seconds * 2:
            return None

        if velocity > self.cfg.swipe_min_velocity:
            state.last_fire_time["SWIPE"] = now
            state.wrist_history.clear()
            return GestureEvent("SWIPE_RIGHT", hand.handedness, hand.score, now)
        if velocity < -self.cfg.swipe_min_velocity:
            state.last_fire_time["SWIPE"] = now
            state.wrist_history.clear()
            return GestureEvent("SWIPE_LEFT", hand.handedness, hand.score, now)
        return None

    def _confirm_and_debounce(self, gesture_name: str, hand: HandLandmarks,
                               state: _HandState, now: float) -> Optional[GestureEvent]:
        """Require THIS gesture to be reclassified for N consecutive
        frames (confirm), then enforce a minimum gap between repeated
        firings (debounce). This is what keeps THUMB_UP/DOWN/FIST from
        flickering on noisy frames.

        Each gesture name keeps its own independent counter in
        `state.pending_counts` — callers are responsible for calling
        `_decay_unseen_confirms` with the set of gestures that WERE
        classified this frame so counters for gestures that vanished
        reset to zero instead of lingering."""
        count = state.pending_counts.get(gesture_name, 0) + 1
        state.pending_counts[gesture_name] = count

        if count < self.cfg.gesture_confirm_frames:
            return None

        last = state.last_fire_time.get(gesture_name, 0)
        if now - last < self.cfg.gesture_debounce_seconds:
            return None

        state.last_fire_time[gesture_name] = now
        return GestureEvent(gesture_name, hand.handedness, hand.score, now)

    @staticmethod
    def _decay_unseen_confirms(state: "_HandState", seen_this_frame: set):
        """Reset the confirm counter for any debounced gesture that
        was NOT classified this frame, so a gesture must be held
        continuously (not just intermittently) to fire."""
        for name in list(state.pending_counts.keys()):
            if name not in seen_this_frame:
                state.pending_counts[name] = 0
