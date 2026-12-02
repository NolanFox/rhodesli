import copy
import csv
import json
from pathlib import Path

import pytest

from scripts.evaluate_owner_review import COLUMNS, SCANS, digest, plan, read_manifest, reviewed_rows, replay


def make_packet():
    return {
        "format": "rhodesli-owner-review/1",
        "review_set": "Owner review A",
        "cases": [
            {
                "id": scan,
                "sha256": f"{i:064x}",
                "displayed_size": [400, 300],
                "regions": [{"id": "R01", "box_xyxy": [1, 2, 40, 50], "owner_fields": {"review_status": "unresolved"}}],
                "owner_scan_fields": {},
                "label_evidence": "Publishers' note, not an owner decision.",
            }
            for i, scan in enumerate(SCANS, 1)
        ],
        "gallery_associations_after_review": [{"guess": "unused"}],
    }


def rows():
    return [
        dict(
            zip(
                COLUMNS,
                (
                    scan,
                    "R01",
                    person,
                    "family-" + person,
                    scan + "-capture",
                    "",
                    "reviewed source " + scan,
                    "human_verified",
                    "",
                ),
                strict=True,
            )
        )
        for scan, person in zip(SCANS, ("p1", "p2", "p3", "p1", "p2", "p4"), strict=True)
    ]


def cases():
    return {c["id"]: c for c in make_packet()["cases"]}


def test_real_formats_keep_detector_and_legacy_hints_out_of_truth(tmp_path):
    packet = make_packet()
    original = tmp_path / "packet.json"
    original.write_text(json.dumps(packet))
    sources = read_manifest(original)
    assert len(plan(sources, reviewed_rows(original, sources))["held"]) == 6
    reviewed = copy.deepcopy(packet)
    for case, entry in zip(reviewed["cases"], rows(), strict=True):
        case["regions"][0]["owner_fields"] = entry
    j = tmp_path / "owner.json"
    j.write_text(json.dumps(reviewed))
    t = tmp_path / "owner.tsv"
    with t.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows())
    a = plan(sources, reviewed_rows(j, sources))
    assert a == plan(sources, reviewed_rows(t, sources))
    assert [r["id"] for r in a["probes"]] == ["A04:R01"]
    reviewed["cases"][0]["sha256"] = "a" * 64
    j.write_text(json.dumps(reviewed))
    with pytest.raises(ValueError, match="differs"):
        reviewed_rows(j, sources)


def test_capture_source_links_probable_reprint_and_absence():
    checked = rows()
    first = plan(cases(), checked)
    scope = first["gallery_scope"]
    checked[2]["gallery_scope_if_absent"] = scope
    checked[3]["reprint_of"] = "A01"
    panel = plan(cases(), checked)
    assert [(r["id"], r["truth"]) for r in panel["probes"]] == [("A03:R01", "mate_absent")]
    reasons = {r.get("id"): r["reason"] for r in panel["held"]}
    assert "same capture" in reasons["A04:R01"] and "probable" in reasons["A05:R01"]
    checked[3]["reprint_of"] = ""
    checked[3]["capture_event"] = checked[0]["capture_event"]
    assert not any(r["id"] == "A04:R01" for r in plan(cases(), checked)["probes"])
    checked[4]["source_or_reviewer_evidence"] = ""
    assert not any(
        r["id"] == "A05:R01" for r in plan(cases(), checked, distinct_print_evidence="new original negatives")["probes"]
    )
    checked[0]["person_code"] = "changed"
    assert not any(r["id"] == "A03:R01" for r in plan(cases(), checked)["probes"])


def ranked_panel():
    labels = rows()
    labels[2]["gallery_scope_if_absent"] = plan(cases(), labels)["gallery_scope"]
    panel = plan(cases(), labels)
    scores = {
        "schema": "rhodesli-owner-ranks/1",
        "score_space": "best-linkage-euclidean",
        "scorer_version": "fixture",
        "training_exposure": "unknown",
        "panel_sha256": digest(panel),
        "manifest_sha256": "m",
        "review_sha256": "r",
        "probes": {
            "A03:R01": {"status": "returned", "ranked": [["A01:R01", 1.1]]},
            "A04:R01": {"status": "no_detection", "ranked": []},
        },
    }
    approval = {
        "scope": "local-offline-retrieval",
        "approval_ref": "fictional approval",
        "rights_ref": "fictional signed release",
        "manifest_sha256": "m",
        "source_ids": list(SCANS),
        "scores_sha256": digest(scores),
    }
    return panel, scores, approval


def test_gate_fixed_scores_and_keep_failed_probe_in_denominator():
    panel, scores, approval = ranked_panel()
    result = replay(panel, scores, approval, "m", "r")["overall"]
    assert (result["mated"], result["mate_absent"], result["empty_shortlists"]) == (1, 1, 1)
    assert result["recall_at_1"] == result["recall_at_5"] == result["mrr"] == 0
    assert result["distance_only"]["false_show_rate_mate_absent"] == 1
    del approval["rights_ref"]
    with pytest.raises(ValueError, match="rights"):
        replay(panel, scores, approval, "m", "r")


def test_shortlists_never_silently_drop_a_missing_probe_or_add_an_unreviewed_anchor():
    panel, scores, approval = ranked_panel()
    del scores["probes"]["A04:R01"]
    approval["scores_sha256"] = digest(scores)
    with pytest.raises(ValueError, match="Every eligible"):
        replay(panel, scores, approval, "m", "r")
    panel, scores, approval = ranked_panel()
    scores["probes"]["A03:R01"]["ranked"] = [["A06:R01", 0.4]]
    approval["scores_sha256"] = digest(scores)
    with pytest.raises(ValueError, match="Invalid frozen"):
        replay(panel, scores, approval, "m", "r")


def test_small_panel_without_absent_subject_reports_unmeasured_false_show_rate():
    panel, scores, approval = ranked_panel()
    panel["probes"] = [p for p in panel["probes"] if p["truth"] == "mated"]
    scores["probes"].pop("A03:R01")
    scores["panel_sha256"] = digest(panel)
    approval["scores_sha256"] = digest(scores)
    result = replay(panel, scores, approval, "m", "r")["overall"]
    assert result["mated"] == 1 and result["mate_absent"] == 0
    assert result["distance_only"]["false_show_rate_mate_absent"] is None


def test_region_reference_is_a_hint_and_manual_extra_box_is_separate():
    from scripts.evaluate_owner_review import locate

    first = cases()["A01"]
    for position in ("R01", "A01-R01", "A01:R01"):
        row = locate(position, first)
        assert row["id"] == "A01:R01" and row["geometry_review"] == "printed_hint_unverified"
        assert row["box_xyxy"] == [1, 2, 40, 50]
    for ref in ("A02-R01", "R99"):
        with pytest.raises(ValueError, match="different scan|Unknown printed"):
            locate(ref, first)
    a = locate("normalized xyxy 0.101,0.2,.401,.51", first)
    b = locate("norm xywh .101,.2,.3,.31", first)
    assert a == b and a["geometry_review"] == "owner_supplied" and a["box_xyxy"] == [40, 60, 161, 153]
    extra = rows()
    new = dict(extra[0], position_or_box="normalized xyxy .5,.3,.9,.7", person_code="extra", family_code="family-extra")
    extra.append(new)
    assert len(plan(cases(), extra)["gallery"]) == 3
    extra[-1].update(position_or_box="second row near the center", review_status="unresolved")
    assert any(h.get("owner_position") == "second row near the center" for h in plan(cases(), extra)["held"])


def test_owner_json_cannot_swap_the_frozen_region_index(tmp_path):
    original = make_packet()
    path = tmp_path / "review.json"
    path.write_text(json.dumps(original))
    frozen = read_manifest(path)
    original["cases"][0]["regions"][0]["box_xyxy"] = [3, 5, 48, 52]
    path.write_text(json.dumps(original))
    with pytest.raises(ValueError, match="Printed region geometry changed"):
        reviewed_rows(path, frozen)


def test_unresolved_sitter_can_still_flag_a_scan_reprint_and_region_misassignment(tmp_path):
    pending = dict(rows()[3], review_status="unresolved", reprint_of="A01")
    panel = plan(cases(), rows() + [pending])
    assert "A04:R01" not in {row["id"] for row in panel["probes"]}
    packet = make_packet()
    packet["cases"][0]["regions"].append({"id": "R02", "box_xyxy": [50, 50, 100, 100], "owner_fields": {}})
    path = tmp_path / "review.json"
    path.write_text(json.dumps(packet))
    src = read_manifest(path)
    packet["cases"][0]["regions"][0]["owner_fields"]["position_or_box"] = "A01-R02"
    path.write_text(json.dumps(packet))
    with pytest.raises(ValueError, match="another printed region"):
        reviewed_rows(path, src)
