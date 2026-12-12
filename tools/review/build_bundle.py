"""Freeze a read-only local collection into a new private directory. Only the builder imports archive helpers."""

import argparse
import csv
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from PIL import Image, ImageOps


WARNING = "Local mirrors may be stale. Supabase is canonical and was not queried."
SCAN = "file/scan time, not photo date"
AI = "AI-generated estimate"
COUNTER = "exploratory browse order"
FLAGS = {
    "provenance": "Missing provenance",
    "date": "Missing date evidence",
    "conflict": "Documentary conflict",
    "duplicate": "Duplicate disagreement",
    "correction": "Prior human action",
    "unknown": "Unlabelled faces or photo",
    "overlap": "Multiple active identity links",
    "repeat": "Same confirmed person on several faces",
}
MIRRORS = (
    "data/photo_index.json",
    "data/identities.json",
    "data/annotations.json",
    "data/audit_log.json",
    "rhodesli_ml/data/date_labels.json",
)
PAIRS = (
    "research-dedup/run1/m2_pairs.json",
    "research-r6/print/retrieval.json",
    "research-r6/print/curator-review.tsv",
)
PROVENANCE = ("source", "collection", "source_url")


def stamp(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()


def read_input(path, inventory):
    raw = path.read_bytes()
    inventory[str(path)] = {"modified": stamp(path), "sha256": hashlib.sha256(raw).hexdigest()}
    if path.suffix == ".tsv":
        return list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))
    return json.loads(raw)


def normalized(value):
    return " ".join(str(value).casefold().split())


def years(value):
    """Only explicit year or closed year range in a date field. Only parse dedicated fields."""
    if isinstance(value, list) and len(value) == 2:
        value = "-".join(map(str, value))
    match = re.fullmatch(r"(\d{4})(?:\s*[-–/]\s*(\d{4})|-\d\d-\d\d)?", str(value).strip())
    if match:
        lo, hi = int(match[1]), int(match[2] or match[1])
        if lo <= hi:
            return [lo, hi]


def assertion(row, key, kind, value, origin, **metadata):
    target = metadata.setdefault("target", row["id"])
    if "face_id" in metadata:
        link = "candidate" if metadata["candidate"] else "anchor"
    elif target == row["id"]:
        link = "photo"
    elif any(face["id"] == target for face in row["faces"]):
        link = "direct face"
    else:
        link = "confirmed identity anchor"
    row["assertions"][key] = dict(kind=kind, value=value, origin=origin, link_type=link, **metadata)


def documentary(row, annotations, estimates):
    for field in PROVENANCE:
        assertion(row, field, "provenance", row[field], "Photo index")
    row["missing"] = [k for k in PROVENANCE if not (row[k] or "").strip()]
    if row["missing"]:
        row["flags"].append("provenance")
    for key, note in annotations:
        kind = note["type"].lower()
        if kind in ("photo_date", "year", "photo_year", "date_range"):
            kind = "date"
        if kind in ("date_taken", "scan_time", "file_time"):
            kind = SCAN
        value = note.get("value")
        if not value:
            continue
        target = note.get("target_id", row["id"])
        if kind == "date" and target != row["id"]:
            kind = "person/face date, not photo date"
        assertion(
            row,
            key,
            kind,
            value,
            "Existing annotation",
            target=target,
            author=note.get("submitted_by") or note.get("author"),
            time=note.get("submitted_at") or note.get("date") or note.get("created_at"),
            note=note,
            interval=years(value) if kind == "date" and target == row["id"] else None,
        )
    for estimate in estimates:
        digest = hashlib.sha256(json.dumps(estimate, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        interval = years(estimate.get("probable_range"))
        best = estimate.get("best_year_estimate")
        decade = estimate.get("estimated_decade")
        if not any((interval, best, decade)):
            continue
        value = {"best year": best, "range": interval, "decade": decade, "confidence": estimate.get("confidence")}
        assertion(
            row,
            f"estimate-{digest}",
            "date",
            value,
            AI,
            interval=interval,
            author=estimate.get("model") or estimate.get("source_method") or estimate.get("source") or "AI",
            time=estimate.get("created_at"),
        )
        for k in ("visible_text", "text_signage"):
            if estimate.get(k):
                assertion(row, f"{k}-{digest}", "inscription", estimate[k], "AI-generated transcription, unverified")
    claims = [(k, a) for k, a in row["assertions"].items() if a.get("note") or a["origin"] == AI]
    if not any(a["kind"] == "date" and a["origin"] != AI and a["target"] == row["id"] for _, a in claims):
        row["flags"].append("date")
    for (ka, a), (kb, b) in combinations(claims, 2):
        if a["kind"] != b["kind"] or (a["origin"] == b["origin"] == AI):
            continue
        if a["kind"] == "date":
            x, y = a["interval"], b["interval"]
            disagree = x and y and (x[1] < y[0] or y[1] < x[0])
        else:
            disagree = (
                a["target"] == b["target"]
                and a["kind"]
                in (
                    "caption",
                    "name_suggestion",
                    "identity",
                    "name",
                    "location",
                    "source",
                    "source_url",
                    "collection",
                    "inscription",
                )
                and normalized(a["value"]) != normalized(b["value"])
            )
        if disagree:
            row["conflicts"].append([ka, kb])
    if row["conflicts"]:
        row["flags"].append("conflict")


def index_evidence(identities, audit, annotations):
    audit = list(audit)
    links, notes, actions = defaultdict(list), defaultdict(list), defaultdict(list)
    prefixes = defaultdict(list)
    for iid, identity in identities["identities"].items():
        prefixes[iid[:8]].append(iid)
        if not identity.get("merged_into"):
            for group in ("anchor_ids", "candidate_ids"):
                for fid in identity.get(group, []):
                    links[fid].append((iid, identity, group))
        for h in identity.get("merge_history", []):
            by = h.get("merged_by")
            if by not in ("web", "admin/speed-run-merge", "face_tag", "admin", "human", "owner"):
                continue
            added = h.get("faces_added", {})
            for fid in set(added.get("anchors", [])):
                actions[(iid, fid)].append(
                    dict(
                        action="merge",
                        actor=by,
                        timestamp=h.get("timestamp"),
                        previous=h.get("source_name"),
                        target=iid,
                        event=h.get("merge_event_id"),
                    )
                )
        for h in identity.get("history", []):
            audit.append({**h, "target_id": iid})
    for key, note in annotations.items():
        notes[note["target_id"]].append(("annotation-" + key, note))
    for h in audit + identities.get("history", []):
        if h.get("target_type") == "calibration_pair":
            continue
        who = h.get("admin") or h.get("actor") or h.get("author") or h.get("user_source")
        if not who or normalized(who) in ("system", "model", "auto", "batch_grouping", "machine"):
            continue
        if normalized(h.get("action")) not in (
            "approved",
            "correct",
            "corrected",
            "edit",
            "rename",
            "merge",
            "reject",
            "undo",
            "unmerge",
            "update",
            "confirm",
            "reassign",
        ):
            continue
        targets = {h.get(k) for k in ("photo_id", "identity_id", "face_id", "target_id")}
        targets.add(annotations.get(h.get("annotation_id"), {}).get("target_id"))
        match = re.fullmatch(r"Merged ([a-f0-9]{8}) into ([a-f0-9]{8})", str(h.get("details")))
        if match:
            for part in match.groups():
                if len(prefixes[part]) == 1:
                    targets.add(prefixes[part][0])
        # An identity action may also carry a face or photo reference. Do not
        # allow the secondary reference to bypass the confirmed anchor gate.
        identity_targets = targets.intersection(identities["identities"])
        for target in identity_targets or (targets - {None}):
            if h not in actions[target]:
                actions[target].append(h)
    return links, notes, actions


def add_faces(row, photo, links):
    boxes = photo.get("face_boxes", {})
    targets = {row["id"]}
    confirmed = defaultdict(set)
    for i, fid in enumerate(photo["face_ids"]):
        targets.add(fid)
        box = boxes.get(fid) if isinstance(boxes, dict) else boxes[i] if i < len(boxes) else None
        face = dict(id=fid, box=box, labels=[], named=False)
        for iid, identity, group in links[fid]:
            state = identity["state"]
            candidate = group == "candidate_ids"
            name = identity.get("name") or identity.get("display_name") or ""
            placeholder = not name.strip() or normalized(name).startswith(("unidentified", "unknown", "unnamed"))
            origin = {"CONFIRMED": "human-confirmed", "PROPOSED": "machine-proposed", "INBOX": "machine-proposed"}.get(
                state, "unconfirmed"
            )
            if candidate:
                origin = "machine-proposed link, identity state applies to identity only"
            key = f"face-{fid}-{iid}-{group}"
            assertion(
                row,
                key,
                "identity",
                name,
                origin,
                face_id=fid,
                target=fid,
                identity_id=iid,
                state=state,
                placeholder=placeholder,
                candidate=candidate,
            )
            face["labels"].append(key)
            face["named"] |= not (placeholder or candidate)
            if state == "CONFIRMED" and not (placeholder or candidate) and not identity.get("merged_into"):
                targets.add(iid)
                confirmed[iid].add(fid)
        row["faces"].append(face)
    if not row["faces"] or any(not f["named"] for f in row["faces"]):
        row["flags"].append("unknown")
    if any(len(f["labels"]) > 1 for f in row["faces"]):
        row["flags"].append("overlap")
    # One person labelled on two faces of one picture: a mislabel, or a page/collage
    # holding two pictures. Existing labels only; no face comparison.
    if any(len(faces) > 1 for faces in confirmed.values()):
        row["flags"].append("repeat")
    return targets, confirmed


def photo_record(root, pid, photo, evidence, estimates):
    path = (root / photo["path"]).resolve()
    if not path.is_relative_to((root / "raw_photos").resolve()):
        raise ValueError("Original outside photo directory")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    with Image.open(path) as image:
        orientation = image.getexif().get(274, 1)
        width, height = image.size
        if orientation in range(2, 9):
            with ImageOps.exif_transpose(image) as displayed:
                width, height = displayed.size
        if image.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError("Unsupported image")
        mime = Image.MIME[image.format]
    number = re.search(r"(?<!\d)\d{4}(?!\d)", path.stem)
    row = dict(
        id=pid,
        path=str(path),
        filename=path.name,
        orientation=orientation,
        width=width,
        height=height,
        mime=mime,
        sha256=digest,
        counter=number[0] if number else None,
        scan={"label": SCAN, "scan": photo.get("date_taken"), "modified": stamp(path)},
        faces=[],
        assertions={},
        flags=[],
        conflicts=[],
        duplicates=[],
        history=[],
        **{k: photo.get(k) for k in PROVENANCE},
    )
    links, notes, actions = evidence
    targets, confirmed = add_faces(row, photo, links)
    items = []
    for target in sorted(targets):
        items.extend(notes[target])
        relevant = list(actions[target])
        for fid in sorted(confirmed.get(target, ())):
            relevant.extend(actions[(target, fid)])
        for event in relevant:
            if event not in row["history"]:
                row["history"].append(event)
    if row["history"]:
        row["flags"].append("correction")
    for k in ("caption", "notes", "note", "inscription", "photo_date", "date", "year"):
        if photo.get(k):
            items.append((k, dict(type=k, value=photo[k], author=photo.get("author"), date=photo.get("created_at"))))
    documentary(row, items, estimates)
    return row


def signatures(row):
    names, captions = [], []
    for a in row["assertions"].values():
        if a["kind"] == "identity" and "face_id" in a and not a["placeholder"]:
            names.append((normalized(a["value"]), a["state"], a["candidate"]))
        if a["kind"] == "caption":
            captions.append(normalized(a["value"]))
    return sorted(names), sorted(captions)


def duplicates(rows, research, inventory):
    files, hashes, edges = defaultdict(list), defaultdict(list), defaultdict(set)
    for pid, r in rows.items():
        files[r["filename"]].append(pid)
        hashes[r["sha256"]].append(pid)
    for ids in hashes.values():
        for pair in combinations(sorted(ids), 2):
            edges[pair].add("SHA-256")
    rejected = set()
    for rel in PAIRS:
        if not research or not (research / rel).is_file():
            continue
        data = read_input(research / rel, inventory)
        for edge in data["real"] if isinstance(data, dict) else data:
            left, right = files[edge["a"]], files[edge["b"]]
            if len(left) == len(right) == 1 and left != right:
                pair = tuple(sorted((left[0], right[0])))
                decisions = {
                    normalized(edge.get(k, "")).replace(" ", "_")
                    for k in ("review_status", "curator_verdict", "verdict", "decision", "curator_decision")
                }
                if any(
                    d.startswith(("reject", "human_reject", "curator_reject"))
                    or d
                    in {"different", "not_duplicate", "not_same_print", "different_print", "same_sitting", "no_match"}
                    for d in decisions
                ):
                    rejected.add(pair)
                else:
                    edges[pair].add(rel)
    # A curator rejection overrides all candidate lists, in either order.
    # Independent byte equality remains a verifiable file fact.
    for pair in rejected:
        if "SHA-256" in edges[pair]:
            edges[pair] = {"SHA-256"}
        else:
            del edges[pair]
    disagreements = 0
    for (a, b), sources in sorted(edges.items()):
        diff = [
            field
            for field, x, y in zip(("identity labels", "captions"), signatures(rows[a]), signatures(rows[b]))
            if x != y
        ]
        disagreements += bool(diff)
        for pid, other in ((a, b), (b, a)):
            row = rows[pid]
            row["duplicates"].append(dict(other=other, sources=sorted(sources), differences=diff))
            if diff and "duplicate" not in row["flags"]:
                row["flags"].append("duplicate")
    return {
        "pairs": len(edges),
        "exact_pairs": sum("SHA-256" in s for s in edges.values()),
        "disagreeing_pairs": disagreements,
    }


def build(root, collection, bundle, research=None):
    if bundle.exists() or bundle.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose a new private directory outside the archive")
    inventory = {}
    index, ids, annotations, audit, dates = [read_input(root / name, inventory) for name in MIRRORS]
    evidence = index_evidence(ids, audit["entries"], annotations["annotations"])
    by_photo = defaultdict(list)
    for label in dates["labels"]:
        by_photo[label["photo_id"]].append(label)
    rows = {
        pid: photo_record(root, pid, p, evidence, by_photo[pid])
        for pid, p in index["photos"].items()
        if p.get("collection") == collection
    }
    if not rows:
        raise ValueError("No photos in collection")
    from .geometry import attach_locations

    geometry = attach_locations(root, rows)
    counts = duplicates(rows, research, inventory)
    faces = [f for r in rows.values() for f in r["faces"]]
    labels = [a for r in rows.values() for a in r["assertions"].values() if "face_id" in a]
    counts.update(
        photos=len(rows),
        faces=len(faces),
        crops=sum(bool(f["crop"]) for f in faces),
        boxes=sum(bool(f["box"]) for f in faces),
        named_faces=sum(f["named"] for f in faces),
        no_links=sum(not f["labels"] for f in faces),
        anchor_states=Counter(a["state"] for a in labels if not a["candidate"]),
        named_states=Counter(a["state"] for a in labels if not a["candidate"] and not a["placeholder"]),
        candidate_states=Counter(a["state"] for a in labels if a["candidate"]),
        missing=Counter(k for r in rows.values() for k in r["missing"]),
        flags={k: sum(k in r["flags"] for r in rows.values()) for k in FLAGS},
    )
    order = sorted(rows, key=lambda i: (rows[i]["filename"].casefold(), i))
    orders = {"filename": order, "counter": sorted(order, key=lambda i: rows[i]["counter"] or "~~~~")}
    manifest = dict(
        version=3,
        geometry=geometry,
        warning=WARNING,
        collection=collection,
        inputs=inventory,
        counts=counts,
        orders=orders,
        order_labels={"filename": "Filename order", "counter": COUNTER},
        records={},
    )
    bundle.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
        folder = Path(temp)
        for n, pid in enumerate(order):
            filename = f"{n:05d}.json"
            (folder / filename).write_text(json.dumps(rows[pid], indent=2, ensure_ascii=False))
            manifest["records"][pid] = filename
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
        folder.rename(bundle)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--research", type=Path)
    print(json.dumps(build(**vars(parser.parse_args()))["counts"], indent=2))
