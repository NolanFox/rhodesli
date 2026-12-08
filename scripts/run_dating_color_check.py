#!/usr/bin/env python3
"""Non-biometric sanity check of photo-dating estimates against print color (photo-intel phase 2).

Color (chromogenic) snapshot prints were rare before the 1950s and became the norm for
family snapshots from the mid-1960s, so a COLOR print with an estimated capture year
well before 1955 is suspicious (not impossible: hand tinting, later color copies).
This script measures colorfulness per photo from pixels only (Hasler and Suesstrunk
2003 metric plus hue spread, which separates real color from monochrome sepia toning)
and cross-tabulates it with each dating source's estimate.

  python scripts/run_dating_color_check.py --data DATA_DIR --photos PHOTOS_DIR \
      --coral coral_photo_years.json --out receipt.json

Reads only; never touches faces, embeddings or identities.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np


def colorfulness(rgb: np.ndarray) -> dict:
    """Hasler-Suesstrunk colorfulness and circular hue spread of chromatic pixels."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    rg, yb = r - g, 0.5 * (r + g) - b
    m = float(np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean()))
    mx, mn = rgb.max(axis=2).astype(np.float64), rgb.min(axis=2).astype(np.float64)
    chroma = mx - mn
    mask = chroma > 25  # pixels with visible chroma
    if mask.sum() < 50:
        return {"colorfulness": m, "hue_spread": 0.0, "chromatic_frac": float(mask.mean())}
    hue = np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)[mask]
    resultant = np.hypot(np.cos(hue).mean(), np.sin(hue).mean())  # 1 = one hue (sepia), 0 = spread
    return {"colorfulness": m, "hue_spread": float(1 - resultant), "chromatic_frac": float(mask.mean())}


def is_color(stats: dict, *, min_colorfulness: float = 20.0, min_spread: float = 0.15) -> bool:
    """Monochrome and sepia-toned prints have low colorfulness or a single dominant hue."""
    return stats["colorfulness"] >= min_colorfulness and stats["hue_spread"] >= min_spread


def main() -> None:
    from PIL import Image

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--photos", required=True, type=Path)
    ap.add_argument("--coral", type=Path, help="offline CORAL estimates {photo_key: {expected_year}}")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    if args.out.resolve().is_relative_to(args.data.resolve()):
        raise SystemExit("refusing to write inside the data directory")

    photos = json.loads((args.data / "photo_index.json").read_text())["photos"]
    labels = {lab["photo_id"]: lab for lab in json.loads((args.data / "date_labels.json").read_text())["labels"]}
    coral = json.loads(args.coral.read_text()) if args.coral else {}

    rows = []
    for key, p in photos.items():
        path = args.photos / os.path.basename(p["path"])
        if not path.exists():
            continue
        im = Image.open(path).convert("RGB")
        im.thumbnail((256, 256))
        stats = colorfulness(np.asarray(im))
        h = hashlib.sha256(os.path.basename(p["path"]).encode()).hexdigest()[:16]
        lab = labels.get(key) or labels.get(h) or {}
        rows.append({
            "key": key, "collection": p.get("collection", ""), **stats, "color": is_color(stats),
            "gemini_year": lab.get("best_year_estimate"), "gemini_is_color": lab.get("is_color"),
            "coral_year": (coral.get(key) or {}).get("expected_year"),
        })

    def summarize(subset, field):
        dated = [r for r in subset if r[field] is not None]
        color = [r for r in dated if r["color"]]
        early = [r for r in color if r[field] < 1955]
        return {"dated": len(dated), "color_dated": len(color), "color_before_1955": len(early),
                "share_color_before_1955": round(len(early) / len(color), 3) if color else None,
                "median_year_color": float(np.median([r[field] for r in color])) if color else None,
                "median_year_mono": float(np.median([r[field] for r in dated if not r["color"]])) if dated else None}

    def scan_kind(key):  # scan-code in Fox filenames: _p_ = print, _s_ = slide
        import re as _re

        m = _re.search(r"_\d{5}_([ps])_", key)
        return {"p": "print", "s": "slide"}.get(m.group(1)) if m else "other"

    by_kind = {k: summarize([r for r in rows if scan_kind(r["key"]) == k], "coral_year") for k in ("print", "slide", "other")}
    gem_flag = [r for r in rows if r["gemini_is_color"] is not None]
    agree = sum(1 for r in gem_flag if bool(r["gemini_is_color"]) == r["color"])
    fox = [r for r in rows if "Fox" in r["collection"]]
    receipt = {
        "photos_measured": len(rows),
        "color_photos": sum(r["color"] for r in rows),
        "gemini_color_flag_agreement": {"n": len(gem_flag), "agree": agree,
                                        "pixel_color_but_gemini_bw": sum(1 for r in gem_flag if r["color"] and not r["gemini_is_color"]),
                                        "pixel_bw_but_gemini_color": sum(1 for r in gem_flag if not r["color"] and r["gemini_is_color"])},
        "coral_all": summarize(rows, "coral_year"),
        "coral_fox_collections": summarize(fox, "coral_year"),
        "coral_by_scan_kind": by_kind,
        "gemini_all": summarize(rows, "gemini_year"),
        "thresholds": {"min_colorfulness": 20.0, "min_hue_spread": 0.15, "early_year": 1955},
        "examples_color_coral_before_1950": sorted(
            [{"key": r["key"][:40], "coral": r["coral_year"], "colorfulness": round(r["colorfulness"], 1)}
             for r in rows if r["color"] and r["coral_year"] is not None and r["coral_year"] < 1950],
            key=lambda x: x["coral"])[:12],
    }
    args.out.write_text(json.dumps({"receipt": receipt, "rows": rows}, indent=1))
    print(json.dumps(receipt, indent=1))


if __name__ == "__main__":
    main()
