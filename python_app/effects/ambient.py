import colorsys
import gc
import math
import time
from typing import Dict, List
from core.base import BaseEffect

HAS_PIL = None
Image = None
HAS_MSS = None
mss = None
HAS_NUMPY = False
compute_zone_flash_peaks = None
extract_smooth_zone_colors = None
sample_rgb_from_bgra = None


def _ensure_ambient_backends():
    """Lazy-load mss, numpy/chroma_utils, and Pillow only when Ambient Screen Color starts."""
    global HAS_PIL, Image, HAS_MSS, mss
    global HAS_NUMPY, compute_zone_flash_peaks, extract_smooth_zone_colors, sample_rgb_from_bgra

    if HAS_MSS is None:
        try:
            import mss as _mss
            mss = _mss
            HAS_MSS = True
            try:
                import mss.windows
                # Disable CAPTUREBLT to prevent mouse cursor flickering during rapid screen captures
                mss.windows.CAPTUREBLT = 0
            except (ImportError, AttributeError):
                pass
        except ImportError:
            mss = None
            HAS_MSS = False

    if sample_rgb_from_bgra is None:
        try:
            from utils.chroma_utils import (
                HAS_NUMPY as _has_np,
                compute_zone_flash_peaks as _flash_peaks,
                extract_smooth_zone_colors as _extract_zones,
                sample_rgb_from_bgra as _sample_bgra,
            )
            HAS_NUMPY = bool(_has_np)
            compute_zone_flash_peaks = _flash_peaks
            extract_smooth_zone_colors = _extract_zones
            sample_rgb_from_bgra = _sample_bgra
        except ImportError:
            HAS_NUMPY = False

    if HAS_PIL is None:
        try:
            from PIL import Image as _pil_image
            Image = _pil_image
            HAS_PIL = True
        except ImportError:
            Image = None
            HAS_PIL = False


class AmbientEffect(BaseEffect):
    preferred_smoothing = 0.56

    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self.sct = None  # Created lazily on the render thread
        self._last_capture_time = 0.0
        self._cached_colors = [0] * 12
        self._slow_zone_v = [0.0, 0.0, 0.0, 0.0]
        self._flash_boost = [0.0, 0.0, 0.0, 0.0]
        self._flash_colors = [(0.0, 0.0, 0.0)] * 4
        self._bbox = None
        self.update_config(self.config)

    @property
    def effect_name(self) -> str:
        return "Ambient Screen Color"

    @property
    def preferred_fps(self) -> int:
        # Render/EMA loop ticks at 2x ambient_fps (40..60 Hz) to avoid beat-aliasing stalls
        ambient_fps = max(5, min(60, self.config.get("ambient_fps", 25)))
        return max(40, min(60, ambient_fps if ambient_fps >= 40 else ambient_fps * 2))

    def start(self) -> bool:
        _ensure_ambient_backends()
        if not HAS_MSS or (not HAS_NUMPY and not HAS_PIL):
            print("[Ambient] mss and numpy (or Pillow) are required for Ambient Screen Color.")
            return False
        self._running = True
        self._last_capture_time = 0.0
        self._cached_colors = [0] * 12
        self._slow_zone_v = [0.0, 0.0, 0.0, 0.0]
        self._flash_boost = [0.0, 0.0, 0.0, 0.0]
        self._flash_colors = [(0.0, 0.0, 0.0)] * 4
        self._bbox = None
        return True

    def stop(self) -> None:
        self._running = False
        self._bbox = None
        if self.sct:
            try:
                self.sct.close()
            except Exception:
                pass
            self.sct = None
        gc.collect()

    def _ensure_sct(self):
        """Lazily create the mss instance and cache monitor bbox on the render thread."""
        if self.sct is None:
            self.sct = mss.mss()
            self._bbox = None
        if self._bbox is None:
            monitor = self.sct.monitors[1]
            self._bbox = {
                "top": monitor["top"],
                "left": monitor["left"],
                "width": monitor["width"],
                "height": monitor["height"],
            }

    def _apply_flash_transients(
        self, target_colors: List[int], sampled, step_dt: float
    ) -> float:
        """
        Preserve steady ambient colors identically while letting sudden bright
        screen flashes break through anti-glare and chroma weighting.
        Returns max active flash strength in [0.0, 1.0].
        """
        peaks = compute_zone_flash_peaks(sampled)
        decay = math.exp(-step_dt / 0.095)
        rise_alpha = 1.0 - math.exp(-step_dt / 0.65)
        fall_alpha = 1.0 - math.exp(-step_dt / 0.45)

        max_flash = 0.0
        rising_flash = 0.0
        for z in range(4):
            pr, pg, pb = peaks[z]
            peak_v = max(pr, pg, pb) / 255.0
            base_v = self._slow_zone_v[z]
            ref_v = max(0.18, base_v)

            if peak_v - ref_v > 0.14:
                impulse = min(1.0, (peak_v - ref_v - 0.14) / 0.40)
                if impulse >= self._flash_boost[z]:
                    self._flash_colors[z] = (pr, pg, pb)
                    rising_flash = max(rising_flash, impulse)
                self._flash_boost[z] = max(self._flash_boost[z], impulse)

            self._flash_boost[z] *= decay
            alpha = rise_alpha if peak_v >= base_v else fall_alpha
            self._slow_zone_v[z] = base_v + (peak_v - base_v) * alpha

            b = self._flash_boost[z]
            if b > 0.03:
                fr, fg, fb = self._flash_colors[z]
                gain = 1.0 + 0.25 * b
                blend = min(0.92, 0.88 * b)
                for c_idx, peak_c in enumerate((fr, fg, fb)):
                    idx = z * 3 + c_idx
                    lit = max(float(target_colors[idx]), min(255.0, peak_c * gain))
                    blended = target_colors[idx] + (lit - target_colors[idx]) * blend
                    target_colors[idx] = int(max(0, min(255, round(blended))))
                max_flash = max(max_flash, b)

        return max(rising_flash, max_flash * 0.45)

    def update(self, dt: float) -> List[int]:
        ambient_fps = max(5, min(60, self.config.get("ambient_fps", 25)))
        capture_interval = 1.0 / ambient_fps
        render_fps = self.preferred_fps

        # Balanced low-latency EMA (~82ms time constant at 40-60 Hz) for smooth yet snappy motion
        base_smooth = max(
            0.26,
            min(0.68, math.exp(-1.0 / (render_fps * 0.082))),
        )

        now = time.monotonic()
        if self._last_capture_time > 0.0 and (now - self._last_capture_time < capture_interval * 0.72):
            return self._cached_colors[:]

        step_dt = 0.04 if self._last_capture_time <= 0.0 else max(0.015, min(0.25, now - self._last_capture_time))
        self._last_capture_time = now

        target_colors = [0] * 12
        vib_mult = self.config.get("vibrance", 18) / 10.0
        region = self.config.get("ambient_region", "Full Screen")
        max_flash = 0.0

        if HAS_MSS and (HAS_NUMPY or HAS_PIL):
            try:
                self._ensure_sct()
                sct_img = self.sct.grab(self._bbox)
                try:
                    if HAS_NUMPY:
                        sampled = sample_rgb_from_bgra(
                            sct_img.raw,
                            sct_img.width,
                            sct_img.height,
                            region=region,
                        )
                        target_colors = extract_smooth_zone_colors(sampled, vib_mult)
                        max_flash = self._apply_flash_transients(target_colors, sampled, step_dt)
                    elif HAS_PIL:
                        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                        img = img.resize((4, 1), Image.Resampling.BOX)
                        pixels = [img.getpixel((i, 0)) for i in range(4)]
                        for i in range(4):
                            r, g, b = pixels[i]
                            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                            r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * vib_mult), v)
                            target_colors[i * 3] = int(r * 255)
                            target_colors[i * 3 + 1] = int(g * 255)
                            target_colors[i * 3 + 2] = int(b * 255)
                finally:
                    del sct_img
            except Exception as e:
                print(f"[Ambient] Screen capture error: {e}")
                self._bbox = None

        # Keep steady scenes smooth while snapping near-instantly onto bright flashes
        if max_flash > 0.06:
            self.preferred_smoothing = max(0.04, base_smooth * (1.0 - 0.90 * max_flash))
        else:
            self.preferred_smoothing = base_smooth

        self._cached_colors = target_colors[:]
        return target_colors


from effects import register_effect  # noqa: E402

register_effect("Ambient Screen Color", AmbientEffect)
