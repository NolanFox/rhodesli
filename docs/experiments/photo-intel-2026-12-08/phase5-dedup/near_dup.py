"""P5-DEDUP: non-biometric near-duplicate photograph detection (see PROTOCOL.md, frozen).

Pixel-level only: no face detection, embeddings, identities or labels.
B0 = exact SHA-256. M1 = 64-bit DCT pHash (Hamming <= 10). M2 = pHash candidates + ORB/RANSAC verification.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

SEED = 20261212
EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
M1_T = 10
M2_LOOSE = 16
M2_KNN = 8
ORB_N = 1500
MAX_SIDE = 800
RATIO = 0.75
REPROJ = 5.0
MIN_INLIERS = 40
MIN_INLIER_FRAC = 0.30
DET_RANGE = (0.2, 5.0)


def load_gray(path: Path) -> np.ndarray | None:
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
    return img


def phash(gray: np.ndarray) -> int:
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    dct = cv2.dct(small)[:8, :8].flatten()[1:]  # drop DC -> 63 coefficients
    bits = dct > np.median(dct)
    value = 0
    for b in bits:
        value = (value << 1) | int(b)
    return value


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def resize_max(gray: np.ndarray, max_side: int = MAX_SIDE) -> np.ndarray:
    h, w = gray.shape[:2]
    s = max_side / max(h, w)
    if s >= 1:
        return gray
    return cv2.resize(gray, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)


_ORB = None


def orb_features(gray: np.ndarray):
    global _ORB
    if _ORB is None:
        _ORB = cv2.ORB_create(nfeatures=ORB_N)
    return _ORB.detectAndCompute(resize_max(gray), None)


def verify(fa, fb) -> tuple[bool, int, float]:
    """Geometric verification. Returns (flag, inliers, inlier_fraction)."""
    ka, da = fa
    kb, db = fb
    if da is None or db is None or len(ka) < 8 or len(kb) < 8:
        return False, 0, 0.0
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    pairs = matcher.knnMatch(da, db, k=2)
    good = [m for m_n in pairs if len(m_n) == 2 for m, n in [m_n] if m.distance < RATIO * n.distance]
    if len(good) < 8:
        return False, 0, 0.0
    src = np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, REPROJ)
    if H is None or mask is None:
        return False, 0, 0.0
    inliers = int(mask.sum())
    frac = inliers / len(good)
    det = abs(float(np.linalg.det(H[:2, :2])))
    ok = inliers >= MIN_INLIERS and frac >= MIN_INLIER_FRAC and DET_RANGE[0] <= det <= DET_RANGE[1]
    return ok, inliers, frac


@dataclass
class Item:
    key: str
    sha: str
    ph: int
    feats: object


def index_images(paths: list[Path], extra: dict[str, np.ndarray] | None = None) -> list[Item]:
    items = []
    for p in paths:
        gray = load_gray(p)
        if gray is None:
            continue
        items.append(Item(p.name, hashlib.sha256(p.read_bytes()).hexdigest(), phash(gray), orb_features(gray)))
    for key, gray in (extra or {}).items():
        ok, enc = cv2.imencode(".jpg", gray)
        items.append(Item(key, hashlib.sha256(enc.tobytes()).hexdigest(), phash(gray), orb_features(gray)))
    return items


def candidate_pairs(items: list[Item]) -> set[tuple[int, int]]:
    hashes = np.array([it.ph for it in items], dtype=np.uint64)
    out: set[tuple[int, int]] = set()
    for i, it in enumerate(items):
        x = np.bitwise_xor(hashes, np.uint64(it.ph))
        d = np.array([bin(int(v)).count("1") for v in x])
        d[i] = 999
        near = set(np.argsort(d, kind="stable")[:M2_KNN].tolist()) | set(np.nonzero(d <= M2_LOOSE)[0].tolist())
        for j in near:
            out.add((min(i, j), max(i, j)))
    return out


def run_m2(items: list[Item]) -> dict[tuple[int, int], dict]:
    res = {}
    for i, j in sorted(candidate_pairs(items)):
        a, b = items[i], items[j]
        flag, inl, frac = verify(a.feats, b.feats)
        res[(i, j)] = dict(hamming=hamming(a.ph, b.ph), m1=hamming(a.ph, b.ph) <= M1_T, m2=flag,
                           inliers=inl, frac=round(frac, 3), b0=a.sha == b.sha)
    return res


def rescan(gray: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = gray.shape
    c = [rng.uniform(0.02, 0.08) for _ in range(4)]
    img = gray[int(h * c[0]): h - int(h * c[1]), int(w * c[2]): w - int(w * c[3])]
    s = rng.uniform(0.5, 0.9)
    img = cv2.resize(img, (max(16, int(img.shape[1] * s)), max(16, int(img.shape[0] * s))), interpolation=cv2.INTER_AREA)
    ang = rng.uniform(-3, 3)
    M = cv2.getRotationMatrix2D((img.shape[1] / 2, img.shape[0] / 2), ang, 1.0)
    img = cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REPLICATE)
    g = rng.uniform(0.8, 1.25)
    k = rng.uniform(0.85, 1.15)
    f = np.clip(((img / 255.0) ** g - 0.5) * k + 0.5, 0, 1) * 255
    img = f.astype(np.uint8)
    rng.random()  # grayscale draw (inputs are already grayscale; draw kept for a fixed RNG stream)
    q = rng.randint(55, 85)
    ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)


def main(root: str, out: str) -> None:
    rootp, outp = Path(root), Path(out)
    paths = sorted(p for p in rootp.iterdir() if p.is_file() and p.suffix.lower() in EXTS)
    rng = random.Random(SEED)
    sample = rng.sample(paths, 150)
    synth = {f"SYN::{p.name}": rescan(load_gray(p), rng) for p in sample}
    items = index_images(paths, synth)
    keys = [it.key for it in items]
    pos = {k: i for i, k in enumerate(keys)}
    pairs = run_m2(items)

    # Synthetic recall: (original, rescan) pairs; B0 by sha equality, M1/M2 from the candidate run.
    syn = {"n": 0, "b0": 0, "m1": 0, "m2": 0}
    for p in sample:
        i, j = pos.get(p.name), pos.get(f"SYN::{p.name}")
        if i is None or j is None:
            continue
        syn["n"] += 1
        r = pairs.get((min(i, j), max(i, j)))
        syn["b0"] += int(items[i].sha == items[j].sha)
        syn["m1"] += int(hamming(items[i].ph, items[j].ph) <= M1_T)
        syn["m2"] += int(bool(r and r["m2"]))

    real_n = sum(1 for k in keys if not k.startswith("SYN::"))
    real = {k: v for k, v in pairs.items() if not keys[k[0]].startswith("SYN::") and not keys[k[1]].startswith("SYN::")}
    b0_groups = {}
    for it in items[:real_n]:
        b0_groups.setdefault(it.sha, []).append(it.key)
    b0_dupes = sum(len(v) * (len(v) - 1) // 2 for v in b0_groups.values())

    # Random-pair control (amendment A1): count M2/M1 flags on 3000 random distinct real pairs.
    crng = random.Random(SEED + 1)
    ctrl, seen = [], set()
    while len(ctrl) < 3000:
        i, j = sorted(crng.sample(range(real_n), 2))
        if (i, j) in seen:
            continue
        seen.add((i, j))
        flag, inl, frac = verify(items[i].feats, items[j].feats)
        ctrl.append(dict(i=keys[i], j=keys[j], m1=hamming(items[i].ph, items[j].ph) <= M1_T, m2=flag, inliers=inl))

    m2_real = [(keys[i], keys[j], v) for (i, j), v in real.items() if v["m2"] and not v["b0"]]
    hard_neg = [(keys[i], keys[j], v) for (i, j), v in real.items() if not v["m2"] and v["hamming"] <= M2_LOOSE and not v["b0"]]
    summary = dict(indexed=real_n, decoded_total=len(items), synthetic=syn, b0_identical_pairs=b0_dupes,
                   real_candidates=len(real), m2_flags_beyond_b0=len(m2_real),
                   m1_flags_beyond_b0=sum(1 for v in real.values() if v["m1"] and not v["b0"]),
                   hard_negatives=len(hard_neg), control_m2_flags=sum(c["m2"] for c in ctrl),
                   control_m1_flags=sum(c["m1"] for c in ctrl))
    outp.mkdir(parents=True, exist_ok=True)
    (outp / "summary.json").write_text(json.dumps(summary, indent=2))
    (outp / "m2_pairs.json").write_text(json.dumps([dict(a=a, b=b, **v) for a, b, v in m2_real], indent=1))
    (outp / "hard_negatives.json").write_text(json.dumps([dict(a=a, b=b, **v) for a, b, v in hard_neg], indent=1))
    (outp / "controls.json").write_text(json.dumps(ctrl, indent=1))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
