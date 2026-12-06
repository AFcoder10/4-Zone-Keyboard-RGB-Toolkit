import collections
import colorsys
import math
import threading
import time
from typing import Dict, List, Tuple

from core.base import BaseEffect
from effects import register_effect

np = None
HAS_NUMPY = None
pyaudio = None
HAS_PYAUDIO = None

# 512-sample hop (~10.6 ms latency) inside a 2048-sample FFT window (~23 Hz resolution)
HOP_SIZE = 512
FFT_SIZE = 2048
FORMAT = 8


def _ensure_audio_deps():
    """Lazy-load numpy and pyaudiowpatch only when Live Audio Visualizer starts."""
    global np, HAS_NUMPY, pyaudio, HAS_PYAUDIO, FORMAT

    if HAS_NUMPY is None:
        try:
            import numpy as _np
            np = _np
            HAS_NUMPY = True
        except ImportError:
            np = None
            HAS_NUMPY = False

    if HAS_PYAUDIO is None:
        try:
            import pyaudiowpatch as _pyaudio
            pyaudio = _pyaudio
            HAS_PYAUDIO = True
            FORMAT = pyaudio.paInt16
        except ImportError:
            pyaudio = None
            HAS_PYAUDIO = False
            FORMAT = 8

# Full-spectrum musical bands across 4 zones
BAND_RANGES = [
    (25, 115),     # Zone 1: Sub / Kick punch
    (115, 340),    # Zone 2: Bass warmth / Snare body
    (340, 2400),   # Zone 3: Vocals / Leads / Guitars
    (2400, 12000), # Zone 4: Highs / Cymbals / Air
]
BAND_NAMES = ["Sub", "Bass", "Mid", "High"]
NOISE_FLOOR_COMPRESSED = [5.0, 4.4, 3.6, 2.5]
# Per-band tonal weighting so treble vocals/cymbals balance naturally against heavy sub-bass in 4-Band EQ
BAND_TONAL_GAIN = [1.0, 1.15, 1.38, 1.85]


def _lerp_rgb(
    c0: Tuple[float, float, float],
    c1: Tuple[float, float, float],
    t: float,
) -> Tuple[float, float, float]:
    t = max(0.0, min(1.0, t))
    return (
        c0[0] + (c1[0] - c0[0]) * t,
        c0[1] + (c1[1] - c0[1]) * t,
        c0[2] + (c1[2] - c0[2]) * t,
    )


class AudioVisualizerEffect(BaseEffect):
    preferred_fps = 40
    ignore_global_brightness = False

    def __init__(self, keyboard_controller, parent_app=None, config: Dict = None):
        super().__init__(keyboard_controller, parent_app, config)
        self.update_config(self.config)

        self.p = None
        self.stream = None
        self.audio_thread = None

        self._data_lock = threading.Lock()
        self._target_eq = [0.0] * 4
        self._target_overall = 0.0
        self._raw_beat_hit = 0.0
        self._shockwaves: List[Dict[str, float]] = []

        # Single-stage responsive render-thread envelopes
        self._disp_eq = [0.0] * 4
        self._disp_overall = 0.0
        self._disp_beat = 0.0
        self._flow_phase = 0.0

        self.rate = 44100
        self.channels = 2
        self.window = (
            np.hanning(FFT_SIZE).astype(np.float32) if HAS_NUMPY and np is not None else None
        )
        self.band_indices: List = []

    @property
    def effect_name(self) -> str:
        return "Live Audio Visualizer"

    @property
    def preferred_smoothing(self) -> float:
        # Envelope smoothing lives in update(dt); minimal HID anti-alias prevents double-lag
        flicker = max(0.0, min(50.0, float(self.config.get("flicker", 14))))
        return 0.08 + (flicker / 50.0) * 0.20

    def start(self) -> bool:
        _ensure_audio_deps()
        if not HAS_PYAUDIO or not HAS_NUMPY:
            print("[Visualizer] pyaudiowpatch or numpy is not installed. Cannot start.")
            return False
        if self.window is None and HAS_NUMPY and np is not None:
            self.window = np.hanning(FFT_SIZE).astype(np.float32)

        self.stop()
        self.p = pyaudio.PyAudio()
        try:
            wasapi_info = self.p.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_speakers = self.p.get_device_info_by_index(
                wasapi_info["defaultOutputDevice"]
            )

            if not default_speakers["isLoopbackDevice"]:
                for loopback in self.p.get_loopback_device_info_generator():
                    if default_speakers["name"] in loopback["name"]:
                        target_device = loopback
                        break
                else:
                    target_device = self.p.get_default_wasapi_loopback()
            else:
                target_device = default_speakers

            print(f"[Visualizer] Capturing from: {target_device['name']}")
        except Exception as e:
            print(f"[Visualizer] WASAPI unavailable: {e}")
            if self.p:
                self.p.terminate()
                self.p = None
            return False

        self.channels = target_device["maxInputChannels"]
        self.rate = int(target_device["defaultSampleRate"])

        try:
            self.stream = self.p.open(
                format=FORMAT,
                channels=self.channels,
                rate=self.rate,
                input=True,
                input_device_index=target_device["index"],
                frames_per_buffer=HOP_SIZE,
            )
        except Exception as e:
            print(f"[Visualizer] Could not open stream: {e}")
            self.p.terminate()
            self.p = None
            return False

        freqs = np.fft.rfftfreq(FFT_SIZE, 1.0 / self.rate)
        self.band_indices = [
            np.where((freqs >= low) & (freqs <= high))[0]
            for low, high in BAND_RANGES
        ]

        with self._data_lock:
            self._target_eq = [0.0] * 4
            self._target_overall = 0.0
            self._raw_beat_hit = 0.0
            self._shockwaves = []

        self._disp_eq = [0.0] * 4
        self._disp_overall = 0.0
        self._disp_beat = 0.0
        self._flow_phase = 0.0

        self._stop_event = threading.Event()
        self.audio_thread = threading.Thread(
            target=self._audio_loop,
            args=(self.p, self.stream, self._stop_event),
            daemon=True,
        )
        self.audio_thread.start()
        return True

    def stop(self) -> None:
        if hasattr(self, "_stop_event"):
            self._stop_event.set()
        if hasattr(self, "audio_thread") and getattr(self.audio_thread, "is_alive", lambda: False)():
            self.audio_thread.join(timeout=2.0)
        self.stream = None
        self.p = None

    def _process_spectrum_frame(
        self,
        curr_energies: List[float],
        avg_env: List[float],
        peak_env: List[float],
        bass_fast: float,
        bass_slow: float,
        sensitivity: float,
    ) -> Tuple[List[float], float, float, float, float, bool]:
        """
        Shared-balance EQ normalization + direct Sensitivity scaling + crisp bass beat detection.
        Returns (eq_bands, overall, beat_strength, new_bass_fast, new_bass_slow, triggered).
        """
        sens_t = max(0.0, min(1.0, sensitivity / 100.0))
        # Sensitivity directly scales active gain and idle suppression gate without pegging steady tones
        sens_gain = 0.25 + (sens_t ** 1.15) * 0.75  # 0.25x .. 1.00x
        idle_gate = 0.22 - sens_t * 0.16            # higher sens wakes soft tracks easily

        tonal = [math.sqrt(max(0.0, curr_energies[i])) * BAND_TONAL_GAIN[i] for i in range(4)]
        for i in range(4):
            avg_env[i] = max(NOISE_FLOOR_COMPRESSED[i], avg_env[i] * 0.992 + tonal[i] * 0.008)
            if tonal[i] > peak_env[i]:
                peak_env[i] = peak_env[i] * 0.78 + tonal[i] * 0.22
            else:
                peak_env[i] = max(avg_env[i] * 1.45, peak_env[i] * 0.994)

        # Shared song peak keeps 4-Band EQ faithful to which instrument/band is actually louder
        shared_peak = max(max(peak_env), NOISE_FLOOR_COMPRESSED[0] * 2.2)
        eq_bands = [0.0] * 4
        for i in range(4):
            band_ref = 0.65 * shared_peak + 0.35 * peak_env[i]
            raw = (tonal[i] * sens_gain) / max(1e-3, band_ref)
            gated = max(0.0, (raw - idle_gate) / max(0.20, 1.0 - idle_gate))
            eq_bands[i] = min(1.0, gated ** 1.45)

        overall = min(
            1.0,
            (
                eq_bands[0] * 0.36
                + eq_bands[1] * 0.28
                + eq_bands[2] * 0.24
                + eq_bands[3] * 0.12
            ),
        )

        # Sub+Bass beat onset detector
        bass_energy = curr_energies[0] * 0.72 + curr_energies[1] * 0.28
        bass_comp = math.sqrt(max(0.0, bass_energy))
        new_bass_fast = bass_fast * 0.45 + bass_comp * 0.55
        new_bass_slow = bass_slow * 0.95 + bass_comp * 0.05

        ratio_thresh = 1.40 - sens_t * 0.26
        floor_gate = NOISE_FLOOR_COMPRESSED[0] * (1.35 - sens_t * 0.55)

        beat_strength = 0.0
        triggered = False
        if new_bass_fast > floor_gate and new_bass_fast > new_bass_slow * ratio_thresh:
            overshoot = (new_bass_fast / max(1e-3, new_bass_slow * ratio_thresh)) - 1.0
            beat_strength = min(1.0, (0.50 + overshoot * 1.55) * min(1.25, 0.70 + sens_t * 0.55))
            triggered = True

        return (eq_bands, overall, beat_strength, new_bass_fast, new_bass_slow, triggered)

    def _audio_loop(self, p, stream, stop_event):
        ring_buf = np.zeros(FFT_SIZE, dtype=np.float32)
        avg_env = list(NOISE_FLOOR_COMPRESSED)
        peak_env = [x * 1.6 for x in NOISE_FLOOR_COMPRESSED]
        bass_fast = 0.0
        bass_slow = 0.0
        global_rms = 0.0
        last_beat_time = 0.0
        local_waves: collections.deque = collections.deque(maxlen=5)

        while not stop_event.is_set():
            try:
                data = stream.read(HOP_SIZE, exception_on_overflow=False)
                hop = np.frombuffer(data, dtype=np.int16).astype(np.float32)

                if self.channels > 1:
                    hop = hop.reshape(-1, self.channels).mean(axis=1)
                elif self.channels < 1:
                    time.sleep(0.05)
                    continue

                if len(hop) != HOP_SIZE:
                    time.sleep(0.01)
                    continue

                ring_buf = np.roll(ring_buf, -HOP_SIZE)
                ring_buf[-HOP_SIZE:] = hop

                fft_mag = np.abs(np.fft.rfft(ring_buf * self.window)) / (FFT_SIZE / 2)
                now = time.monotonic()

                frame_rms = float(np.sqrt(np.mean(hop * hop)))
                global_rms = global_rms * 0.88 + frame_rms * 0.12
                is_silent = global_rms < 26.0

                with self._lock:
                    sens = float(self.config.get("speed", 60))

                if is_silent:
                    eq_bands = [0.0] * 4
                    overall = 0.0
                    beat_strength = 0.0
                    bass_fast *= 0.82
                    bass_slow *= 0.90
                else:
                    curr_energies = []
                    for idx in self.band_indices:
                        if len(idx) == 0:
                            curr_energies.append(0.0)
                        else:
                            vals = fft_mag[idx]
                            curr_energies.append(float(np.sqrt(np.mean(vals * vals))))

                    eq_bands, overall, beat_strength, bass_fast, bass_slow, triggered = (
                        self._process_spectrum_frame(
                            curr_energies,
                            avg_env,
                            peak_env,
                            bass_fast,
                            bass_slow,
                            sens,
                        )
                    )
                    if triggered:
                        elapsed_since = now - last_beat_time
                        if elapsed_since >= 0.17:
                            last_beat_time = now
                            local_waves.append({"born": now, "strength": beat_strength})
                        elif local_waves and elapsed_since <= 0.045:
                            # Capture peak kick energy instead of freezing at leading edge
                            if beat_strength > local_waves[-1]["strength"]:
                                local_waves[-1]["strength"] = beat_strength
                    else:
                        beat_strength = 0.0

                active_waves = [w for w in local_waves if (now - w["born"]) < 0.42]
                with self._data_lock:
                    self._target_eq = eq_bands
                    self._target_overall = overall
                    if beat_strength > self._raw_beat_hit:
                        self._raw_beat_hit = beat_strength
                    self._shockwaves = active_waves

            except Exception:
                if stop_event.is_set():
                    break
                time.sleep(0.05)

        if stream:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
        if p:
            try:
                p.terminate()
            except Exception:
                pass

    def _resolve_zone_rgb(
        self,
        zone_idx: int,
        intensity: float,
        beat_glow: float,
        color_mode: str,
        flow_phase: float,
        zone_colors: List[List[int]],
    ) -> Tuple[int, int, int]:
        # Perceptual LED PWM gamma (1.85): preserves dark/quiet contrast while making beats punch to 255
        clipped = max(0.0, min(1.0, intensity))
        pwm = clipped ** 1.85

        if color_mode == "Custom Colors" and zone_idx < len(zone_colors):
            r, g, b = zone_colors[zone_idx]
            return (
                int(max(0, min(255, round(r * pwm)))),
                int(max(0, min(255, round(g * pwm)))),
                int(max(0, min(255, round(b * pwm)))),
            )
        if color_mode == "Drop Ember":
            calm = (35.0, 125.0, 255.0)
            mid = (255.0, 95.0, 20.0)
            hot = (255.0, 248.0, 232.0)
            base = _lerp_rgb(calm, mid, min(1.0, clipped * 1.15))
            col = _lerp_rgb(base, hot, max(0.0, beat_glow - 0.55) * 1.65)
            return (
                int(max(0, min(255, round(col[0] * pwm)))),
                int(max(0, min(255, round(col[1] * pwm)))),
                int(max(0, min(255, round(col[2] * pwm)))),
            )
        if color_mode == "Neon Pulse":
            palette = [
                (0.0, 229.0, 255.0),
                (115.0, 85.0, 255.0),
                (255.0, 48.0, 175.0),
                (0.0, 240.0, 190.0),
            ]
            c_base = palette[zone_idx % 4]
            col = _lerp_rgb(c_base, (255.0, 255.0, 255.0), max(0.0, beat_glow - 0.62) * 1.35)
            return (
                int(max(0, min(255, round(col[0] * pwm)))),
                int(max(0, min(255, round(col[1] * pwm)))),
                int(max(0, min(255, round(col[2] * pwm)))),
            )

        hue = (flow_phase + zone_idx * 0.14) % 1.0
        sat = max(0.68, 1.0 - max(0.0, beat_glow - 0.68) * 0.55)
        r_f, g_f, b_f = colorsys.hsv_to_rgb(hue, sat, 1.0)
        return (
            int(max(0, min(255, round(r_f * 255.0 * pwm)))),
            int(max(0, min(255, round(g_f * 255.0 * pwm)))),
            int(max(0, min(255, round(b_f * 255.0 * pwm)))),
        )

    def update(self, dt: float) -> List[int]:
        now = time.monotonic()
        with self._data_lock:
            tgt_eq = self._target_eq[:]
            tgt_overall = self._target_overall
            beat_hit = self._raw_beat_hit
            self._raw_beat_hit = 0.0
            waves = list(self._shockwaves)

        with self._lock:
            style = self.config.get("audio_style", "Smooth VU")
            color_mode = self.config.get("audio_color_mode", "Dynamic Rainbow")
            zone_colors = self.config.get("zone_colors", [[255, 255, 255] for _ in range(4)])
            flicker = max(0.0, min(50.0, float(self.config.get("flicker", 14))))

        smooth_ratio = flicker / 50.0
        attack_tau = 0.012 + smooth_ratio * 0.022
        release_tau = 0.105 + smooth_ratio * 0.235
        alpha_up = 1.0 - math.exp(-dt / attack_tau)
        alpha_down = 1.0 - math.exp(-dt / release_tau)

        for i in range(4):
            a = alpha_up if tgt_eq[i] > self._disp_eq[i] else alpha_down
            self._disp_eq[i] += (tgt_eq[i] - self._disp_eq[i]) * a

        a_ov = alpha_up if tgt_overall > self._disp_overall else alpha_down
        self._disp_overall += (tgt_overall - self._disp_overall) * a_ov

        if beat_hit > self._disp_beat:
            self._disp_beat += (beat_hit - self._disp_beat) * alpha_up
        else:
            self._disp_beat *= math.exp(-dt / release_tau)

        self._flow_phase = (
            self._flow_phase + dt * (0.055 + self._disp_overall * 0.22 + self._disp_beat * 0.28)
        ) % 1.0

        eq = self._disp_eq
        overall = self._disp_overall
        beat = self._disp_beat
        zone_intensities = [0.0] * 4

        if style == "4-Band EQ":
            # Direct shared-balance frequency zones so instruments light their own zones crisply
            zone_intensities[0] = min(1.0, eq[0] * 0.92 + beat * 0.22)
            zone_intensities[1] = min(1.0, eq[1] * 0.95 + beat * 0.12)
            zone_intensities[2] = min(1.0, eq[2] * 0.98)
            zone_intensities[3] = min(1.0, eq[3] * 1.00)
        elif style == "Center Shockwave":
            # Symmetric center-out VU expansion [Z2, Z3] -> [Z1, Z4] + outward kick shockwave
            center_fill = min(2.0, overall * 1.45 + beat * 1.25 + eq[0] * 0.45)
            for i in range(4):
                ring_step = 0 if i in (1, 2) else 1  # 0 = inner pair, 1 = outer wings
                radial_bar = max(0.0, min(1.0, center_fill - ring_step))
                shock = 0.0
                dist = abs(i - 1.5)
                for w in waves:
                    age = max(0.0, now - w["born"])
                    rise = min(1.0, age / max(0.024, attack_tau))
                    radius = 0.35 + age * 4.8
                    pulse = math.exp(-((dist - radius) ** 2) / (2.0 * 0.45 * 0.45))
                    att = max(0.0, 1.0 - age / 0.42) ** 1.3
                    shock = max(shock, pulse * w["strength"] * rise * att)

                wing_accent = (eq[2] * 0.20 + eq[3] * 0.35) if ring_step == 1 else 0.0
                zone_intensities[i] = min(1.0, max(radial_bar, wing_accent, shock))
        else:
            # "Smooth VU": fractional left-to-right 0..4 energy meter bouncing with beats
            fill = min(4.0, overall * 3.0 + beat * 1.45)
            floor_glow = overall * 0.14
            for i in range(4):
                bar_frac = max(0.0, min(1.0, fill - i))
                zone_intensities[i] = min(1.0, max(floor_glow, bar_frac))

        colors: List[int] = []
        for i in range(4):
            r, g, b_ch = self._resolve_zone_rgb(
                i,
                zone_intensities[i],
                max(beat, eq[i]),
                color_mode,
                self._flow_phase,
                zone_colors,
            )
            colors.extend((r, g, b_ch))
        return colors


register_effect("Live Audio Visualizer", AudioVisualizerEffect)
