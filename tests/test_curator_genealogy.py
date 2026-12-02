"""Synthetic GEDCOM import and the explicit, scoped human-review link."""

import hashlib
import io
import re
from urllib.parse import urlencode

import pytest
from PIL import Image
from starlette.testclient import TestClient

from scripts import curator_genealogy as genealogy
from scripts.private_curator import create_app


GEDCOM = """0 HEAD
1 SOUR Synthetic fixture
1 GEDC
2 VERS 5.5.1
2 FORM LINEAGE-LINKED
1 CHAR UTF-8
1 DATE 3 MAY 2020
0 @I1@ INDI
1 NAME Alex /Valé/
1 NAME Alexis /Valé/
1 BIRT
2 DATE ABT 1901
1 DEAT
2 DATE BET 1972 AND 1976
1 FAMC @F1@
1 FAMS @F2@
0 @I2@ INDI
1 NAME Alex /Valé/
1 BIRT
2 DATE 1927
0 @I3@ INDI
1 NAME Rowan /Vale/
0 @I4@ INDI
1 NAME Terry /Brook/
0 @I5@ INDI
1 NAME Casey /Field/
0 @F1@ FAM
1 HUSB @I3@
1 WIFE @I4@
1 CHIL @I1@
0 @F2@ FAM
1 HUSB @I1@
1 WIFE @I5@
0 TRLR
""".encode()
_ORIGIN = "http://127.0.0.1:8765"
_HEADERS = {"Origin": _ORIGIN}


def _test_client(app):
    return TestClient(app, base_url=_ORIGIN, client=("127.0.0.1", 50000), follow_redirects=False)


def _png(color):
    with io.BytesIO() as stream:
        Image.new("RGB", (60, 60), color).save(stream, "PNG")
        return stream.getvalue()


def test_gedcom_versions_keep_exact_references_and_explicit_source_context(tmp_path):
    workspace = tmp_path / "desk"
    workspace.mkdir(mode=0o700)
    original = tmp_path / "sample.ged"
    original.write_bytes(GEDCOM)
    first = genealogy.import_reference(workspace, "collection-a", original.name, original.read_bytes())
    assert first["filename"] == "sample.ged" and first["header_date"] == "3 MAY 2020"
    assert first["digest"] == hashlib.sha256(GEDCOM).hexdigest()
    assert first["person_count"] == 5
    matches, more = genealogy.search(workspace, "collection-a", first["digest"], "Vale Alex")
    assert not more and {match["xref"] for match in matches} == {"@I1@", "@I2@"}
    dated = next(match for match in matches if match["xref"] == "@I1@")
    assert dated["birth"] == "ABT 1901" and dated["death"] == "BET 1972 AND 1976"
    assert dated["alternate_names"] == ["Alexis Valé"]
    assert {value["name"] for value in dated["parents"]} == {"Rowan Vale", "Terry Brook"}
    assert dated["partners"] == [{"xref": "@I5@", "name": "Casey Field"}]
    assert genealogy.search(workspace, "collection-a", first["digest"], "Alexis")[0][0]["id"] == dated["id"]
    assert genealogy.lookup_person(workspace, "collection-b", dated["id"]) is None
    assert genealogy.search(workspace, "collection-b", first["digest"], "Alex")[0] == []
    assert genealogy.import_reference(workspace, "collection-a", "renamed.ged", GEDCOM) == first
    new = genealogy.import_reference(workspace, "collection-a", original.name, GEDCOM.replace(b"ABT 1901", b"ABT 1902"))
    changed = next(
        record
        for record in genealogy.search(workspace, "collection-a", new["digest"], "Alex")[0]
        if record["xref"] == "@I1@"
    )
    assert changed["id"] != dated["id"] and changed["birth"] == "ABT 1902"
    assert genealogy.lookup_person(workspace, "collection-a", dated["id"])["birth"] == "ABT 1901"
    assert original.read_bytes() == GEDCOM
    assert not list(workspace.glob(".genealogy-*"))
    assert (workspace / "curator-genealogy.sqlite3").stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (GEDCOM.replace(b"1 CHAR UTF-8", b"1 CHAR ANSEL"), "UTF-8"),
        (GEDCOM.replace(b"0 TRLR", b""), "trailer"),
        (GEDCOM.replace(b"0 @I2@ INDI", b"0 @I1@ INDI"), "same record pointer"),
    ],
)
def test_ambiguous_or_unsupported_exports_are_never_partially_imported(tmp_path, payload, message):
    with pytest.raises(ValueError, match=message):
        genealogy.import_reference(tmp_path, "private-collection", "reference.ged", payload)
    assert genealogy.list_sources(tmp_path, "private-collection") == []


def test_lookup_and_confirmation_have_same_collection_and_require_evidence(tmp_path):
    app = create_app(tmp_path / "private-desk", port=8765, access_key="fixture")
    operator = _test_client(app)
    guest = _test_client(app)
    assert operator.post("/unlock", data={"key": "fixture"}, headers=_HEADERS).status_code == 303
    for collection, data in (
        ("First family", [("photo-front.png", "navy"), ("photo-back.png", "ivory")]),
        ("Second family", [("other.png", "olive")]),
    ):
        result = operator.post(
            "/import",
            headers=_HEADERS,
            data={
                "csrf": app.state.csrf,
                "collection": collection,
                "review_approved_by": "Reviewer",
                "source": "Synthetic envelope",
                "custodian": "Fixture provider",
                "rights": "Private review only",
                "pair_sides": "yes",
            },
            files=[("scans", (name, _png(color), "image/png")) for name, color in data],
        )
        assert result.status_code == 303
    desk = app.state.desk
    items = {row.title: row for row in desk.items()}
    first, back, second = (items[key] for key in ("photo-front.png", "photo-back.png", "other.png"))
    first_scan = {
        "b": first.batch_id,
        "p": first.photo_id,
        "collection": first.collection_ref,
        "side": back.primary["asset_ref"],
    }
    second_scan = {"b": second.batch_id, "p": second.photo_id, "collection": second.collection_ref}
    return_to = f"/?{urlencode(first_scan)}#review"
    fields = {
        "b": first.batch_id,
        "p": first.photo_id,
        "region": "photo",
        "return_to": return_to,
        "csrf": app.state.csrf,
    }
    imported = operator.post(
        "/curator-genealogy/load",
        data=fields,
        headers=_HEADERS,
        files={"gedcom": ("reference.ged", GEDCOM, "application/octet-stream")},
    )
    assert imported.status_code == 303
    path = imported.headers["location"]
    assert guest.get(path).status_code == 401
    page = operator.get(path + "&name=Alex+Vale")
    assert page.status_code == 200 and "2 matches" in page.text
    assert "ABT 1901" in page.text and "1927" in page.text
    assert "Rowan Vale" in page.text and "Casey Field" in page.text
    assert "reference.ged" in page.text and "3 MAY 2020" in page.text
    assert (
        operator.get(f"/curator-genealogy?{urlencode({**second_scan, 'region': 'photo', 'name': 'Alex'})}").text.count(
            "Valé"
        )
        == 0
    )
    source = genealogy.list_sources(desk.workspace, first.collection_ref)[0]
    foreign_version = operator.get(
        f"/curator-genealogy?{urlencode({**second_scan, 'region': 'photo', 'source': source['digest']})}"
    )
    assert foreign_version.status_code == 400 and "reference.ged" not in foreign_version.text
    chosen = genealogy.search(desk.workspace, first.collection_ref, source["digest"], "Alexis")[0][0]
    selection = {"person_choice": chosen["id"], "person_region": "photo"}
    own = operator.get(f"/?{urlencode(first_scan | selection)}")
    assert "Selected Alex Valé" in own.text and 'alt="Back scan of photo-back.png"' in own.text
    assert re.search(r'name="person_ref" value="gedcom:', own.text)
    other = operator.get(f"/?{urlencode(second_scan | selection)}")
    assert "Alex Valé" not in other.text and 'name="person_ref" value=""' in other.text
    assert desk.find(first.batch_id, first.photo_id).head("photo") is None

    review = {
        "csrf": app.state.csrf,
        "region": "photo",
        "action": "human_confirmed",
        "reviewer": "Curator",
        "person_ref": chosen["id"],
        "revision": "",
    }
    assert operator.post("/review", data={**review, **first_scan, "evidence": ""}, headers=_HEADERS).status_code == 400
    assert (
        operator.post("/review", data={**review, **second_scan, "evidence": "A note"}, headers=_HEADERS).status_code
        == 400
    )
    saved = operator.post(
        "/review", data={**review, **first_scan, "evidence": "Titled album page, line 3"}, headers=_HEADERS
    )
    assert saved.status_code == 303 and back.primary["asset_ref"] in saved.headers["location"]
    assert desk.find(first.batch_id, first.photo_id).head("photo")["vault_person_ref"] == chosen["id"]
    manual = operator.post(
        "/review",
        data={**review, **second_scan, "person_ref": "vault:fixture-7", "evidence": "Named annotation"},
        headers=_HEADERS,
    )
    assert manual.status_code == 303
