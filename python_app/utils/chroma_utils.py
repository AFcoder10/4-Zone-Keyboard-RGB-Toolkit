"""
Chroma-Weighted & Spatially Smooth Zone Color Extraction
--------------------------------------------------------
Fast, low-CPU NumPy extraction that avoids pillow full-frame allocations,
suppresses dark letterbox bars, uses a photographic vibrance curve, and applies
overlapping Gaussian spatial windows + adjacent-zone diffusion so 4-zone
hardware keyboards glow smoothly without harsh block boundaries.
"""

import colorsys
from typing import Dict, List, Tuple

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

# Cached (height, width) -> (4, H*W) normalized Gaussian spatial masks
_SPATIAL_MASK_CACHE: Dict[Tuple[int, int], "np.ndarray"] = {}


def _get_spatial_masks(h: int, w: int):
    key = (h, w)
    cached = _SPATIAL_MASK_CACHE.get(key)
    if cached is not None:
        return cached

    xs = (np.arange(w, dtype=np.float32) + 0.5) / float(w)
    ys = (np.arange(h, dtype=np.float32) + 0.5) / float(h)

    # Gentle vertical emphasis favoring main viewport over extreme top/bottom edges
    vy = 0.65 + 0.35 * np.exp(-((ys - 0.54) ** 2) / (2.0 * 0.34 * 0.34))

    centers = (0.125, 0.375, 0.625, 0.875)
    sigma_x = 0.088  # Subtle seam feather (~6% neighbor bleed; strong per-zone color isolation)
    masks = []
    for cx in centers:
        wx = np.exp(-((xs - cx) ** 2) / (2.0 * sigma_x * sigma_x))
        mask_2d = np.outer(vy, wx).astype(np.float32)
        masks.append(mask_2d.reshape(-1))

    stacked = np.stack(masks, axis=0)  # (4, H*W)
    if len(_SPATIAL_MASK_CACHE) > 16:
        _SPATIAL_MASK_CACHE.clear()
    _SPATIAL_MASK_CACHE[key] = stacked
    return stacked


def sample_rgb_from_bgra(
    raw_bytes: bytes,
    width: int,
    height: int,
    region: str = "Full Screen",
    target_w: int = 64,
    target_h: int = 24,
):
    """
    Zero-copy strided subsampling directly from an MSS BGRA buffer into a tiny
    (h_out, w_out, 3) float32 RGB array without allocating a full-screen PIL Image.
    """
    if not HAS_NUMPY or width <= 0 or height <= 0:
        return None

    frame = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((height, width, 4))

    if region == "Cinema Crop":
        y0 = int(height * 0.14)
        y1 = max(y0 + 8, int(height * 0.86))
    elif region == "Lower Edge":
        y0 = int(height * 0.52)
        y1 = max(y0 + 8, int(height * 0.94))
    else:
        y0 = int(height * 0.03)
        y1 = max(y0 + 8, int(height * 0.96))

    sub_h = max(1, y1 - y0)
    step_y = max(1, sub_h // target_h)
    step_x = max(1, width // target_w)

    # Slice BGRA view and reverse channel order B,G,R -> R,G,B
    sampled = frame[y0:y1:step_y, 0:width:step_x, 2::-1]
    return sampled.astype(np.float32, copy=False)


def _apply_vibrance_and_balance(
    r: float, g: float, b: float, vib_mult: float
) -> Tuple[float, float, float]:
    """
    Photographic vibrance & perceptual brightness curve: boosts muted colors
    without tinting neutral grays, lifts dim movie scenes cleanly for LED PWM,
    and softens harsh pure-white browser/IDE glare.
    """
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)

    if vib_mult >= 1.0:
        boost = min(2.4, (vib_mult - 1.0) * 1.35)
        s_out = min(1.0, s + (1.0 - s) * s * boost)
    else:
        s_out = max(0.0, s * vib_mult)

    # Gentle perceptual lift on dimly lit content so shadows stay visible (without lifting pure black)
    v_out = (v ** 0.84) if v > 0.04 else v

    # Gentle anti-glare on very bright, low-saturation white backgrounds
    if s_out < 0.14 and v_out > 0.72:
        glare_t = (1.0 - s_out / 0.14) * ((v_out - 0.72) / 0.28)
        v_out *= 1.0 - 0.24 * glare_t

    fr, fg, fb = colorsys.hsv_to_rgb(h, s_out, v_out)
    return (fr * 255.0, fg * 255.0, fb * 255.0)


def compute_zone_flash_peaks(rgb_arr) -> List[Tuple[float, float, float]]:
    """
    Return the mean RGB of the brightest ~15% pixels in each of the 4 horizontal
    zones so sudden flashes/explosions aren't buried by darker/saturated pixels.
    """
    if not HAS_NUMPY or rgb_arr is None or rgb_arr.size == 0:
        return [(0.0, 0.0, 0.0)] * 4

    arr = np.asarray(rgb_arr, dtype=np.float32)
    _, w, _ = arr.shape
    peaks: List[Tuple[float, float, float]] = []
    for i in range(4):
        x0 = (w * i) // 4
        x1 = max(x0 + 1, (w * (i + 1)) // 4)
        q = arr[:, x0:x1, :].reshape(-1, 3)
        luma = np.max(q, axis=1)
        k = max(1, min(len(luma), len(luma) // 7))
        if k >= len(luma):
            top = q
        else:
            idx = np.argpartition(luma, -k)[-k:]
            top = q[idx]
        m = top.mean(axis=0)
        peaks.append((float(m[0]), float(m[1]), float(m[2])))
    return peaks


def extract_smooth_zone_colors(rgb_arr, vibrance_mult: float = 1.8) -> List[int]:
    """
    Compute 12 RGB ints across 4 smoothed spatial zones from a subsampled RGB array.
    """
    target_colors = [0] * 12
    if not HAS_NUMPY or rgb_arr is None or rgb_arr.size == 0:
        return target_colors

    try:
        arr = np.asarray(rgb_arr, dtype=np.float32)
        h, w, _ = arr.shape
        pixels = arr.reshape(-1, 3)

        r = pixels[:, 0]
        g = pixels[:, 1]
        b = pixels[:, 2]

        mx = np.maximum(np.maximum(r, g), b)
        mn = np.minimum(np.minimum(r, g), b)
        chroma = mx - mn

        # Suppress dark black bars / crushed shadows when vibrant content exists
        luma_w = np.clip((mx - 8.0) / 22.0, 0.05, 1.0)
        chroma_w = 0.35 + 4.5 * ((chroma / 255.0) ** 1.5)
        pixel_weights = luma_w * chroma_w  # (N,)

        spatial_masks = _get_spatial_masks(h, w)  # (4, N)
        combined = spatial_masks * pixel_weights[None, :]  # (4, N)

        weight_sums = np.maximum(1e-6, combined.sum(axis=1))  # (4,)
        zone_rgb = (combined @ pixels) / weight_sums[:, None]  # (4, 3)

        for i in range(4):
            fr, fg, fb = _apply_vibrance_and_balance(
                float(zone_rgb[i, 0]),
                float(zone_rgb[i, 1]),
                float(zone_rgb[i, 2]),
                vibrance_mult,
            )
            target_colors[i * 3] = int(max(0, min(255, round(fr))))
            target_colors[i * 3 + 1] = int(max(0, min(255, round(fg))))
            target_colors[i * 3 + 2] = int(max(0, min(255, round(fb))))

    except Exception as e:
        print(f"[Chroma Utils] Error calculating weighted averages: {e}")

    return target_colors


def get_chroma_weighted_zone_colors(img, vibrance_mult: float = 1.5) -> List[int]:
    """
    Backwards-compatible wrapper accepting a PIL Image or NumPy RGB array.
    """
    if not HAS_NUMPY:
        return [0] * 12

    if isinstance(img, np.ndarray):
        return extract_smooth_zone_colors(img, vibrance_mult)

    from PIL import Image

    img_resized = img.resize((64, 24), Image.Resampling.BILINEAR)
    arr = np.asarray(img_resized, dtype=np.float32)
    return extract_smooth_zone_colors(arr, vibrance_mult)
