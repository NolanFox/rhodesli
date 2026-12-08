"""Detection-only recall experiment (photo-intel campaign, 2026-12-08).

Measures whether the production SCRFD detector (det_10g, det_size 640) misses
faces on scanned historical photos, compared with a larger det_size and a
tiled pass. Detection only: no recognition model, no embeddings, no identity
fields are read or written. Stored boxes come from embeddings.npy (bbox and
filename only).
"""

from __future__ import annotations

import random
from collections import defaultdict
from pathlib import Path

import numpy as np

from rhodesli_ml.evaluation.face_crop_cache import bbox_iou, resolve_image_path, build_basename_index

WIDTH_BINS = [("<32", 0, 32), ("32-48", 32, 48), ("48-96", 48, 96), (">=96", 96, float("inf"))]


# ---------- pure functions ----------

def width_bin(w: float) -> str:
    for name, lo, hi in WIDTH_BINS:
        if lo <= w < hi:
            return name
    return WIDTH_BINS[-1][0]


def tile_windows(width: int, height: int, overlap: float = 0.25, grid: int = 2):
    """Return grid x grid windows (x1,y1,x2,y2 ints) covering the image, adjacent tiles overlapping
    by `overlap` of the tile size."""
    # grid tiles of size t with step s = t*(1-overlap): t + (grid-1)*s = size
    f = 1 + (grid - 1) * (1 - overlap)
    tw, th = width / f, height / f
    sw, sh = tw * (1 - overlap), th * (1 - overlap)
    out = []
    for r in range(grid):
        for c in range(grid):
            x1, y1 = c * sw, r * sh
            x2, y2 = min(width, x1 + tw), min(height, y1 + th)
            out.append((int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2))))
    return out


def tile_to_full(boxes, window, scale: float):
    """Map boxes (N,>=4, in the resized tile's pixels) back to full-image coordinates.
    `scale` is resized_tile_px / original_tile_px. Extra columns (score) are kept."""
    b = np.array(boxes, dtype=np.float64).reshape(-1, np.shape(boxes)[-1] if len(boxes) else 5)
    if len(b) == 0:
        return b
    out = b.copy()
    out[:, [0, 2]] = b[:, [0, 2]] / scale + window[0]
    out[:, [1, 3]] = b[:, [1, 3]] / scale + window[1]
    return out


def nms(boxes, iou_thresh: float = 0.4):
    """Greedy NMS over rows (x1,y1,x2,y2,score). Returns kept rows sorted by score desc."""
    b = np.array(boxes, dtype=np.float64).reshape(-1, 5)
    order = np.argsort(-b[:, 4], kind="stable")
    kept = []
    for i in order:
        if all(bbox_iou(b[i, :4], b[k, :4]) < iou_thresh for k in kept):
            kept.append(i)
    return b[kept]


def match_stored(stored, dets, min_iou: float):
    """Greedy one-to-one match. Returns set of matched stored indices."""
    pairs = sorted(((bbox_iou(s, d[:4]), i, j) for i, s in enumerate(stored) for j, d in enumerate(dets)), reverse=True)
    us, ud, out = set(), set(), set()
    for iou, i, j in pairs:
        if iou < min_iou:
            break
        if i in us or j in ud:
            continue
        us.add(i); ud.add(j); out.add(i)
    return out


def new_detections(stored, dets, overlap_iou: float = 0.2):
    """Detections with IoU < overlap_iou against every stored box."""
    return [d for d in dets if all(bbox_iou(s, d[:4]) < overlap_iou for s in stored)]


def stratified_sample(photos: dict, n: int, seed: int = 17, dense_min: int = 6, dense_cap: int = 80):
    """photos: {key: {'collection': str, 'n_faces': int}}. Deterministic sample of n keys:
    up to dense_cap photos with >= dense_min faces, rest stratified by collection."""
    rng = random.Random(seed)
    keys = sorted(photos)
    dense = [k for k in keys if photos[k]["n_faces"] >= dense_min]
    rng.shuffle(dense)
    chosen = dense[: min(dense_cap, n)]
    cs = set(chosen)
    rest = [k for k in keys if k not in cs]
    need = n - len(chosen)
    by_col = defaultdict(list)
    for k in rest:
        by_col[photos[k]["collection"]].append(k)
    for v in by_col.values():
        rng.shuffle(v)
    total = sum(len(v) for v in by_col.values())
    if need > 0 and total:
        quotas = {c: min(len(v), max(1, round(need * len(v) / total))) for c, v in by_col.items()}
        # trim/extend to hit need exactly
        cols = sorted(quotas)
        while sum(quotas.values()) > need:
            c = max(cols, key=lambda c: quotas[c])
            quotas[c] -= 1
        while sum(quotas.values()) < need:
            cand = [c for c in cols if quotas[c] < len(by_col[c])]
            if not cand:
                break
            c = max(cand, key=lambda c: len(by_col[c]) - quotas[c])
            quotas[c] += 1
        for c in cols:
            chosen += by_col[c][: quotas[c]]
    return chosen


# ---------- detector wrappers (need cv2/insightface) ----------

def load_detector(det_size: int, threads: int = 4, thresh: float = 0.3):
    import onnxruntime as ort
    from insightface.model_zoo import get_model

    path = str(Path.home() / ".insightface/models/buffalo_l/det_10g.onnx")
    det = get_model(path, providers=["CPUExecutionProvider"])
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    det.session = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
    det.prepare(ctx_id=-1, input_size=(det_size, det_size), det_thresh=thresh)
    return det


def detect_plain(det, img):
    b, _ = det.detect(img, max_num=0, metric="default")
    return np.array(b, dtype=np.float64).reshape(-1, 5)


def detect_tiled(det, img, size: int = 640, overlap: float = 0.25, nms_iou: float = 0.4):
    import cv2

    h, w = img.shape[:2]
    all_b = [detect_plain(det, img)]
    for win in tile_windows(w, h, overlap):
        crop = img[win[1]:win[3], win[0]:win[2]]
        if crop.size == 0:
            continue
        scale = size / max(crop.shape[:2])
        rs = cv2.resize(crop, (max(1, int(round(crop.shape[1] * scale))), max(1, int(round(crop.shape[0] * scale)))))
        b = detect_plain(det, rs)
        if len(b):
            all_b.append(tile_to_full(b, win, scale))
    merged = np.concatenate([a for a in all_b if len(a)], axis=0) if any(len(a) for a in all_b) else np.zeros((0, 5))
    return nms(merged, nms_iou) if len(merged) else merged


def load_sample_inputs(embeddings_path: Path, photo_index_path: Path, repo_root: Path):
    """Returns {key: {'path','collection','n_faces','stored':[bbox,...]}} (bbox+filename only)."""
    import json

    entries = np.load(embeddings_path, allow_pickle=True)
    pi = json.load(open(photo_index_path))["photos"]
    col_by_base = {Path(v.get("path", "")).name: v.get("collection", "?") for v in pi.values()}
    bidx = build_basename_index([repo_root / "raw_photos", repo_root / "uploads"])
    out = {}
    for e in entries:
        p = resolve_image_path(e, repo_root, bidx)
        if p is None:
            continue
        d = out.setdefault(p, {"path": p, "collection": col_by_base.get(Path(p).name, "?"), "stored": []})
        d["stored"].append([float(v) for v in e["bbox"]])
    for d in out.values():
        d["n_faces"] = len(d["stored"])
    return out
