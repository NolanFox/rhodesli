"""Offline aligned-face cache for recognition experiments (photo-intel campaign, 2026-12-08).

Re-detects every stored face in its source image with the production detector
(InsightFace det_10g, det_size 640), matches the detection to the stored bbox by
IoU, and records the 5-point landmarks plus a 112x112 ArcFace-aligned crop.
Experiments then run on identical aligned crops, so a recognizer or test-time
change is compared under the same detection and alignment.

Read-only with respect to the archive: it reads embeddings.npy and source
images, and writes only the cache file it is given. Never imported by app/.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

UNMATCHED_IOU = 0.3


@dataclass
class CacheRow:
    face_index: int
    status: str  # "full_image" | "local_window" | "no_detection"
    iou: float
    det_score: float
    kps: np.ndarray | None


def bbox_iou(a, b) -> float:
    ax1, ay1, ax2, ay2 = [float(v) for v in a]
    bx1, by1, bx2, by2 = [float(v) for v in b]
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def match_detections(stored_bboxes, det_bboxes, min_iou: float = UNMATCHED_IOU):
    """Greedy one-to-one IoU matching. Returns {stored_idx: (det_idx, iou)}."""
    pairs = []
    for i, sb in enumerate(stored_bboxes):
        for j, db in enumerate(det_bboxes):
            iou = bbox_iou(sb, db)
            if iou >= min_iou:
                pairs.append((iou, i, j))
    pairs.sort(reverse=True)
    used_s, used_d, out = set(), set(), {}
    for iou, i, j in pairs:
        if i in used_s or j in used_d:
            continue
        used_s.add(i)
        used_d.add(j)
        out[i] = (j, iou)
    return out


def resolve_image_path(entry: dict, repo_root: Path, basename_index: dict[str, str]) -> str | None:
    fp = entry.get("filepath")
    if fp:
        p = Path(fp)
        if not p.is_absolute():
            p = repo_root / p
        if p.exists():
            return str(p)
    for key in (entry.get("filename"), os.path.basename(fp or "")):
        if key and key in basename_index:
            return basename_index[key]
    return None


def build_basename_index(roots: list[Path]) -> dict[str, str]:
    index: dict[str, str] = {}
    for root in roots:
        if not root.exists():
            continue
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                index.setdefault(name, os.path.join(dirpath, name))
    return index


def build_cache(embeddings_path: Path, repo_root: Path, out_path: Path, *, limit: int | None = None) -> dict:
    """Detect, align and embed every stored face. Returns summary counts."""
    import cv2
    from insightface.model_zoo import get_model
    from insightface.utils.face_align import norm_crop

    model_dir = Path.home() / ".insightface" / "models" / "buffalo_l"
    detector = get_model(str(model_dir / "det_10g.onnx"), providers=["CPUExecutionProvider"])
    detector.prepare(ctx_id=-1, input_size=(640, 640), det_thresh=0.3)
    recognizer = get_model(str(model_dir / "w600k_r50.onnx"), providers=["CPUExecutionProvider"])
    recognizer.prepare(ctx_id=-1)

    entries = np.load(embeddings_path, allow_pickle=True)
    if limit:
        entries = entries[:limit]
    basename_index = build_basename_index([repo_root / "raw_photos", repo_root / "uploads"])

    by_image: dict[str, list[int]] = {}
    unresolved = []
    for i, e in enumerate(entries):
        path = resolve_image_path(e, repo_root, basename_index)
        if path is None:
            unresolved.append(i)
            continue
        by_image.setdefault(path, []).append(i)

    n = len(entries)
    crops = np.zeros((n, 112, 112, 3), dtype=np.uint8)
    kps_all = np.full((n, 5, 2), np.nan, dtype=np.float32)
    status = np.array(["no_detection"] * n, dtype=object)
    iou_all = np.zeros(n, dtype=np.float32)
    det_new = np.zeros(n, dtype=np.float32)

    for path, idxs in by_image.items():
        img = cv2.imread(path)
        if img is None:
            continue
        stored = [entries[i]["bbox"] for i in idxs]
        bboxes, kpss = detector.detect(img, max_num=0, metric="default")
        matched = match_detections(stored, [b[:4] for b in bboxes]) if len(bboxes) else {}
        for local, gi in enumerate(idxs):
            if local in matched:
                j, iou = matched[local]
                kps, det, st = kpss[j], float(bboxes[j][4]), "full_image"
            else:
                # Local-window retry around the stored bbox (small/peripheral faces).
                x1, y1, x2, y2 = [float(v) for v in stored[local]]
                w, h = x2 - x1, y2 - y1
                pad = max(w, h)
                X1, Y1 = int(max(0, x1 - pad)), int(max(0, y1 - pad))
                X2, Y2 = int(min(img.shape[1], x2 + pad)), int(min(img.shape[0], y2 + pad))
                window = img[Y1:Y2, X1:X2]
                kps = None
                if window.size:
                    wb, wk = detector.detect(window, max_num=0, metric="default")
                    if len(wb):
                        shifted = [[b[0] + X1, b[1] + Y1, b[2] + X1, b[3] + Y1] for b in wb]
                        m = match_detections([stored[local]], shifted)
                        if 0 in m:
                            j, iou = m[0]
                            kps = wk[j] + np.array([X1, Y1], dtype=np.float32)
                            det, st = float(wb[j][4]), "local_window"
                if kps is None:
                    continue
            kps_all[gi] = kps
            crops[gi] = norm_crop(img, kps, image_size=112)
            status[gi] = st
            iou_all[gi] = iou
            det_new[gi] = det

    ok = np.where(status != "no_detection")[0]
    emb = np.zeros((n, 512), dtype=np.float32)
    emb_flip = np.zeros((n, 512), dtype=np.float32)
    raw_norm = np.zeros(n, dtype=np.float32)
    for start in range(0, len(ok), 64):
        batch = ok[start:start + 64]
        imgs = [crops[i] for i in batch]
        feats = recognizer.get_feat(imgs)
        feats_f = recognizer.get_feat([im[:, ::-1, :].copy() for im in imgs])
        for k, gi in enumerate(batch):
            raw_norm[gi] = np.linalg.norm(feats[k])
            emb[gi] = feats[k] / max(np.linalg.norm(feats[k]), 1e-8)
            emb_flip[gi] = feats_f[k] / max(np.linalg.norm(feats_f[k]), 1e-8)

    from core.embeddings_io import generate_face_id

    counts: dict[str, int] = {}
    face_ids = []
    for e in entries:
        k = counts.get(e["filename"], 0)
        counts[e["filename"]] = k + 1
        face_ids.append(e.get("face_id") or generate_face_id(e["filename"], k))
    np.savez_compressed(
        out_path, face_ids=np.array(face_ids, dtype=str), crops=crops, kps=kps_all, status=status.astype(str), iou=iou_all,
        det_score_new=det_new, emb_r50=emb, emb_r50_flip=emb_flip, raw_norm_r50=raw_norm,
    )
    counts = {s: int((status == s).sum()) for s in ("full_image", "local_window", "no_detection")}
    counts["unresolved_image"] = len(unresolved)
    counts["total"] = n
    return counts


if __name__ == "__main__":  # pragma: no cover - CLI entry
    import argparse
    import json

    ap = argparse.ArgumentParser()
    ap.add_argument("--embeddings", required=True)
    ap.add_argument("--repo-root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    assert_safe_output(args.out, inputs=[args.embeddings], protected_dirs=[Path(args.embeddings).parent])
    print(json.dumps(build_cache(Path(args.embeddings), Path(args.repo_root), Path(args.out), limit=args.limit)))


def apparent_ages(embeddings_path: Path, repo_root: Path, rows: list[int]) -> np.ndarray:
    """InsightFace genderage apparent age for selected rows (NaN when unreadable).

    Uses the attribute head's own bbox-centred crop from the original image, as
    InsightFace does at inference. Apparent age is a model estimate: it defines
    evaluation slices only, never an identity or a documented age.
    """
    import cv2
    from insightface.app.common import Face
    from insightface.model_zoo import get_model

    model = get_model(str(Path.home() / ".insightface" / "models" / "buffalo_l" / "genderage.onnx"),
                      providers=["CPUExecutionProvider"])
    model.prepare(ctx_id=-1)
    entries = np.load(embeddings_path, allow_pickle=True)
    index = build_basename_index([repo_root / "raw_photos", repo_root / "uploads"])
    out = np.full(len(entries), np.nan, dtype=np.float32)
    by_image: dict[str, list[int]] = {}
    for i in rows:
        path = resolve_image_path(entries[i], repo_root, index)
        if path:
            by_image.setdefault(path, []).append(i)
    for path, idxs in by_image.items():
        img = cv2.imread(path)
        if img is None:
            continue
        for i in idxs:
            face = Face(bbox=np.asarray(entries[i]["bbox"], dtype=np.float32))
            _gender, age = model.get(img, face)
            out[i] = float(age)
    return out
