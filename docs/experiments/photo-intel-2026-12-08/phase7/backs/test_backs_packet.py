"""Generated records and controls only."""
import sys
from pathlib import Path

import pytest

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(str(Path(__file__).parent))
    import backs_packet as bp


def test_repeat_selection_and_ids():
    rows = {k: dict(sha=f"{k:03d}", base=str(k)) for k in range(105)}
    lists = dict(suffix=list(range(40)), ink=list(range(30, 70)), blind=list(range(65, 105)))
    entries = bp.order(lists, rows)
    assert entries == bp.order({k: list(reversed(v)) for k, v in lists.items()}, rows)
    assert len(entries) == len({row["id"] for row in entries}) == 116
    assert len({r["key"] for r in entries if r["group"] == "repeat"}) == 5
    assert all(set(r["id"]) <= set(bp.ALPHABET) and len(r["id"]) == 8 for r in entries)


def test_generated_cells_and_bad_freeze(tmp_path):
    entries = [dict(group=g, variant=i, id="ABCDEFGH") for g in ("positive", "negative") for i in range(2)]
    sheet = bp.sheet(entries, {}, tmp_path, {})
    assert sheet.size == (1600, 1600) and sheet.mode == "RGB" and not sheet.getexif()
    assert sheet.getpixel((799, 65)) == (255, 255, 255)
    (tmp_path / "PROTOCOL.sha256").write_text("bad")
    with pytest.raises(ValueError, match="Freeze"):
        bp.lock(tmp_path, True)
    assert not (tmp_path / "lists.json").exists()
