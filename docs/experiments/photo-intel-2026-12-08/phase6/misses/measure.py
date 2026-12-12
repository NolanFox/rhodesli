"""Offline missed-print audit. All arguments are local paths.

python measure.py PRIVATE_DIR --run PRIOR_DIR PRIOR_PRINT_KEY RAW_DIR
python measure.py PRIVATE_DIR --lock

Only the second command emits an aggregate lock to stdout. Never distribute
anything except sheets/ and INSTRUCTIONS.md to the independent readers.
"""
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import tempfile

import cv2
import numpy as np
import PIL
from PIL import Image

HERE = Path(__file__).resolve().parent
PRINT = HERE.parent / "print"
DENSE = "25fb180af8c43ba3dff71c639cc0c49c48a26ac371c9e07cc4929b5dc03faa16"
PACKET_SEED, FIT_SEED = 2026122603, 2026122604
THRESHOLD = 0.275
PRIVATE = ("predictions.json", "key.json", "manifest.json", "INSTRUCTIONS.md")
INSTRUCTIONS = """Judge every pair of whole images independently, top to bottom on each sheet.
Use just the supplied sheets. Each code belongs to the two images beneath it.
Do not identify or compare people, transcribe text, consult outside sources or
share material. Use whole-image composition and scene details. Choose one label.

- SAME_PRINT means one underlying exposure or image, allowing rescan, tone or crop changes.
- SAME_SITTING means distinct exposures on the same occasion.
- DIFFERENT includes distinct completed copies of a shared form.
- UNSURE means overlap or detail is too ambiguous to decide.

Return only a JSON array of objects with exactly two string fields, "id" and
"label". Copy each code exactly once and use one of the four labels above.
Do not add notes or explanations.
"""


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


frame = module(HERE / "frame.py")
packet = module(PRINT / "packet.py")
dense = module(PRINT / "dense.py")
check = frame.check


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def reference(path):
    data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE) if data.size else None
    check(image is not None, "Incomplete image decode")
    return dense._resize(image)


def rescan(image):
    h, w = image.shape
    y, x = int(.05 * h), int(.05 * w)
    trimmed = image[y:h-y, x:w-x]
    size = tuple(round(.8 * v) for v in trimmed.shape[::-1])
    small = cv2.resize(trimmed, size, interpolation=cv2.INTER_AREA)
    corrected = (255 * (small.astype(np.float64) / 255) ** .9).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", corrected, [cv2.IMWRITE_JPEG_QUALITY, 80])
    check(ok, "Rescan encode failed")
    return encoded.tobytes()


def features(image):
    points, desc = cv2.SIFT_create(nfeatures=1500).detectAndCompute(image, None)
    if desc is not None:
        desc = np.sqrt(desc / np.maximum(desc.sum(axis=1, keepdims=True), 1e-12))
    return image, np.float32([p.pt for p in points]), desc


def valid(matrix, inliers, fraction):
    if matrix is None or not np.isfinite(matrix).all() or inliers < 40 or fraction < .30:
        return False
    try:
        return bool(np.isfinite(np.linalg.inv(matrix)).all()
                    and .2 <= abs(np.linalg.det(matrix[:2, :2])) <= 5)
    except np.linalg.LinAlgError:
        return False


def fit(first, second):
    a, pa, da = first
    b, pb, db = second
    result = dict(geometry=False, tiles=0, score=None, candidate=False)
    if min(len(pa), len(pb)) < 8:
        return result
    matches = cv2.BFMatcher(cv2.NORM_L2).knnMatch(da, db, k=2)
    good = [m for m, n in matches if m.distance < .75 * n.distance]
    if len(good) < 8:
        return result
    src = pa[[m.queryIdx for m in good]]
    dst = pb[[m.trainIdx for m in good]]
    cv2.setRNGSeed(FIT_SEED)
    matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5)
    if mask is None or not valid(matrix, int(mask.sum()), float(mask.mean())):
        return result
    evidence = dense._aligned(a, b, matrix)
    tiles, score = int(evidence["tiles"]), evidence["score"]
    return dict(geometry=True, tiles=tiles, score=score if tiles >= 8 else None,
                candidate=tiles >= 8 and score >= THRESHOLD)


def verify_packet(out):
    key = read(out / "key.json")
    manifest = read(out / "manifest.json")
    check(all(not r.keys() & {"candidate", "geometry", "score", "tiles", "m1", "incumbent"}
              for r in key), "Predictions must stay separate from the packet key")
    ids = [r["id"] for r in key]
    check(len(ids) == len(set(ids)) == 150 and all(
        len(i) == 8 and set(i) <= set(packet.ALPHABET) for i in ids), "Invalid codes")
    pages = manifest["sheets"]
    check(manifest["mode"] == "pair" and len(pages) == 50
          and len(list((out / "sheets").iterdir())) == 50, "Incorrect packet size")
    for i, page in enumerate(pages):
        name = f"sheet-{i+1:03d}.jpg"
        path = out / "sheets" / name
        check(page["sheet"] == name and page["ids"] == ids[3*i:3*i+3]
              and all(r["sheet"] == name for r in key[3*i:3*i+3])
              and digest(path) == page["sha256"], "Manifest mismatch")
        with Image.open(path) as image:
            image.load()
            check(image.format == "JPEG" and max(image.size) == 1600 and not image.getexif()
                  and all(marker == "APP0" and data.startswith(b"JFIF")
                          for marker, data in image.applist), "Unexpected sheet metadata or dimensions")
    return key


def run(out, prior, print_key, raw):
    raw = raw.resolve(strict=True)
    packet._destination(out / "sheets", raw)
    check(not any((out / name).exists() for name in (*PRIVATE, "derivatives")), "Use fresh output")
    data = frame.load(prior, print_key)
    draw = frame.draw(data)
    full = data["census"] + data["sample_pool"]
    packet._validate([dict(r, group="study") for r in full] + draw[138:144], raw)
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    derivatives = out / "derivatives"
    derivatives.mkdir(mode=0o700)
    for i, r in enumerate(draw[144:]):
        r["b"] = f"rescan-{i}.jpg"
        check(not (raw / r["b"]).exists(), "Derivative name collision")
        source = raw / r["a"]
        packet._validate([dict(a=r["a"], group="source")], raw)
        (derivatives / r["b"]).write_bytes(rescan(reference(source)))

    def source(name):
        return (derivatives if (derivatives / name).exists() else raw) / name

    @lru_cache(maxsize=40)
    def get(name):
        return features(reference(source(name)))

    rows = [dict(r, group="census" if r["hamming"] <= 10 else "sample",
                 largest=r["component"] == data["largest"], m1=r["hamming"] <= 10, incumbent=False)
            for r in full] + [r.copy() for r in draw[138:]]
    for i, row in enumerate(rows, 1):
        row.update(fit(get(row["a"]), get(row["b"])))
        if i % 50 == 0:
            print("Measured", i, flush=True)
    write(out / "predictions.json", rows)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        base = Path(temp)
        staging = base / "sources"
        staging.mkdir()
        for name in {r[k] for r in draw for k in ("a", "b")}:
            shutil.copyfile(source(name), staging / name)
        write(base / "draw.json", draw)
        built = base / "packet"
        packet.build(base / "draw.json", staging, built, PACKET_SEED)
        verify_packet(built)
        for name in ("key.json", "manifest.json", "sheets"):
            (built / name).rename(out / name)
    (out / "INSTRUCTIONS.md").write_text(INSTRUCTIONS, encoding="utf-8")


def counts(rows):
    return dict(total=len(rows), geometry=sum(r["geometry"] for r in rows),
                abstain=sum(r["score"] is None for r in rows),
                usable=sum(r["tiles"] >= 8 for r in rows),
                candidate=sum(r["candidate"] for r in rows),
                m1=sum(r["m1"] for r in rows) if rows and "m1" in rows[0] else None,
                incumbent=sum(r["incumbent"] for r in rows) if rows and "incumbent" in rows[0] else None)


def lock(out):
    key = verify_packet(out)
    rows = read(out / "predictions.json")
    index = frame.pairs(rows)
    check(len(index) == 400 and len(frame.pairs(key)) == 150, "Incomplete measurements")
    check(Counter(r["group"] for r in rows) == dict(census=13, sample=375, null=6, rescan=6)
          and Counter(r["group"] for r in key) == dict(census=13, sample=125, null=6, rescan=6),
          "Unexpected strata")
    for r in key:
        p = index[tuple(sorted((r["a"], r["b"])))]
        check(all(p[k] == v for k, v in r.items() if k not in ("id", "sheet", "flipped", "weight"))
              and r.get("weight", 0) == {"sample": 3, "census": 1}.get(r["group"], 0), "Key mismatch")
    files = [HERE / name for name in ("PROTOCOL.md", "frame.py", "measure.py", "score.py")]
    files.extend([PRINT / "dense.py", PRINT / "packet.py"])
    return dict(implementation={str(p.relative_to(HERE.parent)): digest(p) for p in files},
                private={name: digest(out / name) for name in PRIVATE},
                versions=dict(python=platform.python_version(), numpy=np.__version__,
                              opencv=cv2.__version__, pillow=PIL.__version__),
                seeds=dict(sample=frame.SAMPLE_SEED, control=frame.CONTROL_SEED, packet=PACKET_SEED,
                           fit=FIT_SEED, bootstrap=2026122605),
                thresholds=dict(m1_max=10, ratio_strict=.75, min_matches=8, ransac_px=5,
                                min_inliers=40, min_fraction=.30, abs_det=[.2, 5],
                                min_tiles=8, min_score=THRESHOLD),
                measurements={g: counts([r for r in rows if r["group"] == g])
                              for g in ("census", "sample", "null", "rescan")},
                sheets=50, blinded_pairs=len(key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path, nargs=3)
    mode.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    frame.verify_freeze(args.out / "PROTOCOL.sha256")
    check(digest(HERE / "PROTOCOL.md") == frame.PROTOCOL and digest(PRINT / "dense.py") == DENSE,
          "Frozen specification mismatch")
    if args.run:
        run(args.out, *args.run)
    else:
        print(json.dumps(lock(args.out), indent=2, allow_nan=False))
