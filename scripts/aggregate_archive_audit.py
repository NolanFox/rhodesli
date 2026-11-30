#!/usr/bin/env python3
"""Inventory archive coverage without printing file, photo, face, or person identifiers."""

import argparse
import json
from collections import Counter
from pathlib import Path


def summarize(index, registry, golden_set):
    photos = index["photos"]
    confirmed = [
        row for row in registry["identities"].values()
        if row["state"] == "CONFIRMED" and not row.get("merged_into")
    ]
    fields = {
        "source": lambda row: str(row.get("source") or "").strip().lower() not in ("", "unknown"),
        "collection": lambda row: str(row.get("collection") or "").strip() != "",
        "source_url": lambda row: bool(row.get("source_url")),
        "dimensions": lambda row: bool(row.get("width") and row.get("height")),
        "direct_date": lambda row: bool(row.get("date_taken")),
        "caption": lambda row: bool(row.get("caption")),
        "technical_face_regions": lambda row: bool(row.get("face_ids")),
    }
    sources = Counter(
        entry.get("source", "unspecified") for entry in golden_set["mappings"]
    )
    return {
        "photos": len(photos),
        "unique_paths": len({row.get("path") for row in photos.values() if row.get("path")}),
        "photos_with_field": {
            key: sum(check(row) for row in photos.values()) for key, check in fields.items()
        },
        "confirmed_identity_records": len(confirmed),
        "confirmed_identities_without_anchor": sum(not row.get("anchor_ids") for row in confirmed),
        "confirmed_identity_anchor_references": sum(len(row.get("anchor_ids", ())) for row in confirmed),
        "confirmed_identity_candidate_references": sum(len(row.get("candidate_ids", ())) for row in confirmed),
        # Use fixed output keys even when the caller supplies a private manifest.
        "benchmark_labels": {
            "legacy_anchor": sources["confirmed_anchor"],
            "legacy_candidate": sources["confirmed_candidate"],
            "human_verified": sources["human_verified"],
            "other": sum(sources.values()) - sum(
                sources[key] for key in ("confirmed_anchor", "confirmed_candidate", "human_verified")
            ),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    documents = [
        json.loads((args.data_dir / name).read_text(encoding="utf-8"))
        for name in ("photo_index.json", "identities.json", "golden_set.json")
    ]
    print(json.dumps(summarize(*documents), indent=2))


if __name__ == "__main__":
    main()
