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
