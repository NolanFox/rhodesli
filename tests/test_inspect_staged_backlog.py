"""Offline staged backlog classification and byte-exact restore checks."""

import hashlib
import json
import os
import shutil
import stat

import pytest

from scripts import inspect_staged_backlog as inspect


STAMP = "2026-11-30T23:30:00+00:00"


def _dump(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _batch(root, job, assets, *, current=False, expected_assets=None):
    folder = root / job
    folder.mkdir()
    for name, content in assets.items():
        (folder / name).write_bytes(content)
    expected_assets = assets if expected_assets is None else expected_assets
    sidecar = {"job_id": job, "files": list(expected_assets), "uploaded_at": STAMP, "owner_email": "private@example.test"}
    if current:
        sidecar["manifest"] = [
            {"filename": name, "original_filename": name, "bytes": len(content),
             "sha256": hashlib.sha256(content).hexdigest()}
            for name, content in expected_assets.items()
        ]
    _dump(folder / "_metadata.json", sidecar)
    return folder


def _listing(rows):
    return {
        "files": [
            {"path": path, "filename": path.split("/")[-1], "size_bytes": size, "uploaded_at": STAMP}
            for path, size in rows
        ],
        "total_files": len(rows),
        "total_size_bytes": sum(size for _, size in rows),
    }


def test_saved_route_listing_keeps_legacy_rights_and_duplicates_unknown(tmp_path, capsys):
    listing = tmp_path.resolve() / "listing.json"
    _dump(listing, _listing([
        ("aaaaaaaa/_metadata.json", 24), ("aaaaaaaa/same.jpg", 9),
        ("bbbbbbbb/_metadata.json", 48), ("bbbbbbbb/same.jpg", 9),
        ("cccccccc/no-sidecar.jpg", 5),
    ]))
    assert inspect.main(["--listing", str(listing)]) == 0
    raw = capsys.readouterr().out
    report = json.loads(raw)
    assert report["batch_count"] == 3
    assert report["file_count"] == 5
    assert report["total_bytes"] == 95
    assert report["structure_counts"] == {"listing_incomplete_or_malformed": 1, "listing_structure_present": 2}
    assert report["metadata_shape_counts"] == {"unknown": 3}
    assert report["duplicates"] == {"evidence": "unverified_listing"}
    assert report["byte_evidence"] == "unverified_listing"
    assert report["rights"] == "unverified_requires_review"
    assert not any(mark in raw for mark in ("aaaaaaaa", "same.jpg", str(listing)))
    assert set(listing.parent.iterdir()) == {listing}


@pytest.mark.parametrize("path", ["../aaaaaaaa/photo.jpg", "/aaaaaaaa/photo.jpg", "aaaaaaaa/../photo.jpg",
                                  "aaaaaaaa/a/b.jpg", "aaaaaaaa/./photo.jpg", "aaaaaaaa/a\\b.jpg"])
def test_saved_listing_refuses_outside_or_nested_paths(path):
    with pytest.raises(ValueError, match="outside"):
        inspect.read_listing(_listing([(path, 1)]))


def test_saved_listing_refuses_repeated_paths_and_inconsistent_totals():
    with pytest.raises(ValueError, match="repeated"):
        inspect.read_listing(_listing([("aaaaaaaa/a.jpg", 1)] * 2))
    listing = _listing([("aaaaaaaa/a.jpg", 1)])
    listing["total_size_bytes"] += 1
    with pytest.raises(ValueError, match="totals disagree"):
        inspect.read_listing(listing)


def test_local_backlog_reads_bytes_reports_shapes_and_finds_only_exact_duplicates(tmp_path, capsys):
    workspace = tmp_path.resolve()
    root = workspace / "stage"
    root.mkdir()
    first = _batch(root, "aaaaaaaa", {"other-camera.jpg": b"same bytes"})
    (first / "rhodes_inbox_slug.txt").write_text("private", encoding="utf-8")
    _batch(root, "bbbbbbbb", {"bbbbbbbb-photo.jpg": b"same bytes"}, current=True)
    _batch(root, "cccccccc", {"other-camera.jpg": b"diff bytes"})
    _batch(root, "dddddddd", {}, expected_assets={"missing.jpg": b"anything"})
    _batch(root, "eeeeeeee", {"eeeeeeee-photo.jpg": b"mismatch"}, current=True,
           expected_assets={"eeeeeeee-photo.jpg": b"expected"})
    malformed = root / "ffffffff"
    malformed.mkdir()
    (malformed / "_metadata.json").write_text('{"job_id":"first","job_id":"second"}', encoding="utf-8")
    (root / "99999999").mkdir()
    destination = workspace / "reports"
    destination.mkdir(mode=0o700)
    private_map = destination / "map.json"
    assert inspect.main(["--root", str(root), "--write-private-map", str(private_map)]) == 0
    raw = capsys.readouterr().out
    aggregate = json.loads(raw)
    assert aggregate["structure_counts"] == {"incomplete": 2, "malformed": 2, "structurally_complete": 3}
    assert aggregate["metadata_shape_counts"] == {"manifest": 2, "legacy": 3, "unknown": 2}
    assert aggregate["issue_counts"]["routing_sidecar_present"] == 1
    assert aggregate["issue_counts"]["declared_checksum_or_size_mismatch"] == 1
    assert aggregate["duplicates"] == {
        "evidence": "sha256_of_observed_nonempty_media_files", "duplicate_media_groups": 1,
        "media_files_in_duplicate_groups": 2, "jobs_with_duplicate_media": 2,
        "duplicate_complete_batch_media_multisets": 1,
    }
    assert aggregate["rights"] == "unverified_requires_review"
    assert aggregate["media_decode"] == "not_checked"
    assert all(mark not in raw for mark in ("aaaaaaaa", "other-camera.jpg", "private@example.test", str(root)))
    assert stat.S_IMODE(private_map.stat().st_mode) == 0o600
    private = json.loads(private_map.read_text())
    assert private["jobs"]["aaaaaaaa"]["other_jobs_with_same_complete_media_multiset"] == ["bbbbbbbb"]
    assert private["jobs"]["cccccccc"]["media_files_sharing_digest"] == 0
    assert "private@example.test" not in private_map.read_text()
    assert "other-camera.jpg" not in private_map.read_text()
    assert not (root / "map.json").exists()


def test_duplicate_complete_batch_respects_multiplicity_and_excludes_orphans(tmp_path, capsys):
    root = tmp_path.resolve()
    _batch(root, "aaaaaaaa", {"a.jpg": b"bytes", "b.jpg": b"bytes"})
    _batch(root, "bbbbbbbb", {"three.jpg": b"bytes"})
    orphan = root / "cccccccc"
    orphan.mkdir()
    (orphan / "orphan.jpg").write_bytes(b"bytes")
    assert inspect.main(["--root", str(root)]) == 0
    aggregate = json.loads(capsys.readouterr().out)
    assert aggregate["duplicates"]["media_files_in_duplicate_groups"] == 4
    assert aggregate["duplicates"]["duplicate_complete_batch_media_multisets"] == 0


def test_record_and_verify_restore_detects_same_size_change_and_missing_sidecars(tmp_path, capsys):
    workspace = tmp_path.resolve()
    original = workspace / "origin"
    original.mkdir()
    _batch(original, "aaaaaaaa", {"a.jpg": b"same"})
    (original / "bbbbbbbb").mkdir()
    private = workspace / "private"
    private.mkdir(mode=0o700)
    snapshot = private / "snapshot.json"
    assert inspect.main(["--root", str(original), "--record-snapshot", str(snapshot)]) == 0
    capsys.readouterr()
    assert stat.S_IMODE(snapshot.stat().st_mode) == 0o600
    restored = workspace / "restore"
    shutil.copytree(original, restored)
    assert inspect.main(["--root", str(restored), "--compare-backup", str(snapshot)]) == 0
    assert json.loads(capsys.readouterr().out)["backup_verification"]["matches_operator_supplied_snapshot"]
    (restored / "aaaaaaaa" / "a.jpg").write_bytes(b"diff")
    (restored / "aaaaaaaa" / "_metadata.json").unlink()
    (restored / "bbbbbbbb").rmdir()
    rejected_output = private / "must-not-exist.json"
    assert inspect.main(["--root", str(restored), "--compare-backup", str(snapshot),
                         "--write-private-map", str(rejected_output)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["backup_verification"] == {
        "matches_operator_supplied_snapshot": False,
        "missing_jobs": 1, "extra_jobs": 0, "missing_files": 1, "extra_files": 0, "changed_files": 1,
    }
    assert not rejected_output.exists()


@pytest.mark.parametrize("kind", ["root_link", "parent_link", "job_link", "file_link", "hardlink", "fifo", "nested"])
def test_local_scan_refuses_links_non_regular_and_nested_inputs(tmp_path, capsys, kind):
    workspace = tmp_path.resolve()
    root = workspace / "local-copy"
    root.mkdir()
    batch = root / "aaaaaaaa"
    outside = workspace / "outside"
    outside.mkdir()
    external = outside / "file.jpg"
    external.write_bytes(b"never read")
    if kind == "root_link":
        root = workspace / "link"
        root.symlink_to(outside, target_is_directory=True)
    elif kind == "parent_link":
        parent = workspace / "parent-link"
        parent.symlink_to(workspace, target_is_directory=True)
        root = parent / root.name
    elif kind == "job_link":
        batch.symlink_to(outside, target_is_directory=True)
    else:
        batch.mkdir()
        entry = batch / "file.jpg"
        if kind == "file_link":
            entry.symlink_to(external)
        elif kind == "hardlink":
            os.link(external, entry)
        elif kind == "fifo":
            os.mkfifo(entry)
        else:
            entry.mkdir()
    with pytest.raises(SystemExit):
        inspect.main(["--root", str(root)])
    result = capsys.readouterr()
    assert not result.out
    assert str(outside) not in result.err


def test_snapshot_mutation_after_read_fails_before_private_or_public_receipt(tmp_path, capsys, monkeypatch):
    workspace = tmp_path.resolve()
    root = workspace / "input"
    root.mkdir()
    early = _batch(root, "aaaaaaaa", {"mutates.jpg": b"original"}) / "mutates.jpg"
    _batch(root, "bbbbbbbb", {"trigger.jpg": b"different"})
    private = workspace / "reports"
    private.mkdir(mode=0o700)
    map_path = private / "never-written.json"
    from scripts import staging_source_snapshot

    read_file = staging_source_snapshot._read_file

    def read_then_mutate(fd, name, expected, capture):
        result = read_file(fd, name, expected, capture)
        if name == "trigger.jpg":
            early.write_bytes(b"mutated!")
        return result

    monkeypatch.setattr(staging_source_snapshot, "_read_file", read_then_mutate)
    with pytest.raises(SystemExit):
        inspect.main(["--root", str(root), "--write-private-map", str(map_path)])
    result = capsys.readouterr()
    assert "changed during inspection" in result.err
    assert not result.out
    assert not map_path.exists()


def test_private_output_refuses_open_parent_source_root_git_and_existing_files(tmp_path, capsys):
    workspace = tmp_path.resolve()
    root = workspace / "input"
    root.mkdir(mode=0o700)
    private = workspace / "private"
    private.mkdir(mode=0o700)
    existing = private / "existing.json"
    existing.write_bytes(b"prior")
    git = workspace / "repository"
    git.mkdir(mode=0o700)
    (git / ".git").mkdir()
    open_dir = workspace / "open"
    open_dir.mkdir(mode=0o755)
    for denied, reason in (
        (root / "inside.json", "outside the inspected staging root"), (existing, "could not inspect"),
        (git / "in-git.json", "outside Git"), (open_dir / "world-readable.json", "owner-only"),
    ):
        with pytest.raises(SystemExit):
            inspect.main(["--root", str(root), "--write-private-map", str(denied)])
        result = capsys.readouterr()
        assert reason.lower() in result.err.lower()
        assert not result.out
    assert existing.read_bytes() == b"prior"


def test_private_output_never_leaves_a_partial_report_when_write_fails(tmp_path, capsys, monkeypatch):
    workspace = tmp_path.resolve()
    root = workspace / "input"
    root.mkdir()
    private = workspace / "private"
    private.mkdir(mode=0o700)

    def full_disk(_):
        raise OSError("synthetic sync failure")

    monkeypatch.setattr(inspect.os, "fsync", full_disk)
    with pytest.raises(SystemExit):
        inspect.main(["--root", str(root), "--write-private-map", str(private / "map.json")])
    assert not capsys.readouterr().out
    assert not list(private.iterdir())
