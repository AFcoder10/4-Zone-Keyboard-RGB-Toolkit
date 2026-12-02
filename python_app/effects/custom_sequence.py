from typing import List, Dict, Any
from core.base import BaseEffect
from effects import register_effect


class CustomSequenceEffect(BaseEffect):
    """
    Renders custom keyframe animations as a seamless circular sequence.

    The frame list is treated as a ring: after the last frame comes the first
    frame again, using the last frame's transition style ("smooth" or "quick")
    to decide whether the loop wraps smoothly or cuts instantaneously.

    Each frame has:
      - zones: 4 RGB colors
      - hold_ms: single duration (ms) for this frame
      - transition_style: "smooth" (blend into next frame over hold_ms)
                          or "quick" (stay solid for hold_ms, then cut)
    """
    preferred_smoothing = 0.0  # No EMA smoothing - we handle our own transitions
    preferred_fps = 60         # 60 Hz for fluid fade transitions & loop wrap

    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self._frames: List[Dict[str, Any]] = []
        self._frame_idx = 0
        self._phase_elapsed = 0.0
        if config:
            self._frames = list(config.get("frames", []))

    @property
    def effect_name(self) -> str:
        return "Custom Sequence"

    def update_config(self, new_config: Dict[str, Any]):
        """Hot-reload frames without resetting playback position unless out of range."""
        with self._lock:
            if isinstance(new_config, dict):
                self.config.update(new_config)
                if "frames" in new_config:
                    self._frames = list(new_config["frames"])
                    if not self._frames or self._frame_idx >= len(self._frames):
                        self._frame_idx = 0
                        self._phase_elapsed = 0.0

    def start(self) -> bool:
        with self._lock:
            self._running = True
            self._frame_idx = 0
            self._phase_elapsed = 0.0
        return True

    def stop(self) -> None:
        with self._lock:
            self._running = False

    def _lerp(self, c1: List[int], c2: List[int], t: float) -> List[int]:
        t = max(0.0, min(1.0, t))
        return [
            max(0, min(255, int(round(c1[0] + (c2[0] - c1[0]) * t)))),
            max(0, min(255, int(round(c1[1] + (c2[1] - c1[1]) * t)))),
            max(0, min(255, int(round(c1[2] + (c2[2] - c1[2]) * t)))),
        ]

    def _get_frame(self, idx: int) -> Dict[str, Any]:
        """Get frame by index, wrapping around circularly."""
        n = len(self._frames)
        if n == 0:
            return {"zones": [[0, 0, 0] for _ in range(4)], "hold_ms": 600, "transition_style": "smooth"}
        return self._frames[idx % n]

    def _frame_sec(self, frame: Dict) -> float:
        """Single duration in seconds for this frame."""
        raw_ms = frame.get("hold_ms", 600)
        try:
            ms = float(raw_ms) if raw_ms is not None else 600.0
        except (TypeError, ValueError):
            ms = 600.0
        if ms <= 0:
            # Backward compatibility if a legacy JSON relied on transition_ms
            try:
                ms = float(frame.get("transition_ms", 600))
            except (TypeError, ValueError):
                ms = 600.0
        return max(0.05, ms / 1000.0)

    def _is_smooth(self, frame: Dict) -> bool:
        return str(frame.get("transition_style", "smooth")).lower() != "quick"

    @staticmethod
    def _normalize_zone(zc: Any) -> List[int]:
        if not isinstance(zc, (list, tuple)):
            return [0, 0, 0]
        vals = [int(max(0, min(255, v))) for v in list(zc[:3])]
        while len(vals) < 3:
            vals.append(0)
        return vals

    def update(self, dt: float) -> List[int]:
        with self._lock:
            n = len(self._frames)
            if n == 0:
                return [0] * 12

            if self._frame_idx >= n or self._frame_idx < 0:
                self._frame_idx = 0
                self._phase_elapsed = 0.0

            # Speed scaling centered cleanly at 50% -> 1.0x real-time
            speed_val = float(self.config.get("speed", 50))
            speed_mult = max(0.1, min(4.0, speed_val / 50.0))
            effective_dt = min(max(0.0, float(dt)), 0.25) * speed_mult

            self._phase_elapsed += effective_dt

            # Fast modulo fold if elapsed exceeds full loop (e.g. after hold_ms reduction)
            total_sec = sum(self._frame_sec(f) for f in self._frames)
            if total_sec > 0.0 and self._phase_elapsed >= total_sec:
                self._phase_elapsed %= total_sec

            # Advance across frame boundaries while preserving exact sub-frame remainder
            for _ in range(n + 2):
                curr = self._get_frame(self._frame_idx)
                dur = self._frame_sec(curr)
                if self._phase_elapsed < dur:
                    break
                self._phase_elapsed -= dur
                self._frame_idx = (self._frame_idx + 1) % n

            curr = self._get_frame(self._frame_idx)
            next_idx = (self._frame_idx + 1) % n
            nxt = self._get_frame(next_idx)
            dur = self._frame_sec(curr)

            curr_zones = curr.get("zones", [[0, 0, 0] for _ in range(4)])
            next_zones = nxt.get("zones", [[0, 0, 0] for _ in range(4)])

            colors: List[int] = []
            if self._is_smooth(curr) and n > 1:
                t = max(0.0, min(1.0, self._phase_elapsed / dur)) if dur > 0 else 1.0
                for z in range(4):
                    c1 = self._normalize_zone(curr_zones[z] if z < len(curr_zones) else [0, 0, 0])
                    c2 = self._normalize_zone(next_zones[z] if z < len(next_zones) else [0, 0, 0])
                    colors.extend(self._lerp(c1, c2, t))
            else:
                # Quick (or single-frame): hold solid for hold_ms, then cut at boundary
                for z in range(4):
                    c1 = self._normalize_zone(curr_zones[z] if z < len(curr_zones) else [0, 0, 0])
                    colors.extend(c1)

            return colors


register_effect("Custom Sequence", CustomSequenceEffect)
