"""The local detector suggests geometry and the curator retains the final decision."""

from urllib.parse import urlencode

from bs4 import BeautifulSoup
import pytest

from scripts.curator_region_hints import prepare, prepared
from scripts.rehearsals.archive_album import compare_scrfd
from tests.test_curator_regions import oriented_scan
from tests.test_private_curator import HEADERS, import_scans, session  # noqa: F401


def form_data(response, selector):
    form = BeautifulSoup(response.text, "html.parser").select_one(selector)
    return {field["name"]: field.get("value", "") for field in form.select("input[name]")}


def test_hint_review_correct_hide_restore_and_replay(session, monkeypatch, tmp_path):
    client, desk, csrf = session
    assert import_scans(session, [("group.jpg", oriented_scan())]).status_code == 303
    (item,) = desk.items()
    query = urlencode(dict(b=item.batch_id, p=item.photo_id, asset=item.primary["asset_ref"]))
    url = "/regions?" + query
    assert "Find possible faces on this scan" in client.get(url).text
    weights = tmp_path / "det_10g.onnx"
    weights.write_bytes(b"fixture detector")
    monkeypatch.setattr(compare_scrfd, "load_detector", lambda path: object())

    def detector(_model, pixels):
        assert pixels.shape == (80, 50, 3)
        return {
            "baseline": [{"bounds": [-1, 3, 12, 15], "score": 0.8}],
            "tile_additions": [{"bounds": [26, 17, 33, 28], "score": 0.6}],
        }

    monkeypatch.setattr(compare_scrfd, "scan", detector)
    assert prepare(desk, item, item.primary, weights) == 2
    rows = prepared(item, item.primary, (50, 80))
    assert rows[0]["x1"] == 0 and rows[1]["method"] == "Tile"
    selected = url + "&hint=" + rows[0]["id"]
    page = client.get(selected)
    assert page.status_code == 200
    form = form_data(page, "form[data-region-picker]")
    assert form["x1"] == "0" and form["y2"] == "15"
    hide = dict(form, action="hide_hint")
    assert client.post("/regions", data=hide, headers=HEADERS).status_code == 200
    assert client.post("/regions", data=hide, headers=HEADERS).status_code == 400
    assert client.get(selected).status_code == 400
    restored = prepared(item, item.primary, (50, 80))[0]
    assert restored["hidden"]
    assert (
        client.post(
            "/regions", data=dict(hide, action="show_hint", hint_revision=str(restored["revision"])), headers=HEADERS
        ).status_code
        == 200
    )
    assert client.post("/regions", data=dict(form, action="propose"), headers=HEADERS).status_code == 400
    form = form_data(client.get(selected), "form[data-region-picker]")
    response = client.post("/regions", data=dict(form, action="propose", x1="1"), headers=HEADERS)
    assert response.status_code == 200
    (item,) = desk.items()
    assert len(item.manual_regions) == 1 and not item.history
    (row,) = item.manual_regions.values()
    assert row["x1"] == 1 and row["related_region"] == "hint-" + rows[0]["id"]
    assert prepare(desk, item, item.primary, weights) == 2
    assert len(prepared(item, item.primary, (50, 80))) == 1
    assert prepared(item, item.primary, (80, 50)) is None
    weights.write_bytes(b"different detector")
    with pytest.raises(ValueError, match="different weights"):
        prepare(desk, item, item.primary, weights)
