"""File scans in batches while retaining immutable intake and curator decisions."""

import json
from hashlib import sha256

from bs4 import BeautifulSoup

from tests.test_curator_evidence_exchange import _HEADERS, archive


def _selection(app, current, *rows, **changes):
    return {"b": current.batch_id, "p": current.photo_id, "csrf": app.state.csrf,
            "action": "save", "editor": "Fixture curator", "field": "album", "text": "Edited album",
            "selected": [f"{row.key}|{row.filing_revision}" for row in rows], **changes}


def test_organize_filing_and_undo_keep_originals_and_review(archive):
    app, operator, items = archive
    desk = app.state.desk
    front, other = items["postcard-front.jpg"], items["station.jpg"]
    before = sha256((front.bundle / "intake.json").read_bytes()).hexdigest()
    form = _selection(app, front, front, other)
    page = operator.get("/organize", params={"b": front.batch_id, "p": front.photo_id})
    assert page.status_code == 200 and "private-street.jpg" not in page.text
    assert BeautifulSoup(page.text, "html.parser").select_one('input[name=selected][checked]')["value"] == form["selected"][0]
    assert operator.post("/organize", data=form, headers=_HEADERS).status_code == 303
    assert operator.post("/organize", data=form, headers=_HEADERS).status_code == 400
    batch = [row for row in desk.items() if row.batch_id == front.batch_id]
    assert {row.primary["album"] for row in batch} == {"Edited album"}
    assert sha256((front.bundle / "intake.json").read_bytes()).hexdigest() == before
    assert not any(row.history for row in batch)
    front = desk.find(front.batch_id, front.photo_id)
    assert operator.post("/organize", data=_selection(app, front, front, field="event", text="Station opening"), headers=_HEADERS).status_code == 303
    assert "postcard-front.jpg" in operator.get("/", params={"q": "Station opening"}).text
    front = desk.find(front.batch_id, front.photo_id)
    assert operator.post("/organize", data=_selection(app, front, front, action="undo"), headers=_HEADERS).status_code == 303
    result = desk.find(front.batch_id, front.photo_id)
    assert result.primary["album"] == "Edited album" and not result.primary.get("event")
    assert result.filing_revision > front.filing_revision


def test_organization_rejects_wrong_scope_stale_bulk_and_bad_position(archive):
    app, operator, items = archive
    desk = app.state.desk
    one, two, elsewhere = items["postcard-front.jpg"], items["station.jpg"], items["private-street.jpg"]
    def send(data):
        return operator.post("/organize", data=data, headers=_HEADERS).status_code
    assert send(_selection(app, one, one, elsewhere)) == 400
    assert send(_selection(app, one, one, field="rights", text="public")) == 400
    assert send(_selection(app, one, one, field="sequence", text="-1")) == 400
    assert send(_selection(app, one, one, csrf="stale")) == 403
    assert send(_selection(app, one, two, field="sequence", text="5")) == 303
    assert send(_selection(app, one, one, two)) == 400
    assert desk.find(one.batch_id, one.photo_id).filing_revision == 0
    assert desk.items()[0].key == two.key
    assert json.loads((one.bundle / "intake.json").read_text())["rights"] == "Private review only"


def test_large_queue_bounds_markup_and_retains_selected_scan():
    from types import SimpleNamespace
    from scripts.curator_desk_ui import queue_list

    items = [SimpleNamespace(key=str(i), batch_id="batch", photo_id=str(i), state="unknown", reviewer="Reader",
                             title=f"Scan {i}") for i in range(85)]
    html = queue_list(items, items[68], {"collection": "test"}, "form-token", set())
    doc = BeautifulSoup(html, "html.parser")
    assert len(doc.select(".queue-list li")) == 40
    assert doc.select_one(".queue-list")["start"] == "41"
    assert "Scan 68" in doc.select_one('[aria-current="true"]').get_text()
    groups = doc.select('nav[aria-label="Queue groups"] a')
    assert [link.get_text() for link in groups] == ["Previous group", "Next group"]
    assert "p=80" in groups[1]["href"] and "collection=test" in groups[1]["href"]


def test_filing_undo_walks_back_to_intake_and_preserves_every_event(archive):
    from scripts.curator_organization import ledger

    app, operator, items = archive
    start = items["postcard-front.jpg"]
    def current():
        return app.state.desk.find(start.batch_id, start.photo_id)
    def change(**kw):
        row = current()
        return operator.post("/organize", data=_selection(app, row, row, **kw), headers=_HEADERS).status_code
    assert change(field="album", text="Envelope A") == 303
    assert change(field="event", text="Outing") == 303
    assert change(action="undo") == 303
    assert current().primary["album"] == "Envelope A" and not current().primary.get("event")
    # The initial pilot had only revision snapshots. Reopen this populated history and undo again.
    with ledger(app.state.desk.workspace, write=True) as db:
        db.execute("DROP TABLE filing_undo")
    assert change(action="undo") == 303
    assert current().primary["album"] == start.primary["album"] and not current().primary.get("event")
    assert change(action="undo") == 400
    assert change(field="branch", text="Practice branch") == 303
    assert change(action="undo") == 303
    assert current().primary["branch"] == start.primary["branch"]
    with ledger(app.state.desk.workspace) as db:
        assert db.execute("SELECT COUNT(*) FROM filing WHERE item=?", (start.key,)).fetchone()[0] == 6
