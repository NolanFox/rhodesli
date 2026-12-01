"""Scoped record and photo evidence across two versions of one private GEDCOM."""

import sqlite3

from scripts import curator_evidence as evidence
from scripts import curator_genealogy as genealogy
from scripts.curator_desk_ui import item_url
from scripts.curator_person_research import research_url
from tests.test_curator_evidence_exchange import archive, _client
from tests.test_curator_genealogy import GEDCOM

TREE = (
    GEDCOM.replace(
        b"1 NAME Alex /Val\xc3\xa9/\n1 NAME Alexis",
        b"1 NAME Alex /Val\xc3\xa9/\n2 SOUR @S1@\n3 PAGE sheet 45\n1 NAME Alexis",
        1,
    )
    .replace(b"1 NAME Rowan /Vale/", b"1 NAME Rowan /Vale/\n1 SOUR @S2@\n2 PAGE entry 6")
    .replace(
        b"0 TRLR",
        b"0 @S1@ SOUR\n1 TITL Synthetic address book\n0 @S2@ SOUR\n1 TITL Synthetic parish register\n1 _URL https://example.test/entry-6\n0 TRLR",
    )
)


def person(workspace, scope, source, xref):
    return genealogy.lookup_person(workspace, scope, genealogy._ref(scope, source["digest"], xref))


def seed(desk, items):
    front, back, station = [items[k] for k in ("postcard-front.jpg", "postcard-back.jpg", "station.jpg")]
    scope = front.collection_ref
    before = genealogy.import_reference(desk.workspace, scope, "first.ged", TREE)
    old = person(desk.workspace, scope, before, "@I1@")
    desk.review(
        front,
        "photo",
        "",
        "human_confirmed",
        "First reviewer",
        "Signed stamp on the back names the sitter.",
        person_ref=old["id"],
    )
    father = person(desk.workspace, scope, before, "@I3@")
    desk.review(
        station, "photo", "", "human_confirmed", "Second reviewer", "Album register entry six.", person_ref=father["id"]
    )
    proposal = evidence.propose(
        station.bundle,
        station.photo_id,
        source_photo_id=station.photo_id,
        kind="historical_context",
        locator="Printed index, column 2",
        citation="Collection inventory, entry 6",
        source_excerpt="Practice footnote",
        interpretation="On the platform in June.",
        provenance="human",
        author="Fixture",
        confidence="clear",
        verbatim="",
    )
    evidence.decide(
        station.bundle,
        proposal["id"],
        outcome="accepted",
        reviewer="Another reviewer",
        reviewed_text="At the station in June.",
    )
    # The same pointer was reassigned in an incompatible export.
    after = genealogy.import_reference(
        desk.workspace, scope, "second.ged", TREE.replace(b"Alex /Val\xc3\xa9/", b"Riley /Quinn/", 1)
    )
    new = person(desk.workspace, scope, after, "@I1@")
    return front, back, station, old, father, new


def test_current_exact_scope_relatives_sources_versions_and_undo(archive):
    app, operator, items = archive
    desk = app.state.desk
    front, back, station, old, father, new = seed(desk, items)

    def url(ref, origin=front):
        return research_url(origin, "photo", item_url(origin, {"q": "postcard"}, side=back.primary["asset_ref"]), ref)

    html = operator.get(url(old["id"])).text
    assert "Earlier loaded reference" in html and "Confirmed photographs (1)" in html
    assert "Signed stamp" in html and "Synthetic address book" in html and "sheet 45" in html
    assert "Riley Quinn" in html and "Rowan Vale" in html and "Casey Field" in html
    assert "Album register entry six" not in html and "private-street.jpg" not in html
    parent = operator.get(url(father["id"])).text
    assert "Synthetic parish register" in parent and "Collection inventory, entry 6" in parent
    assert "At the station in June." in parent and "Album register entry six" in parent and "Alex Valé" in parent
    assert 'href="https://example.test/entry-6" target="_blank" rel="noopener noreferrer"' in parent
    assert "Practice footnote" not in parent
    assert "Confirmed photographs (0)" in operator.get(url(new["id"])).text
    namesake = genealogy._ref(front.collection_ref, old["digest"], "@I2@")
    assert "Confirmed photographs (0)" in operator.get(url(namesake)).text
    foreign = operator.get(url(old["id"], items["private-street.jpg"]))
    assert foreign.status_code == 404 and "Alex Valé" not in foreign.text
    assert _client(app).get(url(old["id"])).status_code == 401
    front = desk.find(front.batch_id, front.photo_id)
    latest = front.head("photo")
    desk.review(front, "photo", latest["revision"], "undo", "First reviewer", "Reverse previous confirmation")
    assert "Confirmed photographs (0)" in operator.get(url(old["id"])).text


def test_upgrade_restores_original_record_references_and_indexed_sources(tmp_path):
    old = genealogy.import_reference(tmp_path, "a", "tree.ged", TREE)
    ref = genealogy._ref("a", old["digest"], "@I1@")
    with sqlite3.connect(tmp_path / "curator-genealogy.sqlite3") as db:
        for table, c in (("person", "children"), ("person", "citations"), ("source", "research_indexed")):
            db.execute(f"ALTER TABLE {table} DROP COLUMN {c}")
        db.execute("PRAGMA user_version=3")
    legacy = genealogy.lookup_person(tmp_path, "a", ref)
    assert legacy["research_indexed"] == 0 and not legacy["citations"]
    genealogy.import_reference(tmp_path, "a", "renamed.ged", TREE)
    current = genealogy.lookup_person(tmp_path, "a", ref)
    assert current["filename"] == "tree.ged" and current["research_indexed"] == 1
    assert current["citations"] == [
        {"fact": "Alex Valé", "xref": "@S1@", "title": "Synthetic address book", "page": "sheet 45"}
    ]
