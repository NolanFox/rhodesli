"""Replay the frozen four-person gallery with an independent second sitting for Gordon."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from core.identity_scoring import compute_min_distance
from core.ingest_inbox import extract_faces
from scripts.evaluate_review_retrieval import DISPLAY_DISTANCE
from scripts.rehearsals.historical_retrieval.run import MODEL_HASHES, verify

PROTOCOL = "fa80b4b0152209247c4d47965ec745306cfb0739e1c67a9bc2f1a2eba366789a"
ARMS = ("single", "minimum", "centroid")


def inputs(old, siblings, additional):
    protocol = Path(__file__).with_suffix(".json")
    verify(protocol, PROTOCOL)
    plan = json.loads(protocol.read_text())
    rows = {}
    for filename, expected in plan["existing_manifests"].items():
        manifest = Path(__file__).with_name(filename)
        verify(manifest, expected)
        with manifest.open() as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                path = (siblings if filename == "barnes_siblings.tsv" else old) / row["file"]
                verify(path, row["sha256"])
                entry = (row["person"], row["role"], path, row["sha256"])
                if row["capture"] in rows and rows[row["capture"]] != entry:
                    raise ValueError("A shared original changed between the published panels.")
                rows[row["capture"]] = entry
    extra = plan["new_gallery"]
    path = additional / "2017893292.jpg"
    verify(path, extra["sha256"])
    rows[extra["capture"]] = extra["person"], "gallery", path, extra["sha256"]
    if len(rows) != 10 or len({r[3] for r in rows.values()}) != len(rows):
        raise ValueError("The ten selected captures must have distinct source bytes.")
    return plan, rows


def unit_centroid(anchors):
    centroid = np.mean(np.asarray(anchors), axis=0)
    norm = np.linalg.norm(centroid)
    if not np.isfinite(norm) or norm < 1e-8:
        raise ValueError("This reference group has no usable centroid.")
    return centroid / norm


def rank(plan, rows, features):
    output = {}
    for arm in ARMS:
        searches = []
        for key in plan["probe_order"]:
            person = rows[key][0]
            group = {}
            for anchor in plan["gallery_order"]:
                if arm == "single" and anchor == plan["new_gallery"]["capture"]:
                    continue
                group.setdefault(rows[anchor][0], []).append(anchor)
            for withheld in (False, True) if person in group else (False,):
                ranks = []
                probe = features.get(key)
                if probe is not None:
                    for name, anchors in group.items():
                        if name == person and withheld:
                            continue
                        usable = [features[k] for k in anchors if k in features]
                        if not usable:
                            continue
                        references = [unit_centroid(usable)] if arm == "centroid" and len(usable) > 1 else usable
                        distance = compute_min_distance(probe, references)
                        ranks.append(dict(person=name, distance=float(distance)))
                ranks.sort(key=lambda candidate: (candidate["distance"], candidate["person"]))
                correct = next((r["distance"] for r in ranks if r["person"] == person), None)
                offered = [r["person"] for r in ranks if r["distance"] < DISPLAY_DISTANCE]
                searches.append(
                    dict(
                        probe=key,
                        withheld=withheld,
                        mate_present=person in group and not withheld,
                        detection=probe is not None,
                        true_rank=sum(r["distance"] <= correct for r in ranks) if correct is not None else None,
                        offered=offered,
                        wrong_offered=sum(name != person for name in offered),
                        ranked=ranks,
                    )
                )
        output[arm] = searches
    return output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("old", "siblings", "additional", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--execute", action="store_true")
    args = cli.parse_args()
    plan, rows = inputs(args.old, args.siblings, args.additional)
    for name, expected in MODEL_HASHES.items():
        verify(Path.home() / ".insightface/models/buffalo_l" / name, expected)
    if not args.execute:
        print(f"Verified {len(rows)} distinct pinned captures.")
        return
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"

    def offline(event, _):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise PermissionError("This replay is local.")

    sys.addaudithook(offline)
    features, counts = {}, {}
    with TemporaryDirectory() as scratch:
        for key, (_, _, source, _) in rows.items():
            path = Path(scratch) / (key + ".png")
            with Image.open(source) as image:
                image.convert("RGB").save(path)
            found, _, _ = extract_faces(path, prefer_hybrid=False)
            counts[key] = len(found)
            if len(found) == 1:
                vector = found[0]["mu"]
                if vector.shape != (512,) or not np.isfinite(vector).all() or abs(np.linalg.norm(vector) - 1) > 0.001:
                    raise ValueError("The incumbent model returned an invalid feature.")
                features[key] = vector
    result = dict(
        protocol_sha256=PROTOCOL,
        models=MODEL_HASHES,
        cutoff=DISPLAY_DISTANCE,
        detected_faces=counts,
        per_reference_distances={
            key: {
                anchor: compute_min_distance(features[key], [features[anchor]])
                for anchor in plan["gallery_order"]
                if anchor in features
            }
            for key in plan["probe_order"]
            if key in features
        },
        gallery_sitting_distance=compute_min_distance(features["gordon-gallery"], [features["gordon-senator"]])
        if "gordon-gallery" in features and "gordon-senator" in features
        else None,
        ranks=rank(plan, rows, features),
    )
    with args.output.open("x") as output:
        output.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
