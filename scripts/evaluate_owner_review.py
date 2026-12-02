"""Import independent Owner review A labels and replay a frozen local six-scan retrieval baseline."""

import argparse
import csv
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import math
import os
from hashlib import sha256
import json
from pathlib import Path
import re

from scripts.evaluate_review_retrieval import evaluate_fixed_policy


SCANS = ("A01", "A02", "A03", "A04", "A05", "A06")
GALLERY = SCANS[:2]
COLUMNS = (
    "scan",
    "position_or_box",
    "person_code",
    "family_code",
    "capture_event",
    "reprint_of",
    "source_or_reviewer_evidence",
    "review_status",
    "gallery_scope_if_absent",
)
BOX = re.compile(r"box (\d+),(\d+),(\d+),(\d+) in (\d+)x(\d+) displayed px")
PRINTED = re.compile(r"(?:(A[0-9]+)[-:])?(R[0-9]+)", re.IGNORECASE)
NORMALIZED = re.compile(r"(?:norm|normalized) (xyxy|xywh) (.+)", re.IGNORECASE)
SHA = re.compile(r"[0-9a-f]{64}")


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_manifest(path):
    data = json.loads(path.read_text())
    if data.get("format") != "rhodesli-owner-review/1" or data.get("review_set") != "Owner review A":
        raise ValueError("Use the original Owner review A source manifest.")
    cases = data["cases"]
    if len(cases) != 6 or {c["id"] for c in cases} != set(SCANS) or len({c["sha256"] for c in cases}) != 6:
        raise ValueError("The six distinct original sources A01–A06 are required.")
    for case in cases:
        if not SHA.fullmatch(case["sha256"]) or len(case["displayed_size"]) != 2 or min(case["displayed_size"]) <= 0:
            raise ValueError("Invalid original digest or displayed dimensions.")
        ids = [r["id"] for r in case["regions"]]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate source-region identifier.")
    return {c["id"]: c for c in cases}


def reviewed_rows(path, cases):
    if path.suffix.lower() == ".json":
        edited = read_manifest(path)
        rows = []
        for scan, src in cases.items():
            case = edited[scan]
            if (case["sha256"], case["displayed_size"]) != (src["sha256"], src["displayed_size"]):
                raise ValueError("A reviewed source differs from its original.")
            common = case.get("owner_scan_fields", {})
            original_regions = {r["id"]: r["box_xyxy"] for r in src["regions"]}
            for r in case["regions"]:
                owner = r.get("owner_fields", {})
                row = {k: str(owner.get(k) or common.get(k) or "").strip() for k in COLUMNS}
                position = str(owner.get("position_or_box", "")).strip()
                if r["id"] in original_regions:
                    if r["box_xyxy"] != original_regions[r["id"]]:
                        raise ValueError(
                            "Printed region geometry changed. Put the correction in owner_fields.position_or_box."
                        )
                    printed = PRINTED.fullmatch(position)
                    if printed and printed[2].upper() != r["id"]:
                        raise ValueError("Owner entry names another printed region on this row.")
                    position = position or r["id"]
                elif PRINTED.fullmatch(r["id"]):
                    raise ValueError(
                        "Unknown printed region. Use a manual region ID and an explicit box for an extra sitter."
                    )
                elif not position:
                    position = "box {},{},{},{} in {}x{} displayed px".format(*r["box_xyxy"], *case["displayed_size"])
                # Identifying one region is independent of a scan-level review or box correction.
                row.update(scan=scan, review_status=owner.get("review_status", "unresolved"), position_or_box=position)
                rows.append(row)
        return rows
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not reader.fieldnames or set(reader.fieldnames) != set(COLUMNS) or len(reader.fieldnames) != len(COLUMNS):
            raise ValueError("Use the exported Owner review A TSV columns.")
        rows = []
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed review row.")
            rows.append({k: v.strip() for k, v in row.items()})
    if {row["scan"] for row in rows} != set(SCANS):
        raise ValueError("Retain all six scan IDs in the worksheet, including unresolved rows.")
    return rows


def locate(position, case):
    by_id = {r["id"]: r["box_xyxy"] for r in case["regions"]}
    geometry_review = "owner_supplied"
    if printed := PRINTED.fullmatch(position):
        scan, region = printed.groups()
        if scan and scan.upper() != case["id"]:
            raise ValueError("Printed region belongs to a different scan.")
        if region.upper() not in by_id:
            raise ValueError("Unknown printed region for this scan.")
        box = by_id[region.upper()]
        geometry_review = "printed_hint_unverified"
    elif match := BOX.fullmatch(position):
        *box, w, h = map(int, match.groups())
        if [w, h] != case["displayed_size"]:
            raise ValueError("A drawn box uses different source dimensions.")
    elif norm := NORMALIZED.fullmatch(position):
        parts = [p.strip() for p in norm[2].split(",")]
        if len(parts) != 4 or not all(re.fullmatch(r"(?:[01](?:\.\d+)?|\.\d+)", p) for p in parts):
            raise ValueError("A normalized box needs four decimal values.")
        left, top, right, bottom = map(Decimal, parts)
        if norm[1].lower() == "xywh":
            right += left
            bottom += top
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Normalized coordinates must lie inside the displayed source.")
        w, h = case["displayed_size"]
        box = [
            int((p * n).to_integral_value(rounding=rounding))
            for p, n, rounding in (
                (left, w, ROUND_FLOOR),
                (top, h, ROUND_FLOOR),
                (right, w, ROUND_CEILING),
                (bottom, h, ROUND_CEILING),
            )
        ]
    else:
        return None
    w, h = case["displayed_size"]
    if (
        len(box) != 4
        or not all(type(n) is int for n in box)
        or not (0 <= box[0] < box[2] <= w and 0 <= box[1] < box[3] <= h)
    ):
        raise ValueError("Invalid display-coordinate sitter box.")
    region = next((key for key, b in by_id.items() if b == box), "box-" + "-".join(map(str, box)))
    return {
        "id": case["id"] + ":" + region,
        "scan": case["id"],
        "sha256": case["sha256"],
        "box_xyxy": box,
        "geometry_review": geometry_review,
    }


def plan(cases, rows, *, distinct_print_evidence=""):
    verified, held, captures, reprints, seen, families = [], [], {}, {}, set(), {}
    for row in rows:
        scan = row["scan"]
        if scan not in cases:
            raise ValueError("Unknown source in review.")
        status = row["review_status"]
        if status not in ("human_verified", "unresolved", ""):
            raise ValueError("Unknown review status.")
        located = locate(row["position_or_box"], cases[scan])
        if row["reprint_of"] and reprints.setdefault(scan, row["reprint_of"]) != row["reprint_of"]:
            raise ValueError("Conflicting reprint declarations.")
        if status != "human_verified":
            held.append({"scan": scan, "reason": "unresolved", "owner_position": row["position_or_box"]})
            continue
        missing = [
            k for k in ("person_code", "family_code", "capture_event", "source_or_reviewer_evidence") if not row[k]
        ]
        if missing or located is None:
            held.append(
                {
                    "scan": scan,
                    "reason": "missing " + ", ".join(missing + ([] if located else ["display box or region ID"])),
                }
            )
            continue
        subject, family, capture = row["person_code"], row["family_code"], row["capture_event"]
        if captures.setdefault(scan, capture) != capture:
            raise ValueError("Sitter rows on one scan disagree on the capture.")
        if families.setdefault(subject, family) != family:
            raise ValueError("Sitter rows disagree on a person's family group.")
        if located["id"] in seen:
            raise ValueError("Duplicate reviewed region.")
        seen.add(located["id"])
        verified.append(
            dict(
                located,
                identity_review="human_verified",
                subject=subject,
                family_group=family,
                capture_group=capture,
                review_ref=row["source_or_reviewer_evidence"],
                absence_scope=row["gallery_scope_if_absent"],
            )
        )
    # Reprints may use a source ID or the original capture code. Unresolved references cannot cross the gallery boundary.
    parents = {c: c for c in captures.values()}

    def root(c):
        while parents[c] != c:
            c = parents[c]
        return c

    unknown = set()
    for scan, value in reprints.items():
        if scan not in captures:
            continue
        referent = captures.get(value, value)
        if referent not in parents:
            unknown.add(captures[scan])
        else:
            parents[root(captures[scan])] = root(referent)
    vetted = []
    for row in verified:
        row["capture_group"] = root(row["capture_group"])
        if row["capture_group"] in {root(c) for c in unknown}:
            held.append({"id": row["id"], "reason": "unresolved reprint reference"})
        else:
            vetted.append(row)
    gallery = sorted((r for r in vetted if r["scan"] in GALLERY), key=lambda r: r["id"])
    gallery_scope = (
        "Owner-A-"
        + digest([{k: r[k] for k in ("id", "sha256", "box_xyxy", "subject", "capture_group")} for r in gallery])[:20]
    )
    subjects = {r["subject"] for r in gallery}
    gallery_captures = {r["capture_group"] for r in gallery}
    probes = []
    for r in vetted:
        if r["scan"] in GALLERY:
            continue
        reason = None
        if r["capture_group"] in gallery_captures:
            reason = "same capture or declared reprint"
        elif r["scan"] == "A05" and any(g["scan"] == "A02" for g in gallery) and not distinct_print_evidence:
            reason = "probable A02/A05 print reuse requires affirmative distinct-capture evidence"
        elif not gallery:
            reason = "no independently reviewed gallery"
        elif r["subject"] in subjects and r["absence_scope"]:
            raise ValueError("A claimed absent person is present in this gallery.")
        elif r["subject"] not in subjects and r["absence_scope"] != gallery_scope:
            reason = "gallery absence has not been independently verified against this gallery"
        if reason:
            held.append({"id": r["id"], "reason": reason})
        else:
            probes.append(dict(r, truth="mated" if r["subject"] in subjects else "mate_absent"))
    # Multiple faces from one exposure are not separate observations of the same person.
    for panel in (gallery, probes):
        keys = [(r["subject"], r["capture_group"]) for r in panel]
        if len(keys) != len(set(keys)):
            raise ValueError("Select one observation per person and capture in each panel.")
    return {
        "gallery": gallery,
        "probes": probes,
        "held": held,
        "gallery_scope": gallery_scope,
        "distinct_print_evidence": distinct_print_evidence,
    }


def replay(panel, scores, approval, manifest_sha, review_sha):
    if not panel["gallery"] or not panel["probes"]:
        raise ValueError("No eligible reviewed gallery and probe panel.")
    if (
        approval.get("scope") != "local-offline-retrieval"
        or not approval.get("approval_ref")
        or not approval.get("rights_ref")
        or approval.get("manifest_sha256") != manifest_sha
        or sorted(approval.get("source_ids", [])) != list(SCANS)
    ):
        raise ValueError("A separate local retrieval approval must cover these six pinned sources and their rights.")
    if (
        scores.get("schema") != "rhodesli-owner-ranks/1"
        or scores.get("score_space") != "best-linkage-euclidean"
        or scores.get("panel_sha256") != digest(panel)
        or scores.get("manifest_sha256") != manifest_sha
        or scores.get("review_sha256") != review_sha
        or not scores.get("scorer_version")
        or not scores.get("training_exposure")
        or approval.get("scores_sha256") != digest(scores)
    ):
        raise ValueError(
            "The frozen scorer, exposure note, shortlist digest or panel provenance is missing or changed."
        )
    gallery = {r["subject"]: r["family_group"] for r in panel["gallery"]}
    gallery_keys = {r["id"]: r["subject"] for r in panel["gallery"]}
    results = scores["probes"]
    if not isinstance(results, dict) or set(results) != {r["id"] for r in panel["probes"]}:
        raise ValueError("Every eligible probe needs an explicit result, including failures.")
    rows = []
    for r in panel["probes"]:
        outcome = results[r["id"]]
        ranked = outcome["ranked"]
        if (
            outcome["status"] not in ("returned", "no_detection", "no_crop", "no_candidate")
            or not isinstance(ranked, list)
            or bool(ranked) != (outcome["status"] == "returned")
        ):
            raise ValueError("Scorer failures need explicit empty lists, and returned shortlists need candidates.")
        # Resolve only ranked gallery region IDs. Keep the scored order for tied identities.

        ordered = []
        seen = set()
        seen_regions = set()
        previous = -1
        for key, dist in ranked:
            if (
                key not in gallery_keys
                or key in seen_regions
                or type(dist) not in (float, int)
                or not math.isfinite(dist)
                or not 0 <= dist <= 2
                or dist < previous
            ):
                raise ValueError("Invalid frozen gallery rank or distance.")
            seen_regions.add(key)
            previous = dist
            subject = gallery_keys[key]
            if subject not in seen:
                ordered.append([subject, dist])
                seen.add(subject)
        rows.append(dict(r, ranked=ordered, slices=outcome.get("slices", [])))
    return evaluate_fixed_policy(rows, gallery)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--manifest", type=Path, required=True)
    cli.add_argument("--review", type=Path, required=True, help="Dated reviewed TSV or owner-filled packet JSON")
    cli.add_argument(
        "--distinct-print-evidence", default="", help="Independent evidence that A02 and A05 depict different exposures"
    )
    cli.add_argument(
        "--private-plan", type=Path, help="Write the region/identity eligibility plan to a new private file"
    )
    cli.add_argument("--scores", type=Path)
    cli.add_argument("--approval", type=Path)
    args = cli.parse_args()
    if bool(args.scores) != bool(args.approval):
        cli.error("--scores and --approval must be supplied together")
    cases = read_manifest(args.manifest)
    rows = reviewed_rows(args.review, cases)
    panel = plan(cases, rows, distinct_print_evidence=args.distinct_print_evidence)
    msha = sha256(args.manifest.read_bytes()).hexdigest()
    rsha = sha256(args.review.read_bytes()).hexdigest()
    receipt = {
        "manifest_sha256": msha,
        "review_sha256": rsha,
        "panel_sha256": digest(panel),
        "source_count": len(cases),
        "gallery_regions": len(panel["gallery"]),
        "mated": sum(r["truth"] == "mated" for r in panel["probes"]),
        "mate_absent": sum(r["truth"] == "mate_absent" for r in panel["probes"]),
        "held_rows": len(panel["held"]),
        "scores": None,
    }
    if args.scores:
        receipt["scores"] = replay(
            panel, json.loads(args.scores.read_text()), json.loads(args.approval.read_text()), msha, rsha
        )
    if args.private_plan:
        with os.fdopen(os.open(args.private_plan, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            json.dump(
                dict(panel, **{k: receipt[k] for k in ("manifest_sha256", "review_sha256", "panel_sha256")}),
                f,
                indent=2,
            )
            f.write("\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
