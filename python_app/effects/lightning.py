import math
import random
from typing import Dict, List
from core.base import BaseEffect


def _smooth_bell(u: float) -> float:
    """Raised cosine pulse 0 -> 1 -> 0 across u in [0, 1]."""
    u = max(0.0, min(1.0, u))
    return 0.5 * (1.0 - math.cos(2.0 * math.pi * u))


class LightningEffect(BaseEffect):
    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self.t = 0.0
        self.active_events: List[Dict] = []
        self.next_strike_time = 0.25
        # Smooth EMA blends rapid arcs without harsh strobe jumps
        self.preferred_smoothing = 0.62
        self.update_config(self.config)

    @property
    def effect_name(self) -> str:
        return "Lightning"

    def start(self) -> bool:
        self._running = True
        self.t = 0.0
        self.active_events = []
        self.next_strike_time = 0.25
        return True

    def stop(self) -> None:
        self._running = False

    def _build_strike_event(self, storm_factor: float) -> Dict:
        sheet_prob = max(0.35, 0.68 - 0.25 * storm_factor)

        if random.random() < sheet_prob:
            center = random.uniform(0.25, 2.75)
            spread = random.uniform(1.3, 2.3)
            peak = random.uniform(0.28, 0.56)
            dur = random.uniform(0.45, 0.90)
            pulses = random.choice([1, 2, 2])
            return {
                "kind": "sheet",
                "center": center,
                "spread": spread,
                "peak": peak,
                "start": self.t,
                "duration": dur,
                "pulses": pulses,
            }

        primary = random.randrange(4)
        travel = random.random() < (0.30 + 0.25 * storm_factor)
        hop_dir = 1 if primary <= 1 else -1
        secondary = primary + hop_dir if (travel and 0 <= primary + hop_dir < 4) else primary
        peak = random.uniform(0.75, 0.96)
        duration = random.uniform(0.55, 1.05)
        ripple_count = random.choice([1, 2, 2])
        return {
            "kind": "bolt",
            "primary": primary,
            "secondary": secondary,
            "peak": peak,
            "start": self.t,
            "duration": duration,
            "ripples": ripple_count,
        }

    def _eval_sheet_envelope(self, ev: Dict) -> float:
        age = self.t - ev["start"]
        dur = ev["duration"]
        if age < 0.0 or age >= dur:
            return 0.0
        u = age / dur
        if u < 0.22:
            env = math.sin((u / 0.22) * (math.pi * 0.5))
        else:
            tail = (1.0 - (u - 0.22) / 0.78) ** 1.8
            ripple = (
                0.78 + 0.22 * math.cos(u * math.pi * 3.0)
                if ev["pulses"] > 1
                else 1.0
            )
            env = tail * ripple
        return ev["peak"] * env

    def _eval_bolt_envelope(self, ev: Dict) -> float:
        age = self.t - ev["start"]
        dur = ev["duration"]
        if age < 0.0 or age >= dur:
            return 0.0
        u = age / dur
        # Soft 110-160ms rise into main swell (avoids single-frame harsh snap)
        rise_end = 0.20
        if u < rise_end:
            env = 0.5 * (1.0 - math.cos((u / rise_end) * math.pi))
        else:
            decay = max(0.0, 1.0 - (u - rise_end) / (1.0 - rise_end))
            base = decay ** 1.85
            ripple = (
                0.76 + 0.24 * _smooth_bell((u - rise_end) * 2.2)
                if ev["ripples"] > 1
                else 1.0
            )
            env = base * ripple
        return ev["peak"] * env

    def update(self, dt: float) -> List[int]:
        self.t += dt

        speed_factor = max(0.15, self.config.get("speed", 50) / 100.0)
        storm_factor = max(0.05, self.config.get("storm_intensity", 50) / 100.0)

        # Per-zone scalar intensity in fixed pure white [255, 255, 255]
        zone_levels = [0.0] * 4
        for z in range(4):
            drift = (
                0.55
                + 0.28 * math.sin(self.t * 0.55 + z * 0.60)
                + 0.17 * math.cos(self.t * 0.32 - z * 0.40)
            )
            zone_levels[z] = 0.025 + 0.035 * storm_factor * drift

        if self.t >= self.next_strike_time:
            self.active_events.append(self._build_strike_event(storm_factor))
            base_gap = max(0.45, (2.7 - 1.85 * speed_factor) * (1.28 - 0.65 * storm_factor))
            if random.random() < (0.18 + 0.18 * storm_factor):
                gap = random.uniform(0.32, 0.65)
            else:
                gap = random.uniform(base_gap * 0.65, base_gap * 1.45)
            self.next_strike_time = self.t + gap

        kept_events: List[Dict] = []
        for ev in self.active_events:
            age = self.t - ev["start"]
            if age >= ev["duration"]:
                continue
            kept_events.append(ev)

            if ev["kind"] == "sheet":
                env = self._eval_sheet_envelope(ev)
                if env <= 0.002:
                    continue
                for z in range(4):
                    dist = abs(z - ev["center"])
                    falloff = math.exp(-(dist * dist) / (2.0 * ev["spread"] * ev["spread"]))
                    zone_levels[z] = max(zone_levels[z], env * falloff)
            else:
                env = self._eval_bolt_envelope(ev)
                if env <= 0.002:
                    continue
                u = age / ev["duration"]
                focus = ev["primary"] + (ev["secondary"] - ev["primary"]) * min(1.0, u * 2.5)
                for z in range(4):
                    dist = abs(z - focus)
                    falloff = math.exp(-(dist * dist) / (2.0 * 0.95 * 0.95))
                    zone_levels[z] = max(zone_levels[z], env * falloff)

        self.active_events = kept_events
        target: List[int] = []
        for level in zone_levels:
            val = int(max(0, min(255, round(level * 255.0))))
            target.extend((val, val, val))
        return target


from effects import register_effect  # noqa: E402

register_effect("Lightning", LightningEffect)
