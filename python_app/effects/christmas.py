from collections import deque
import math
import random
from typing import Deque, Dict, List, Sequence, Tuple

from core.base import BaseEffect
from effects import register_effect

RGBTuple = Tuple[float, float, float]

# Classic multi-color Christmas bulb sets (Red, Green, Blue, Yellow/Gold + festive variants)
CHRISTMAS_PALETTES: Dict[str, List[RGBTuple]] = {
    "Classic C9 (RGBY)": [
        (255.0, 0.0, 0.0),     # LED 1: Red
        (0.0, 255.0, 20.0),    # LED 2: Green
        (0.0, 80.0, 255.0),    # LED 3: Blue
        (255.0, 175.0, 0.0),   # LED 4: Yellow / Gold
    ],
    "Festive Spectrum": [
        (255.0, 0.0, 0.0),     # Red
        (0.0, 255.0, 20.0),    # Green
        (0.0, 80.0, 255.0),    # Blue
        (255.0, 175.0, 0.0),   # Yellow
        (190.0, 0.0, 255.0),   # Purple
    ],
    "Red & Green": [
        (255.0, 0.0, 0.0),     # Red
        (0.0, 255.0, 20.0),    # Green
        (255.0, 0.0, 0.0),     # Red
        (0.0, 255.0, 20.0),    # Green
    ],
    "Warm Holiday": [
        (255.0, 0.0, 0.0),     # Holly Red
        (255.0, 165.0, 0.0),   # Warm Gold
        (0.0, 235.0, 25.0),    # Pine Green
        (255.0, 200.0, 100.0), # Warm Fairy White
    ],
    "Candy Cane": [
        (255.0, 0.0, 10.0),    # Peppermint Red
        (255.0, 225.0, 185.0), # Crisp Warm White
        (255.0, 0.0, 10.0),    # Peppermint Red
        (255.0, 225.0, 185.0), # Crisp Warm White
    ],
}

# Five authentic 4-LED Christmas light controller modes (Combination Mode runs all)
CHRISTMAS_STYLES: Tuple[str, ...] = (
    "Steady On",
    "Chasing / Running",
    "Twinkle",
    "Alternate Flash",
    "Fade In / Fade Out",
)

CHRISTMAS_PALETTE_NAMES: Tuple[str, ...] = tuple(CHRISTMAS_PALETTES.keys())

STYLE_SMOOTHING: Dict[str, float] = {
    "Steady On": 0.65,
    "Chasing / Running": 0.26,
    "Twinkle": 0.16,
    "Alternate Flash": 0.22,
    "Fade In / Fade Out": 0.72,
}

SWITCH_INTERVAL_SECONDS = 5.0
STYLE_CROSSFADE_SECONDS = 0.45


class ChristmasLightsEffect(BaseEffect):
    """
    4-LED Christmas Light Controller (Combination Mode):
    Automatically cycles every 5s through Steady On, Chasing (1000->0100->0010->0001),
    Twinkle, Alternate Flash (1010->0101), and Fade In / Fade Out.
    """

    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self.t = 0.0
        self._cycle_elapsed = 0.0
        self._crossfade_elapsed = STYLE_CROSSFADE_SECONDS
        self._prev_frame = [0] * 12
        self._recent_styles: Deque[str] = deque(maxlen=2)
        self._recent_palettes: Deque[str] = deque(maxlen=2)
        self._active_style = CHRISTMAS_STYLES[0]
        self._active_palette = CHRISTMAS_PALETTE_NAMES[0]
        self._twinkle_phases = [-1.0, -1.0, -1.0, -1.0]
        self._next_twinkle_in = 0.05
        self._last_twinkle_z = -1
        self._pick_random_combo()

    @property
    def effect_name(self) -> str:
        return "Christmas Lights"

    @property
    def preferred_smoothing(self) -> float:
        base = STYLE_SMOOTHING.get(self._active_style, 0.50)
        if self._crossfade_elapsed < STYLE_CROSSFADE_SECONDS:
            return max(base, 0.55)
        return base

    @staticmethod
    def _pick_with_cooldown(pool: Sequence[str], recent: Deque[str]) -> str:
        """Pick an item from pool excluding the last 2 picks, then record it."""
        candidates = [item for item in pool if item not in recent] or list(pool)
        choice = random.choice(candidates)
        recent.append(choice)
        return choice

    def _reset_twinkle_states(self) -> None:
        self._twinkle_phases = [-1.0, -1.0, -1.0, -1.0]
        self._next_twinkle_in = 0.04
        self._last_twinkle_z = -1

    def _pick_random_combo(self) -> None:
        """Pick next program & palette independently with 2-turn cooldowns."""
        self._active_style = self._pick_with_cooldown(CHRISTMAS_STYLES, self._recent_styles)
        self._active_palette = self._pick_with_cooldown(
            CHRISTMAS_PALETTE_NAMES, self._recent_palettes
        )
        self._reset_twinkle_states()

    def start(self) -> bool:
        self._running = True
        self.t = 0.0
        self._cycle_elapsed = 0.0
        self._crossfade_elapsed = STYLE_CROSSFADE_SECONDS
        self._prev_frame = [0] * 12
        self._recent_styles.clear()
        self._recent_palettes.clear()
        self._pick_random_combo()
        return True

    def stop(self) -> None:
        self._running = False

    def update(self, dt: float) -> List[int]:
        safe_dt = max(0.0, dt)
        speed = max(1, min(100, int(self.config.get("speed", 35))))
        self._cycle_elapsed += safe_dt
        if self._cycle_elapsed >= SWITCH_INTERVAL_SECONDS:
            self._cycle_elapsed %= SWITCH_INTERVAL_SECONDS
            self._crossfade_elapsed = 0.0
            self._pick_random_combo()

        style = self._active_style
        palette = CHRISTMAS_PALETTES.get(
            self._active_palette, CHRISTMAS_PALETTES["Classic C9 (RGBY)"]
        )
        n = len(palette)
        speed_mult = 0.40 + (speed / 100.0) * 1.15
        self.t += safe_dt * speed_mult

        target = [0] * 12

        if style == "Steady On":
            # 1. All 4 LEDs stay ON steadily with distinct Christmas bulb colors
            for z in range(4):
                c = palette[z % n]
                target[z * 3] = int(c[0])
                target[z * 3 + 1] = int(c[1])
                target[z * 3 + 2] = int(c[2])

        elif style == "Chasing / Running":
            # 2. Classic 4-LED chase: 1000 -> 0100 -> 0010 -> 0001
            active_z = int(self.t * 2.5) % 4
            for z in range(4):
                if z == active_z:
                    c = palette[z % n]
                    target[z * 3] = int(c[0])
                    target[z * 3 + 1] = int(c[1])
                    target[z * 3 + 2] = int(c[2])

        elif style == "Twinkle":
            # 3. Crisp starlight twinkle: staggered 85ms peak glint + 435ms silky fade over warm 15% base
            step_dt = safe_dt * speed_mult
            self._next_twinkle_in -= step_dt
            if self._next_twinkle_in <= 0.0:
                idle_zones = [
                    z for z in range(4) if self._twinkle_phases[z] < 0.0 and z != self._last_twinkle_z
                ]
                pool = idle_zones or [z for z in range(4) if z != self._last_twinkle_z]
                chosen = random.choice(pool)
                self._twinkle_phases[chosen] = 0.0
                self._last_twinkle_z = chosen
                self._next_twinkle_in = random.uniform(0.22, 0.48)

            twinkle_duration = 0.52
            for z in range(4):
                c = palette[z % n]
                phase = self._twinkle_phases[z]
                if phase >= 0.0:
                    phase += step_dt / twinkle_duration
                    if phase >= 1.0:
                        self._twinkle_phases[z] = -1.0
                        env = 0.0
                    else:
                        self._twinkle_phases[z] = phase
                        if phase < 0.16:
                            env = math.sin((phase / 0.16) * (math.pi * 0.5))
                        else:
                            env = max(0.0, 1.0 - (phase - 0.16) / 0.84) ** 2.1
                else:
                    env = 0.0

                lvl = 0.15 + 0.85 * env
                glint = max(0.0, (env - 0.55) / 0.45) ** 1.4
                r = c[0] * lvl + 255.0 * (0.28 * glint)
                g = c[1] * lvl + 238.0 * (0.28 * glint)
                b = c[2] * lvl + 195.0 * (0.28 * glint)
                target[z * 3] = int(max(0, min(255, r)))
                target[z * 3 + 1] = int(max(0, min(255, g)))
                target[z * 3 + 2] = int(max(0, min(255, b)))

        elif style == "Alternate Flash":
            # 4. Odd and even LEDs alternate: 1010 -> 0101 -> 1010
            step = int(self.t * 1.65)
            even_on = (step % 2) == 0
            for z in range(4):
                active = even_on if (z % 2 == 0) else (not even_on)
                if active:
                    c = palette[z % n]
                    target[z * 3] = int(c[0])
                    target[z * 3 + 1] = int(c[1])
                    target[z * 3 + 2] = int(c[2])

        else:  # Fade In / Fade Out
            # 5. Smooth unison brightness breathe; shifts palette color cleanly at dim troughs
            phase = (self.t * 0.45) % 1.0
            cycle = int((self.t * 0.45) // 1.0)
            glow = 0.06 + 0.94 * (0.5 - 0.5 * math.cos(phase * 2.0 * math.pi))
            for z in range(4):
                c = palette[(z + cycle) % n]
                target[z * 3] = int(max(0, min(255, c[0] * glow)))
                target[z * 3 + 1] = int(max(0, min(255, c[1] * glow)))
                target[z * 3 + 2] = int(max(0, min(255, c[2] * glow)))

        # Smooth transition across the first 0.45s after each 5s program switch
        if self._crossfade_elapsed < STYLE_CROSSFADE_SECONDS:
            self._crossfade_elapsed = min(
                STYLE_CROSSFADE_SECONDS, self._crossfade_elapsed + safe_dt
            )
            progress = self._crossfade_elapsed / STYLE_CROSSFADE_SECONDS
            blend = (1.0 - math.cos(progress * math.pi)) * 0.5
            for i in range(12):
                target[i] = int(
                    max(0, min(255, self._prev_frame[i] * (1.0 - blend) + target[i] * blend))
                )

        self._prev_frame = target[:]
        return target


register_effect("Christmas Lights", ChristmasLightsEffect)
