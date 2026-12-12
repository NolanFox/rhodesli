"""Synthetic local backup writes only. No routes or external stores."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app import main, engagement_routes as engagement


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(engagement, "_annotations_cache", None)
    return tmp_path


def pending(key):
    return {
        "annotation_id": key,
        "target_type": "photo",
        "target_id": key,
        "community_id": "fixture",
        "community_slug": "fixture",
        "status": "pending",
    }


def interleave_full_save(monkeypatch, other):
    write = engagement._write_annotations_json

    def interleave(data):
        write(other)
        return write(data)

    monkeypatch.setattr(engagement, "_write_annotations_json", interleave)


@pytest.mark.parametrize("source", ["json", "postgres"])
def test_pending_backup_reads_after_interleaved_save(local, monkeypatch, source):
    monkeypatch.setattr(main, "DATA_SOURCE", source)
    path = local / "annotations.json"
    path.write_text(json.dumps({"schema_version": 1, "annotations": {"old": {"value": "stale"}}}))
    other = {"schema_version": 1, "extra": "keep", "annotations": {"old": {"value": "fresh"}, "a": pending("a")}}
    interleave_full_save(monkeypatch, other)
    assert engagement._record_pending_backup("b", pending("b")) is True
    expected = {**other, "annotations": {**other["annotations"], "b": pending("b")}}
    assert json.loads(path.read_text()) == expected
    assert engagement._annotations_cache == (expected if source == "json" else None)


def test_pending_backup_rechecks_previous_row(local, monkeypatch):
    path = local / "annotations.json"
    old = pending("a")
    path.write_text(json.dumps({"schema_version": 1, "annotations": {"a": old}}))
    reviewed = {"schema_version": 1, "annotations": {"a": {**old, "status": "approved"}}}
    interleave_full_save(monkeypatch, reviewed)
    assert engagement._record_pending_backup("a", {**old, "value": "late"}, previous=old) is False
    assert json.loads(path.read_text()) == reviewed
    assert engagement._annotations_cache is None


def test_correction_appends_once_to_current_history(local):
    path = local / "corrections_log.json"
    path.write_text(json.dumps({"schema_version": 1, "corrections": [{"id": "old", "value": "stale"}]}))
    late = main._load_corrections_log()
    late["corrections"].append({"id": "b"})
    current = {"schema_version": 1, "extra": "keep", "corrections": [{"id": "old", "value": "fresh"}, {"id": "a"}]}
    path.write_text(json.dumps(current))
    main._save_corrections_log(late)
    main._save_corrections_log(late)
    assert json.loads(path.read_text()) == {**current, "corrections": [*current["corrections"], {"id": "b"}]}


@pytest.mark.parametrize(
    "contents",
    [
        '{"corrections":',
        '{"schema_version": 1, "corrections": {}}',
        '{"schema_version": 1, "corrections": [{"id": "a", "value": "different"}]}',
    ],
)
def test_correction_does_not_replace_damaged_or_conflicting_log(local, contents):
    path = local / "corrections_log.json"
    path.write_text(contents)
    with pytest.raises(ValueError):
        main._save_corrections_log({"schema_version": 1, "corrections": [{"id": "a"}]})
    assert path.read_text() == contents


# Attempt once from a separate interpreter. Never block on the writer.
LOCK_PROBE = """
import fcntl, sys
with open(sys.argv[1], "a") as guard:
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(0)
    sys.exit("second writer acquired the backup lock")
"""


@pytest.mark.parametrize("filename", ["annotations.json", "corrections_log.json"])
def test_second_process_excluded_during_read_and_replace(local, monkeypatch, filename):
    path = local / filename
    lock = path.with_suffix(".json.lock")
    seen = []
    read_text, replace = Path.read_text, os.replace

    def check_lock(stage):
        subprocess.run([sys.executable, "-I", "-S", "-c", LOCK_PROBE, str(lock)], check=True, timeout=10)
        seen.append(stage)

    def read(source, *args, **kwargs):
        if source == path:
            check_lock("read")
        return read_text(source, *args, **kwargs)

    def publish(src, dst):
        if Path(dst) == path:
            check_lock("replace")
        return replace(src, dst)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(os, "replace", publish)
    if filename == "annotations.json":
        assert engagement._record_pending_backup("a", pending("a"))
    else:
        main._save_corrections_log({"schema_version": 1, "corrections": [{"id": "a"}]})
    assert seen == ["read", "replace"]
