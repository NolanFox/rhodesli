#!/usr/bin/env python3
"""CLI: detection-only recall experiment. Run under nice with the rhodesli venv."""
import argparse, json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from rhodesli_ml.evaluation import detection_recall as dr

CFGS = {"A": ("plain", 640), "B": ("plain", 1024), "C": ("tiled", 640)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--repo-root", default=".", help="repo checkout holding data/ and raw_photos/ (read-only)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--configs", default="ABC")
    a = ap.parse_args()
    import cv2
    root = Path(a.repo_root)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    photos = dr.load_sample_inputs(root / "data/embeddings.npy", root / "data/photo_index.json", root)
    keys = dr.stratified_sample(photos, a.n, a.seed)
    print(f"sample {len(keys)} of {len(photos)} photos", flush=True)
    raw = {}  # cfg -> key -> dets(N,5)
    times = {}
    for cfg in a.configs:
        mode, size = CFGS[cfg]
        det = dr.load_detector(size, a.threads, 0.3)
        raw[cfg] = {}
        t0 = time.time()
        for i, k in enumerate(keys):
            img = cv2.imread(k)
            if img is None:
                continue
            raw[cfg][k] = (dr.detect_tiled(det, img) if mode == "tiled" else dr.detect_plain(det, img))
            if i % 25 == 0:
                print(cfg, i, f"{time.time()-t0:.0f}s", flush=True)
        times[cfg] = time.time() - t0
    res = {"n_photos": len(keys), "seed": a.seed, "configs": {}}
    new_all = []
    for cfg in a.configs:
        tot = {"stored": 0}
        for thr in (0.5, 0.3):
            bins = {n: [0, 0] for n, _, _ in dr.WIDTH_BINS}
            m = 0; n_stored = 0
            for k, dets in raw[cfg].items():
                st = photos[k]["stored"]
                d = dets[dets[:, 4] >= thr] if len(dets) else dets
                got = dr.match_stored(st, d, 0.4)
                n_stored += len(st); m += len(got)
                for i, s in enumerate(st):
                    b = dr.width_bin(s[2] - s[0]); bins[b][1] += 1; bins[b][0] += int(i in got)
            res.setdefault("configs", {}).setdefault(cfg, {})[f"refind_thresh_{thr}"] = {
                "overall": [m, n_stored, m / max(1, n_stored)],
                "by_width": {b: [v[0], v[1], v[0] / max(1, v[1])] for b, v in bins.items()}}
        nd = {}
        for sc in (0.6, 0.8):
            ws = []
            for k, dets in raw[cfg].items():
                d = dets[dets[:, 4] >= sc] if len(dets) else dets
                for x in dr.new_detections(photos[k]["stored"], d):
                    ws.append(float(x[2] - x[0]))
                    if sc == 0.6:
                        new_all.append({"photo": os.path.basename(k), "box": [float(v) for v in x[:4]], "score": float(x[4]), "config": cfg})
            nd[f"score_ge_{sc}"] = {"count": len(ws), "width_bins": {n: sum(1 for w in ws if dr.width_bin(w) == n) for n, _, _ in dr.WIDTH_BINS},
                                    "width_median": float(np.median(ws)) if ws else None}
        res["configs"][cfg]["new_detections"] = nd
        res["configs"][cfg]["wall_s"] = times[cfg]
        res["configs"][cfg]["sec_per_image"] = times[cfg] / max(1, len(raw[cfg]))
    json.dump(res, open(out / "receipt.json", "w"), indent=1)
    cands = [x for x in new_all if x["config"] == ("C" if "C" in a.configs else a.configs[-1])]
    import random
    random.Random(a.seed).shuffle(cands)
    cands = cands[:40]
    for n, c in enumerate(cands, 1):
        c["n"] = n
    json.dump(cands, open(out / "new_detections.json", "w"), indent=1)
    tiles = []
    for c in cands:
        img = cv2.imread(c["path"]); h, w = img.shape[:2]
        x1, y1, x2, y2 = c["box"]; pw, ph = 0.3 * (x2 - x1), 0.3 * (y2 - y1)
        crop = img[max(0, int(y1 - ph)):min(h, int(y2 + ph)), max(0, int(x1 - pw)):min(w, int(x2 + pw))]
        t = cv2.resize(crop, (200, 200)); cv2.putText(t, f"{c['n']} {c['score']:.2f}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        tiles.append(t)
    if tiles:
        cols = 8; rows = (len(tiles) + cols - 1) // cols
        sheet = np.zeros((rows * 200, cols * 200, 3), np.uint8)
        for i, t in enumerate(tiles):
            sheet[(i // cols) * 200:(i // cols + 1) * 200, (i % cols) * 200:(i % cols + 1) * 200] = t
        cv2.imwrite(str(out / "new_detections_sheet.jpg"), sheet)
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
