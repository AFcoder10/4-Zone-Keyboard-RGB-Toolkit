import colorsys
import math
from typing import Dict, List, Tuple
from core.base import BaseEffect


def _sample_cyclic_palette(
    palette: List[Tuple[float, float, float]], u: float
) -> Tuple[float, float, float]:
    """Cosine-eased cyclic interpolation across palette stops at phase u in [0, 1)."""
    n = len(palette)
    if n == 0:
        return (255.0, 255.0, 255.0)
    if n == 1:
        return palette[0]
    pos = (u % 1.0) * n
    idx0 = int(pos) % n
    idx1 = (idx0 + 1) % n
    t = pos - int(pos)
    blend = (1.0 - math.cos(t * math.pi)) * 0.5
    c0, c1 = palette[idx0], palette[idx1]
    return (
        c0[0] + (c1[0] - c0[0]) * blend,
        c0[1] + (c1[1] - c0[1]) * blend,
        c0[2] + (c1[2] - c0[2]) * blend,
    )


class SmoothWaveEffect(BaseEffect):
    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self.t = 0.0
        self.update_config(self.config)

    @property
    def effect_name(self) -> str:
        return "Smooth Wave"

    @property
    def preferred_smoothing(self) -> float:
        # Balanced EMA at 30 FPS: smooth across hardware zones without muddying colors or flickering white
        return 0.74 if self.config.get("wave_fill", False) else 0.72

    def start(self) -> bool:
        self._running = True
        self.t = 0.0
        return True

    def stop(self) -> None:
        self._running = False

    def _get_fill_palette(self) -> List[Tuple[float, float, float]]:
        palette_name = self.config.get("smooth_wave_palette", "RGBW")
        if palette_name == "Pastel":
            return [
                (255.0, 179.0, 186.0),
                (186.0, 255.0, 201.0),
                (186.0, 225.0, 255.0),
                (255.0, 255.0, 255.0),
            ]
        if palette_name == "Custom 4-Color":
            zone_colors = self.config.get(
                "zone_colors",
                [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]],
            )
            return [tuple(float(c) for c in color) for color in zone_colors]
        return [
            (255.0, 0.0, 0.0),
            (0.0, 255.0, 0.0),
            (0.0, 0.0, 255.0),
            (255.0, 255.0, 255.0),
        ]

    def update(self, dt: float) -> List[int]:
        speed = self.config.get("speed", 20)
        speed_mult = speed / 50.0
        self.t += dt * speed_mult

        direction = self.config.get("smooth_wave_direction", "right")
        wave_fill = bool(self.config.get("wave_fill", False))
        wave_fill_black = bool(self.config.get("wave_fill_black", False))
        palette_name = self.config.get("smooth_wave_palette", "RGBW")

        target_colors = [0] * 12

        if wave_fill:
            base_palette = self._get_fill_palette()
            if wave_fill_black and base_palette:
                fill_palette: List[Tuple[float, float, float]] = []
                for color in base_palette:
                    fill_palette.append(color)
                    fill_palette.append((0.0, 0.0, 0.0))
            else:
                fill_palette = base_palette or [(255.0, 255.0, 255.0)]

            total_cycles = int(self.t)
            phase = self.t % 1.0
            prev_idx = total_cycles % len(fill_palette)
            next_idx = (total_cycles + 1) % len(fill_palette)

            r_prev, g_prev, b_prev = fill_palette[prev_idx]
            r_next, g_next, b_next = fill_palette[next_idx]

            # Middle-ground wipe width (0.85): keeps unmistakable zone-by-zone fill wipe while softening seams
            W = 0.85
            B = -W + phase * (0.75 + 2.0 * W)

            for i in range(4):
                # "right" wipes Z1 -> Z4; "left" wipes Z4 -> Z1
                x = (i * 0.25) if direction == "right" else ((3 - i) * 0.25)
                blend = max(0.0, min(1.0, (B - x) / W))
                blend = (1.0 - math.cos(blend * math.pi)) * 0.5

                target_colors[i * 3] = int(r_prev * (1.0 - blend) + r_next * blend)
                target_colors[i * 3 + 1] = int(g_prev * (1.0 - blend) + g_next * blend)
                target_colors[i * 3 + 2] = int(b_prev * (1.0 - blend) + b_next * blend)
        else:
            # Middle-ground phase spacing (0.095 vs original 0.15): clear multi-color wave without hard blocks
            zone_step = 0.095 if direction == "left" else -0.095

            if palette_name in ("Pastel", "Custom 4-Color"):
                palette = self._get_fill_palette()
                for i in range(4):
                    u = (self.t + i * zone_step) % 1.0
                    r, g, b = _sample_cyclic_palette(palette, u)
                    target_colors[i * 3] = int(max(0, min(255, round(r))))
                    target_colors[i * 3 + 1] = int(max(0, min(255, round(g))))
                    target_colors[i * 3 + 2] = int(max(0, min(255, round(b))))
            else:
                for i in range(4):
                    hue = (self.t + i * zone_step) % 1.0
                    r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
                    b = b ** 0.72
                    target_colors[i * 3] = int(r * 255)
                    target_colors[i * 3 + 1] = int(g * 255)
                    target_colors[i * 3 + 2] = int(b * 255)

        return target_colors


from effects import register_effect

register_effect("Smooth Wave", SmoothWaveEffect)
