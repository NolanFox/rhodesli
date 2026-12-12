"""Re-execute retrieval, geometric verification and the stricter Phase 5 rule.

All outputs go to a new or existing private workspace. Run once after freeze.
"""
import hashlib
from pathlib import Path
import random
import sys

import cv2
from frame import frame, frozen, pair, read, write

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "phase5-dedup"))
import near_dup as p5  # noqa: E402


def m3(result):
    return bool(result and result["m2"] and result["inliers"] >= 250 and result["hamming"] <= 14)


def originals(root):
    paths = sorted(p for p in root.iterdir() if p.is_file() and p.suffix.lower() in p5.EXTS)
    if any(p.is_symlink() for p in paths):
        raise ValueError("Refuse linked originals")
    return paths


def rescans(paths):
    rng = random.Random(p5.SEED)
    sample = rng.sample(paths, 150)
    for p in sample:
        yield p, p5.rescan(p5.load_gray(p), rng)


def main(prior, root, out):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    protocol = frozen(out)
    _, _, flags = frame(prior)
    expected = read(prior / "run1/summary.json")
    paths = originals(root)
    synth = {"SYN::" + p.name: img for p, img in rescans(paths)}
    items = p5.index_images(paths, synth)
    keys = [x.key for x in items]
    pos = {name: i for i, name in enumerate(keys)}
    n = len(keys) - len(synth)
    if n != expected["indexed"] or len(pos) != len(keys):
        raise ValueError("Source inventory changed")
    print("indexed", n, "synthetic", len(synth), flush=True)
    pairs = p5.run_m2(items)
    real = [dict(a=keys[i], b=keys[j], **r) for (i, j), r in pairs.items() if j < n and r["m2"] and not r["b0"]]
    if {pair(r): r for r in real} != {pair(r): r for r in flags}:
        raise ValueError("M2 candidate replay mismatch")
    samples = []
    for key in synth:
        original = key.removeprefix("SYN::")
        result = pairs.get((pos[original], pos[key]))
        samples.append(dict(a=original, retrieved=result is not None,
                            m2=bool(result and result["m2"]), m3=m3(result)))
    print("retrieval verified", len(real), flush=True)
    write(out / "retrieval.json", dict(protocol=protocol, real=real, synthetic=samples))
    # Independently redraw and execute the full verifier on *every* control,
    # including pairs outside the nearest-neighbour stage.
    rng = random.Random(p5.SEED + 1)
    seen = set()
    controls = []
    for record in read(prior / "run1/controls.json"):
        while True:
            i, j = sorted(rng.sample(range(n), 2))
            if (i, j) not in seen:
                seen.add((i, j))
                break
        a, b = items[i], items[j]
        flag, count, _ = p5.verify(a.feats, b.feats)
        h = p5.hamming(a.ph, b.ph)
        actual = dict(i=a.key, j=b.key, m1=h <= p5.M1_T, m2=flag, inliers=count)
        if record != actual:
            raise ValueError("Control replay mismatch")
        controls.append(dict(a=a.key, b=b.key, m2=flag, m3=m3(dict(actual, hamming=h))))
    if len(controls) != 3000:
        raise ValueError("Partial control frame")
    summary = dict(protocol=protocol, indexed=n, undecodable=len(paths)-n,
                   inventory_sha256=hashlib.sha256("".join(sorted(x.sha for x in items[:n])).encode()).hexdigest(),
                   m2_pairs=len(real), m3_pairs=sum(map(m3, real)),
                   retrieved=sum(r["retrieved"] for r in samples),
                   synthetic={k: sum(r[k] for r in samples) for k in ("m2", "m3")},
                   controls={k: sum(r[k] for r in controls) for k in ("m2", "m3")})
    write(out / "control_flags.json", controls)
    write(out / "baseline.json", summary)
    print(summary)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
