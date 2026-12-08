"""Deterministic photo degradations for robustness benchmarking.

Applied to an ALIGNED 112x112 query crop only (gallery stays clean), so the
measured drop isolates the recognizer's robustness from detection/alignment.
Real historical damage also breaks detection and alignment; that is measured
separately by the re-detection status in the crop cache.
"""

from __future__ import annotations

import numpy as np

KINDS = ("lowres16", "lowres24", "blur2", "jpeg10", "fade_grain")


def degrade(crop_bgr: np.ndarray, kind: str, seed: int = 0) -> np.ndarray:
    import cv2

    img = crop_bgr.copy()
    if kind.startswith("lowres"):
        side = int(kind[len("lowres"):])
        small = cv2.resize(img, (side, side), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (112, 112), interpolation=cv2.INTER_LINEAR)
    if kind == "blur2":
        return cv2.GaussianBlur(img, (0, 0), 2.0)
    if kind == "jpeg10":
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 10])
        return cv2.imdecode(buf, cv2.IMREAD_COLOR) if ok else img
    if kind == "fade_grain":
        rng = np.random.default_rng(seed)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        faded = 128 + 0.5 * (gray - 128)  # halve contrast (silver fading)
        sepia = np.stack([faded * 0.82, faded * 0.95, faded * 1.08], axis=-1)
        noisy = sepia + rng.normal(0, 12, size=sepia.shape)
        return np.clip(noisy, 0, 255).astype(np.uint8)
    raise ValueError(f"unknown degradation {kind}")
