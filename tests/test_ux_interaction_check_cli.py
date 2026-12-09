"""ux_interaction_check CLI must never pass vacuously (photo-intel verifier finding)."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ux_interaction_check.py"


def test_only_timestamp_without_arguments_is_an_error(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path / "o.json"), "--only-timestamp"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "required" in (r.stderr + r.stdout)
    assert not (tmp_path / "o.json").exists()


def test_partial_timestamp_arguments_are_an_error(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path / "o.json"), "--only-timestamp",
                        "--timestamp-photo", "x"], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0


def test_empty_run_list_is_not_ok():
    src = SCRIPT.read_text()
    assert 'out["ok"] = bool(out["runs"]) and' in src


def test_negative_control_targets_capture_date_fields_only():
    src = SCRIPT.read_text()
    assert "CAPTURE_DATE_SELECTOR" in src and 'f"Date: {year}" not in body' not in src
    assert "must be an ISO date YYYY-MM-DD" in src  # expected timestamp format is explicit
    for testid in ("photo-meta-date-taken", "ai-date-field", "photo-date-badge"):
        assert testid in src


def test_metadata_date_row_has_a_testid():
    from fasthtml.common import to_xml

    from app.engagement_routes import _photo_metadata_display

    html = to_xml(_photo_metadata_display({"date_taken": "1925", "date_taken_source": "human"}))
    assert 'data-testid="photo-meta-date-taken"' in html


def test_both_ai_date_renders_are_marked():
    src = (SCRIPT.parents[1] / "app" / "components" / "photo_analysis.py").read_text()
    assert src.count('data_testid="ai-date-field"') >= 2
