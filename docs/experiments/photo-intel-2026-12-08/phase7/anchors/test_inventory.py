"""Synthetic metadata and privacy checks. No live data or model values required."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

spec = importlib.util.spec_from_file_location("inventory", Path(__file__).with_name("inventory.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class KeyOnly:
    def __getitem__(self, key):
        assert key == "photo_id"
        return "sample-private"


def run(**changes):
    args = dict(
        catalog={
            "sample-private": dict(collection="unit-private", date_taken="2001/01/01 12-34-56"),
            "other": dict(collection="unit-private annex", source="TAG-private", date_taken=""),
            "unlabeled": dict(collection="unit-private"),
        },
        annotations={}, audit=[], corrections=[dict(field="estimated_decade", photo_id="other")],
        labels=[KeyOnly(), KeyOnly(), dict(photo_id="unlinked-private")],
        collection="unit-private", marker="tag-private",
    )
    return module.inventory(**(args | changes))


def test_keys_only_exact_join_private_memberships():
    report, private = run()
    assert "private" not in json.dumps(report)
    assert private["unlinked_estimate_keys"] == ["unlinked-private"]
    assert private["photos"]["sample-private"]["estimate_key"] is True
    assert report["auxiliary"]["repeated_estimate_rows"] == 1
    assert report["auxiliary"]["unique_estimate_keys"] == 2
    assert report["catalog"]["source_or_collection_marker"] == 1
    assert report["catalog"]["with_estimate_correction"] == 1
    assert report["catalog"]["date_taken"] == dict(absent=1, blank=1, clock_shaped=1, ambiguous=0)
    assert report["target"]["photos"] == 2
    assert report["target"]["with_estimate_key"] == 1
    assert report["target"]["verified_capture_anchors_with_estimate_key"] == 0
    assert report["target"]["decision"] == "no_independent_reference"


@pytest.mark.parametrize("field,kind", [
    ("date_taken", "ambiguous"), ("date_taken_source", "capture"), ("caption", "caption"),
    ("postmark", "postmark"), ("lab_stamp", "processing"), ("print_date", "printing"),
    ("inscription", "inscription"), ("stamp_date", "ambiguous"),
])
def test_positive_screen_requires_review_never_automatic_capture(field, kind):
    report, _ = run(catalog={"sample-private": {"collection": "unit-private", field: "present"}})
    target = report["target"]
    assert target["documentary_candidates_by_type"][kind] == 1
    assert target["decision"] == "review_required"
    assert target["verified_capture_anchors"] is None
    assert target["verified_capture_anchors_with_estimate_key"] is None


def test_multiple_evidence_types_count_one_photo():
    row = dict(collection="unit-private", source="dated", processing_date="x", inscription="y")
    result, _ = run(catalog={"other": row})
    assert sum(result["target"]["documentary_candidates_by_type"].values()) == 3
    assert result["target"]["photos_requiring_review"] == 1


@pytest.mark.parametrize("change", [
    {"annotations": {"x": dict(target_type="photo")}},
    {"corrections": [dict(field="caption")]},
    {"audit": [dict(target_type="PHOTO")]},
    {"collection": "absent"},
    {"marker": ""},
    {"labels": [dict(photo_id="")]},
])
def test_fail_closed(change):
    with pytest.raises(ValueError):
        run(**change)


def test_private_cli_only(tmp_path, monkeypatch, capsys):
    fixtures = dict(catalog={"sample-private": {"collection": "unit-private"}},
                    annotations={}, audit=[], corrections=[], labels=[dict(photo_id="sample-private")])
    for k, (filename, field) in module.FILES.items():
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({field: fixtures[k]}))
    filters = tmp_path / "filters.json"
    filters.write_text(json.dumps(dict(collection="unit-private", marker="tag-private")))
    output = tmp_path / "results"
    monkeypatch.setattr(sys, "argv", ["inventory", str(tmp_path), str(filters), str(output)])
    module.main()
    assert capsys.readouterr().out == ""
    assert "private" not in (output / "coverage.json").read_text()
    assert "sample-private" in (output / "membership.json").read_text()
    assert output.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        module.main()
    (tmp_path / ".git").touch()
    with pytest.raises(ValueError):
        module.main()
