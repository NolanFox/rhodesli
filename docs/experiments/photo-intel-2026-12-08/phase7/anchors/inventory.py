"""Offline feasibility audit. Use the current local mirrors, excluding backups.

Run inventory.py MIRROR_ROOT PRIVATE_FILTERS_JSON NEW_PRIVATE_DIRECTORY.
The filters contain collection and marker strings. Only coverage.json is public.
The date-label join uses photo_id alone. No comparison or inference is performed.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


FILES = {
    "catalog": ("data/photo_index.json", "photos"),
    "annotations": ("data/annotations.json", "annotations"),
    "corrections": ("data/corrections_log.json", "corrections"),
    "audit": ("data/audit_log.json", "entries"),
    "labels": ("rhodesli_ml/data/date_labels.json", "labels"),
}
CLOCK = re.compile(r"[0-9]{4}[-:/][0-9]{2}[-:/][0-9]{2}[ T][0-9]{2}[:-][0-9]{2}[:-][0-9]{2}")
CUE = re.compile(r"\b(?:[0-9]{4}|dated|postmark|inscription|stamp|caption|printed|processing)\b", re.I)
# A nonempty candidate field is a reason to inspect provenance, never automatic truth.
CANDIDATES = {
    "capture": ("capture_date", "date_captured", "date_taken_source", "capture_year"),
    "caption": ("caption", "dated_caption", "caption_date", "owner_caption"),
    "printing": ("print_date", "printed_date", "printing_date", "date_printed"),
    "postmark": ("postmark", "postmark_date", "mailing_date", "postal_stamp"),
    "inscription": ("inscription", "inscription_date", "transcription", "handwritten_date"),
    "processing": ("processing_date", "processed_date", "developed_date", "lab_stamp"),
    "ambiguous": ("date", "year", "stamp", "stamp_date", "notes", "description"),
}


def date_shape(row):
    value = str(row.get("date_taken") or "").strip()
    if not value:
        return "blank" if "date_taken" in row else "absent"
    return "clock_shaped" if CLOCK.fullmatch(value) else "ambiguous"


def inspect_catalog(catalog, collection, marker):
    if not collection.strip() or not marker.strip():
        raise ValueError("Empty filter")
    rows = {}
    for key, row in catalog.items():
        labels = [str(row.get(k) or "") for k in ("source", "collection")]
        shape = date_shape(row)
        flags = {kind for kind, fields in CANDIDATES.items() if any(row.get(k) for k in fields)}
        if shape == "ambiguous" or any(CUE.search(label) for label in labels):
            flags.add("ambiguous")
        rows[key] = dict(target=row["collection"] == collection, date_shape=shape,
                         marker=any(marker.casefold() in label.casefold() for label in labels),
                         candidates=sorted(flags))
    if not any(row["target"] for row in rows.values()):
        raise ValueError("Empty target")
    return rows


def photo_target(record):
    return "photo" in str(record.get("target_type") or "").casefold()


def inventory(catalog, annotations, corrections, audit, labels, collection, marker):
    rows = inspect_catalog(catalog, collection, marker)
    counts = Counter(r["photo_id"] for r in labels)
    if any(not isinstance(k, str) or not k.strip() for k in counts):
        raise ValueError("Invalid label key")
    # For these snapshots only. Any new documentary route requires private review
    # before a negative result can be reissued, even for an unlinked reference.
    extra = {
        "photo_annotations": sum(photo_target(r) for r in annotations.values()),
        "photo_audit_targets": sum(photo_target(r) for r in audit),
        "non_estimate_corrections": sum(r["field"] != "estimated_decade" for r in corrections),
    }
    if any(extra.values()):
        raise ValueError("Review additional photo metadata privately")
    correction_keys = {r["photo_id"] for r in corrections}
    for key, row in rows.items():
        row.update(estimate_key=key in counts, estimate_correction=key in correction_keys)

    def summary(scope):
        shapes = Counter(r["date_shape"] for r in scope)
        candidates = Counter(kind for r in scope for kind in r["candidates"])
        pending = [r for r in scope if r["candidates"]]
        return {
            "photos": len(scope),
            "date_taken": {k: shapes[k] for k in ("absent", "blank", "clock_shaped", "ambiguous")},
            "source_or_collection_marker": sum(r["marker"] for r in scope),
            "with_estimate_key": sum(r["estimate_key"] for r in scope),
            "with_estimate_correction": sum(r["estimate_correction"] for r in scope),
            "documentary_candidates_by_type": {k: candidates[k] for k in CANDIDATES},
            "photos_requiring_review": len(pending),
            "verified_capture_anchors": None if pending else 0,
            "verified_capture_anchors_with_estimate_key": None if pending else 0,
            "decision": "review_required" if pending else "no_independent_reference",
        }

    output = {
        "scope": "Local catalog metadata, photo annotation and audit targets, correction field types and ML label keys.",
        "limitations": [
            "Exact collection and photo key joins only. The marker is a substring of source or collection.",
            "Clock-shaped values may reflect digitization. No capture provenance is inferred.",
            "Printing, mailing, inscription and processing dates would require separate interpretation.",
            "No pixel or free-text review. Zero candidates means no support in the screened fields.",
            "Key presence does not establish a usable estimate. No agreement or accuracy was measured.",
        ],
        "auxiliary": {**extra, "estimate_correction_rows": len(corrections),
                      "unique_estimate_keys": len(counts),
                      "repeated_estimate_rows": sum(counts.values()) - len(counts),
                      "estimate_keys_outside_catalog": len(counts.keys() - rows.keys())},
        "catalog": summary(list(rows.values())),
        "target": summary([r for r in rows.values() if r["target"]]),
    }
    return output, {"photos": rows, "unlinked_estimate_keys": sorted(counts.keys() - rows.keys())}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("root", "filters", "private"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    private = args.private.resolve()
    if any((p / ".git").exists() for p in [private, *private.parents]):
        raise ValueError("Keep membership outside Git")
    private.mkdir(mode=0o700)
    inputs, hashes = {}, {}
    for role, (filename, field) in FILES.items():
        raw = (args.root / filename).read_bytes()
        hashes[role] = sha256(raw).hexdigest()
        inputs[role] = json.loads(raw)[field]
    report, membership = inventory(**inputs, **json.loads(args.filters.read_bytes()))
    for name, obj in (("coverage", report), ("membership", membership), ("sha256", hashes)):
        (private / (name + ".json")).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
