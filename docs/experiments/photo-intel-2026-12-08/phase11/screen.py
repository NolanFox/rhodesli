"""R11 image-only interventions on a 256 square. No inference or file access."""

from hashlib import sha256
import cv2
import numpy as np

Y, X = np.indices((256, 256), dtype=np.float32)
WINDOW = np.outer(np.hanning(256), np.hanning(256)).astype(np.float32)
U = np.fft.fftfreq(256)[None, :]
V = U.T
RADIUS = np.hypot(U, V)
BAND = (RADIUS >= 0.10) & (RADIUS <= 0.34) & ((V > 0) | ((V == 0) & (U > 0)))
PHASE = np.cos(2 * np.pi * np.arange(512) / 512)
CDF = np.sort((PHASE[:, None] + PHASE[None, :]).ravel()).astype(np.float32)


def validate(bgr):
    if bgr.dtype != np.uint8 or bgr.shape != (256, 256, 3):
        raise ValueError("expected uint8 BGR square")


def rounded(values):
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def screened(bgr, seed, slot):
    """A repeatable partial dot screen. This function is never called by the filter."""
    validate(bgr)
    material = f"r11-dot-v1/{seed}/{slot}".encode("utf8")
    rng = np.random.Generator(np.random.PCG64(int(sha256(material).hexdigest()[:15], 16)))
    angle = rng.uniform(0, np.pi / 2)
    omega = 2 * np.pi * rng.uniform(0.145, 0.245)
    a, b, h, k = rng.uniform(0, 2 * np.pi, 4)
    xy = (np.arange(768, dtype=np.float32) + 0.5) / 3 - 0.5
    u = np.cos(angle) * xy[None, :] + np.sin(angle) * xy[:, None]
    v = -np.sin(angle) * xy[None, :] + np.cos(angle) * xy[:, None]
    lattice = np.cos(omega * u + a + 0.8 * np.sin((2 * np.pi / 128) * v + h))
    lattice += np.cos(omega * v + b + 0.8 * np.sin((2 * np.pi / 128) * u + k))
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    tone = cv2.resize(gray, (768, 768), interpolation=cv2.INTER_CUBIC)
    indices = np.rint(np.clip(tone / 255, 0, 1) * (len(CDF) - 1)).astype(np.int32)
    dots = (lattice <= CDF[indices]).astype(np.float32) * 255
    ink = cv2.GaussianBlur(dots, (0, 0), 3 * 0.85)
    print_layer = cv2.resize(ink, (256, 256), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(rounded(0.60 * gray + 0.40 * print_layer), cv2.COLOR_GRAY2BGR)


def carriers(ac):
    spectrum = np.abs(np.fft.fft2(ac * WINDOW))
    first = np.unravel_index(np.argmax(np.where(BAND, spectrum, -1)), BAND.shape)
    y, x = first
    radius = RADIUS[first]
    dot = np.abs(U * U[0, x] + V * V[y, 0])
    pairs = BAND & (dot <= 0.18 * RADIUS * radius) & (np.abs(RADIUS - radius) <= 0.15 * radius)
    if not pairs.any():
        return ()
    second = np.unravel_index(np.argmax(np.where(pairs, spectrum, -1)), BAND.shape)
    floor = max(12.0 * np.median(spectrum[BAND]), 1.5 * WINDOW.sum())
    if min(spectrum[first], spectrum[second]) < floor:
        return ()
    return tuple((U[0, x], V[y, 0]) for y, x in (first, second))


def treatments(bgr):
    """Selectively remove two frequency pairs or use a gate-matched isotropic blur."""
    validate(bgr)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    ac = gray - cv2.GaussianBlur(gray, (0, 0), 3.0)
    peaks = carriers(ac)
    if not peaks:
        return bgr, bgr, False
    signal = np.zeros_like(gray)
    for u, v in peaks:
        phase = (2 * np.pi * (u * X + v * Y)).astype(np.float32)
        for wave in (np.cos(phase), np.sin(phase)):
            signal += 2 * cv2.GaussianBlur(ac * wave, (0, 0), 6.0) * wave
    focal = rounded(bgr.astype(np.float32) - signal[:, :, None])
    return focal, cv2.GaussianBlur(bgr, (0, 0), 1.2), True
