#!/usr/bin/env python3
"""Build a credential-free local fixture database from a Rhodesli JSON data snapshot.

The output directory holds one ``<table>.json`` per Supabase table the app reads,
shaped like the production rows the loaders expect (see ``app/supabase_data.py``,
``core/registry.py``, ``core/photo_registry.py``). Point the app at it with
``RHODESLI_FIXTURE_DIR`` and ``DATA_SOURCE=postgres`` (the production code path):

  python scripts/build_local_fixture.py --data /path/to/snapshot/data --out /tmp/fixture_db \
      --fox-collections "<collection A>,<collection B>"
  RHODESLI_FIXTURE_DIR=/tmp/fixture_db DATA_DIR=/path/to/COPY/of/data PHOTOS_DIR=... python app/main.py

Communities: ``rhodes`` (default) and ``fox-family``. A photo belongs to fox-family when
its collection is named in ``--fox-collections``, otherwise to rhodes; an identity belongs to every
community holding one of its faces (primary = the community with most of its faces).
Read-only on the snapshot; refuses to write inside the snapshot directory.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

RHODES_ID = "00000000-0000-0000-0000-000000000001"
FOX_ID = "00000000-0000-0000-0000-000000000002"

COMMUNITIES = [
    {
        "id": RHODES_ID,
        "slug": "rhodes",
        "name": "Jewish Community of Rhodes",
        "landing_title": "Jewish Community of Rhodes",
        "landing_subtitle": "Heritage photo archive for the Sephardic Jewish community of Rhodes",
        "is_default": True,
        "created_at": "2026-01-01T00:00:00+00:00",
    },
    {
        "id": FOX_ID,
        "slug": "fox-family",
        "name": "Fox Family Archive",
        "landing_title": "Fox Family Archive",
        "landing_subtitle": "Family Photos",
        "is_default": False,
        "created_at": "2026-01-02T00:00:00+00:00",
    },
]

PHOTO_COLUMNS = ("path", "source", "collection", "source_url", "width", "height", "upload_date", "uploaded_by", "job_id", "created_at", "updated_at")


def _load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _face_id(entry):
    return entry if isinstance(entry, str) else (entry or {}).get("face_id", "")


def build(data_dir: Path, fox_collections: set[str]) -> dict[str, list[dict]]:
    photo_index = _load(data_dir / "photo_index.json", {"photos": {}, "face_to_photo": {}})
    identities = _load(data_dir / "identities.json", {"identities": {}})["identities"]

    tables: dict[str, list[dict]] = {"communities": COMMUNITIES}

    photos, faces = [], {}
    photo_community = {}
    for pid, p in photo_index["photos"].items():
        row = {"photo_id": pid, **{c: p.get(c) for c in PHOTO_COLUMNS}, "face_count": len(p.get("face_ids") or [])}
        photos.append(row)
        for fid in p.get("face_ids") or []:
            faces[fid] = pid
        photo_community[pid] = FOX_ID if p.get("collection") in fox_collections else RHODES_ID
    for fid, pid in (photo_index.get("face_to_photo") or {}).items():
        faces.setdefault(fid, pid)
    tables["photos"] = photos
    tables["photo_faces"] = [{"face_id": f, "photo_id": p} for f, p in sorted(faces.items())]
    tables["photo_communities"] = [{"photo_id": p, "community_id": c} for p, c in photo_community.items()]

    id_rows, id_comm = [], []
    for iid, ident in identities.items():
        row = {k: ident.get(k) for k in ("identity_id", "name", "display_name", "state", "anchor_ids", "candidate_ids", "negative_ids", "version_id", "created_at", "updated_at", "merged_into")}
        row["primary_face_id"] = ident.get("primary_face_id")
        meta = dict(ident.get("metadata") or {})
        for extra in ("first_name", "last_name", "birth_year", "death_year", "provenance"):
            if extra in ident and extra not in meta:
                meta[extra] = ident[extra]
        row["metadata"] = meta or None
        id_rows.append(row)
        counts = collections.Counter(
            photo_community.get(faces.get(_face_id(f)))
            for f in (ident.get("anchor_ids") or []) + (ident.get("candidate_ids") or [])
            if faces.get(_face_id(f)) in photo_community
        )
        for cid, _n in counts.most_common():
            id_comm.append({"identity_id": iid, "community_id": cid, "is_primary": cid == counts.most_common(1)[0][0]})
    tables["identities"] = id_rows
    tables["identity_communities"] = id_comm

    labels = _load(data_dir / "date_labels.json", {"labels": []}).get("labels", [])
    tables["date_labels"] = [{"photo_id": lab["photo_id"], "data": lab} for lab in labels if lab.get("photo_id")]
    locations = _load(data_dir / "photo_locations.json", {"photos": {}}).get("photos", {})
    tables["photo_locations"] = [{"photo_id": k, "data": v} for k, v in locations.items()]
    matches = _load(data_dir / "gedcom_matches.json", {"matches": []}).get("matches", [])
    tables["gedcom_matches"] = [{"identity_id": m.get("identity_id"), "data": m} for m in matches]
    rels = _load(data_dir / "relationships.json", {"relationships": []}).get("relationships", [])
    tables["relationships"] = [{"id": i, "data": r} for i, r in enumerate(rels)]
    anns = _load(data_dir / "annotations.json", {"annotations": {}}).get("annotations", {})
    tables["annotations"] = [{"annotation_id": k, "data": v} for k, v in anns.items()]
    return tables


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, type=Path, help="snapshot data directory (read-only)")
    ap.add_argument("--out", required=True, type=Path, help="fixture output directory")
    ap.add_argument("--overwrite", action="store_true", help="replace table files in an existing fixture directory")
    ap.add_argument("--fox-collections", required=True,
                    help="comma-separated collection names that belong to the fox-family archive")
    args = ap.parse_args(argv)
    data, out = args.data.resolve(), args.out.resolve()
    if out == data or data in out.parents:
        print("refusing to write the fixture inside the snapshot directory", file=sys.stderr)
        return 2
    canonical = ("photo_index.json", "embeddings.npy", "file_hashes.json")  # never written by this builder
    if out.exists() and any((out / name).exists() for name in canonical):
        print(f"refusing to write into {out}: it holds canonical data files", file=sys.stderr)
        return 2
    if out.exists() and any(out.iterdir()) and not args.overwrite:
        print(f"refusing to write into non-empty {out}; pass --overwrite to replace a previous fixture", file=sys.stderr)
        return 2
    tables = build(data, {c.strip() for c in args.fox_collections.split(",") if c.strip()})
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        (out / f"{name}.json").write_text(json.dumps(rows))
    summary = {name: len(rows) for name, rows in tables.items()}
    per_comm = collections.Counter(r["community_id"] for r in tables["photo_communities"])
    summary["photos_per_community"] = {"rhodes": per_comm[RHODES_ID], "fox-family": per_comm[FOX_ID]}
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
