"""File scans in batches while retaining immutable intake and curator decisions."""

import io
import json
from hashlib import sha256

from bs4 import BeautifulSoup
from PIL import Image

from tests.test_curator_evidence_exchange import _HEADERS, _client, archive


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


def test_contact_sheet_previews_are_small_private_derivatives(archive):
    app, operator, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    sheet = operator.get("/organize", params={"b": front.batch_id, "p": front.photo_id})
    images = BeautifulSoup(sheet.text, "html.parser").select("[data-filing-scan] img")
    assert len(images) == 2 and all(img["loading"] == "lazy" for img in images)
    assert not any(back.photo_id in img["src"] for img in images)
    preview = operator.get(images[0]["src"])
    assert preview.headers["cache-control"] == "no-store, private"
    with Image.open(io.BytesIO(preview.content)) as image:
        assert image.format == "JPEG" and image.size == (360, 191)
        assert image.getexif().get(270) is None
    assert _client(app).get(images[0]["src"]).status_code == 401
    assert operator.get(f"/organize/preview/{back.batch_id}/{back.photo_id}").status_code == 404


def test_grouped_filing_undo_restores_one_edit_and_preserves_search(archive):
    app, operator, items = archive
    one, other = items["postcard-front.jpg"], items["station.jpg"]
    desk = app.state.desk

    def grouped(*rows, **changes):
        form = _selection(app, one, *rows, **changes)
        del form["field"], form["text"]
        return operator.post("/organize", data=form, headers=_HEADERS)

    first = grouped(one, other, update_album="Sorting album", update_branch="North")
    assert first.status_code == 303
    current = lambda row: desk.find(row.batch_id, row.photo_id)
    invalid = grouped(current(one), current(other), update_album="Invalid", update_sequence="bad")
    assert invalid.status_code == 400
    # The second scan is stale, so even the first valid selection keeps its earlier filing.
    stale = grouped(current(one), other, update_event="Stale")
    assert stale.status_code == 400
    assert current(one).primary["album"] == "Sorting album"
    assert not current(one).primary.get("event")
    saved = grouped(current(one), current(other), search="Sorting album", clear="branch",
                    update_event="Trip", update_sequence="04")
    assert saved.status_code == 303
    assert "search=Sorting+album" in saved.headers["location"]
    page = operator.get(saved.headers["location"])
    assert not BeautifulSoup(page.text, "html.parser").select('input[name="selected"][checked]')
    for row in (current(one), current(other)):
        assert {field: row.primary[field] for field in ("album", "branch", "event", "sequence")} == {
            "album": "Sorting album", "branch": "", "event": "Trip", "sequence": "4"
        }
    assert grouped(current(one), current(other), action="undo").status_code == 303
    for row in (current(one), current(other), current(items["postcard-back.jpg"])):
        assert (row.primary["album"], row.primary["branch"]) == ("Sorting album", "North")
        assert not row.primary.get("event") and not row.primary.get("sequence")


def test_large_queue_bounds_markup_and_retains_selected_scan():
    from types import SimpleNamespace
    from scripts.curator_desk_ui import queue_list

    items = [SimpleNamespace(key=str(i), batch_id="batch", photo_id=str(i), state="unknown", reviewer="Reader",
                             display_title=f"Scan {i}") for i in range(85)]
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
