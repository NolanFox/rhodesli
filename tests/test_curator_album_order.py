"""Album sequencing through the local operator routes and the append-only filing ledger."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.parse import parse_qs, urlencode, urlsplit

from bs4 import BeautifulSoup
import pytest

from scripts.curator_organization import refile
from tests.test_curator_evidence_exchange import _HEADERS, _client, archive


@pytest.fixture
def filed_album(archive):
    app, operator, items = archive
    desk = app.state.desk
    front, station, outside = (items[name] for name in ("postcard-front.jpg", "station.jpg", "private-street.jpg"))
    refile(desk.workspace, {item.key: item.filing_revision for item in (front, station, outside)},
           editor="Fixture curator", updates={"album": "Archive walk", "sequence": "7"})
    return app, operator, front, station, outside


def _form(app, current, *, action="save", **positions):
    desk = app.state.desk
    items = [item for item in desk.items() if item.collection_ref == current.collection_ref and not item.is_companion]
    return {
        "b": current.batch_id, "p": current.photo_id, "album": "Archive walk", "csrf": app.state.csrf,
        "item": [f"{item.key}|{item.filing_revision}" for item in items],
        "position": [positions.get(item.title, item.primary.get("sequence", "")) for item in items],
        "editor": "Fixture curator", "action": action,
    }


def _get(operator, current):
    return operator.get("/organize/order", params={"b": current.batch_id, "p": current.photo_id})


def _post(operator, form):
    return operator.post("/organize/order", data=form, headers=_HEADERS)


def _positions(app, front):
    return {item.title: item.primary.get("sequence", "") for item in app.state.desk.items()
            if item.collection_ref == front.collection_ref}


def test_tied_positions_and_two_undos_preserve_the_photo_and_verso(filed_album):
    app, operator, front, station, _ = filed_album
    before = sha256((front.bundle / "intake.json").read_bytes()).hexdigest()
    original = _positions(app, front)
    first = _get(operator, front)
    doc = BeautifulSoup(first.text, "html.parser")
    assert [field["value"] for field in doc.select('input[name="position"]')] == ["7", "7"]
    assert "postcard-back.jpg" not in first.text and "private-street.jpg" not in first.text
    assert _post(operator, _form(app, front)).headers["location"].find("saved=unchanged") >= 0
    assert _post(operator, _form(app, front, **{front.title: "11", station.title: ""})).status_code == 303
    first_positions = _positions(app, front)
    assert (first_positions[front.title], first_positions["postcard-back.jpg"], first_positions[station.title]) == ("11", "11", "")
    assert _post(operator, _form(app, front, **{station.title: "22"})).status_code == 303
    for expected in (first_positions, original):
        doc = BeautifulSoup(_get(operator, front).text, "html.parser")
        undo_id = doc.select_one('input[name="undo_order"]')["value"]
        assert _post(operator, {**_form(app, front, action="undo"), "undo_order": undo_id}).status_code == 303
        assert _positions(app, front) == expected
    assert "Undo latest album order" not in _get(operator, front).text
    assert sha256((front.bundle / "intake.json").read_bytes()).hexdigest() == before


def test_duplicate_cross_collection_and_malformed_positions_are_rejected(filed_album):
    app, operator, front, station, outside = filed_album
    original = _positions(app, front)
    form = _form(app, front, **{front.title: "1", station.title: "2"})
    forged = {**form, "item": [form["item"][0], f"{outside.key}|{app.state.desk.find(outside.batch_id, outside.photo_id).filing_revision}"]}
    assert _post(operator, forged).status_code == 409
    assert _post(operator, {**form, "item": [form["item"][0]] * 2}).status_code == 400
    assert _post(operator, {**form, "position": ["4", "-1"]}).status_code == 400
    assert _post(operator, {**form, "csrf": "bad-token"}).status_code == 403
    assert operator.post("/organize/order", data=form, headers={"Origin": "http://127.0.0.1:9999"}).status_code == 403
    assert _get(_client(app), front).status_code == 401
    assert _positions(app, front) == original


def test_concurrent_order_forms_have_one_winner_and_newer_filing_blocks_undo(filed_album):
    app, operator, front, station, _ = filed_album
    first = _form(app, front, **{front.title: "12", station.title: "14"})
    second = _form(app, front, **{front.title: "22", station.title: "24"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(lambda form: _post(operator, form).status_code, (first, second))
    assert sorted((a, b)) == [303, 409]
    winning_positions = _positions(app, front)
    assert (winning_positions[front.title], winning_positions[station.title]) in {("12", "14"), ("22", "24")}
    current_station = app.state.desk.find(station.batch_id, station.photo_id)
    refile(app.state.desk.workspace, {current_station.key: current_station.filing_revision}, editor="Fixture curator",
           updates={"event": "Newer filing"})
    doc = BeautifulSoup(_get(operator, front).text, "html.parser")
    undo_id = doc.select_one('input[name="undo_order"]')["value"]
    undo = _post(operator, {**_form(app, front, action="undo"), "undo_order": undo_id})
    assert undo.status_code == 409 and "newer filing has been kept" in undo.text
    assert _positions(app, front) == winning_positions
    assert app.state.desk.find(station.batch_id, station.photo_id).primary["event"] == "Newer filing"


def test_album_round_trip_keeps_review_filters_and_side_while_scan_matches(filed_album):
    app, operator, front, _, _ = filed_album
    desk = app.state.desk
    back = next(item for item in desk.items() if item.title == "postcard-back.jpg")
    filters = {"collection": front.collection_ref, "album": "Archive walk", "state": "unknown", "q": "-back",
               "b": front.batch_id, "p": front.photo_id, "side": back.primary["asset_ref"]}

    def anchor(response, title):
        doc = BeautifulSoup(response.text, "html.parser")
        return next(link["href"] for link in doc.find_all("a") if link.get_text(strip=True) == title)

    organizer = anchor(operator.get("/", params=filters), "Organize scans") + "&search=postcard"
    order = anchor(operator.get(organizer), "Order this album")
    state = parse_qs(urlsplit(order).query)
    remembered = {key: values[0] for key, values in state.items()
                  if key.startswith("return_") or key in {"review_context", "side", "search"}}
    saved = _post(operator, {**_form(app, front, **{front.title: "12"}), **remembered})
    assert saved.status_code == 303
    restored_organizer = anchor(operator.get(saved.headers["location"]), "Return to Organize scans")
    assert parse_qs(urlsplit(restored_organizer).query)["search"] == ["postcard"]
    review = anchor(operator.get(restored_organizer), "Return to this scan")
    assert parse_qs(urlsplit(review).query) == {key: [value] for key, value in filters.items()}

    now = desk.find(front.batch_id, front.photo_id)
    refile(desk.workspace, {now.key: now.filing_revision}, editor="Fixture curator", updates={"album": "Other album"})
    anchor_review = anchor(operator.get(restored_organizer), "Return to this scan")
    assert parse_qs(urlsplit(anchor_review).query) == {
        key: [filters[key]] for key in ("collection", "b", "p", "side")
    }
