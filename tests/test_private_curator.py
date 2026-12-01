"""Synthetic custody, permissions and review regressions for the local desk."""

import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from starlette.testclient import TestClient

from scripts.curator_workspace import CuratorWorkspace
from scripts.private_curator import create_app

ORIGIN = "http://127.0.0.1:8765"
HEADERS = {"Origin": ORIGIN}


def scan(color, image_format="PNG"):
    output = BytesIO()
    Image.new("RGB", (32, 24), color).save(output, image_format)
    return output.getvalue()


@pytest.fixture
def session(tmp_path):
    app = create_app(tmp_path / "workspace", port=8765, access_key="test-key")
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 32100)) as client:
        response = client.post("/unlock", data={"key": "test-key"}, headers=HEADERS)
        assert response.status_code == 200
        yield client, app.state.desk, app.state.csrf


def import_scans(session, images, **details):
    client, _, csrf = session
    fields = {
        "csrf": csrf, "collection": "Synthetic scans", "source": "Box A", "custodian": "Test curator",
        "rights": "Private review only", "date": "circa 1930", "album": "Summer album",
        "branch": "North", "review_approved_by": "Archive volunteer", "pair_sides": "yes",
        **details,
    }
    selections = [("scans", (name, content, "application/octet-stream")) for name, content in images]
    return client.post("/import", files=selections, data=fields, headers=HEADERS, follow_redirects=False)


def test_onboarding_and_boundary(tmp_path):
    app = create_app(tmp_path / "workspace", port=8765, access_key="test-key")
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 32100)) as client:
        assert client.get("/", follow_redirects=False).headers["location"] == "/unlock"
        assert client.get("/import").status_code == 401
        assert client.post("/unlock", data={"key": "test-key"}).status_code == 403
        assert client.get("/unlock", headers={"host": "unexpected.example:8765"}).status_code == 403
        assert client.get("/unlock", headers={"sec-fetch-site": "same-site"}).status_code == 403
        assert client.post("/unlock", data={"key": "wrong-key"}, headers=HEADERS).status_code == 403
        assert client.get("/recipient").status_code == 200
        unlock = client.post("/unlock", data={"key": "test-key"}, headers=HEADERS, follow_redirects=False)
        assert all(setting in unlock.headers["set-cookie"] for setting in ("HttpOnly", "SameSite=strict"))
        assert "Bring in your first scans" in client.get("/").text
        denied = client.post("/import", data={"csrf": "bad"}, headers=HEADERS)
        assert denied.status_code == 403
        assert client.post("/review", data={"csrf": app.state.csrf}, headers={"Origin": "http://127.0.0.1:8766"}).status_code == 403
        assert set(path.name for path in app.state.desk.workspace.iterdir()) == {"batches"}
    with TestClient(app, base_url=ORIGIN, client=("192.0.2.5", 32100)) as external:
        assert external.get("/unlock").status_code == 403


def test_import_front_back_dedup_provenance_and_download(session):
    client, desk, _ = session
    originals = [
        ("shore-front.png", scan("navy")),
        ("shore-back.tiff", scan("ivory", "TIFF")),
        ("extra.png", scan("navy")),
    ]
    result = import_scans(session, originals)
    assert result.status_code == 303
    assert "Batch imported" in client.get(result.headers["location"]).text
    items = desk.items()
    assert len(items) == 2
    front = next(item for item in items if not item.is_companion)
    back = next(item for item in items if item.is_companion)
    assert front.title == "shore-front.png"
    assert {asset["path"] for asset in front.assets} == {"shore-front.png", "extra.png"}
    assert {asset["outcome"] for asset in front.assets} == {"prepared", "exact_duplicate"}
    url = f"/?b={front.batch_id}&p={front.photo_id}&side={back.primary['asset_ref']}"
    shown = client.get(url)
    assert f'alt="Back scan of {back.title}"' in shown.text
    assert f'<h2 id="scan-title">{back.title}</h2>' in shown.text
    assert "Box A" in shown.text
    assert "Summer album" in shown.text
    assert "1 of 1" in shown.text
    image = client.get(f"/image/{back.batch_id}/{back.photo_id}")
    assert image.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(image.content)).size == (32, 24)
    assert image.headers["Cache-Control"] == "no-store, private"
    assert client.get(f"/image/{back.batch_id}/missing").status_code == 404
    manifest = client.get(f"/manifest/{front.batch_id}").json()
    assert manifest["schema"] == "private-photo-intake/1"
    assert manifest["collection"] == "Synthetic scans"
    fetched = {}
    for item in items:
        for asset in item.assets:
            response = client.get(f"/original/{item.batch_id}/{item.photo_id}/{asset['asset_ref']}")
            assert response.headers["content-disposition"].startswith("attachment")
            fetched[asset["path"]] = response.content
    assert fetched == dict(originals)
    assert client.get(f"/original/{front.batch_id}/{front.photo_id}/{back.primary['asset_ref']}").status_code == 404
    assert client.get("/?album=Summer+album&branch=North&q=custodian").status_code == 200
    assert "No scans match" in client.get("/?album=Missing").text


def test_approved_attachment_replay_and_tamper(session):
    client, desk, csrf = session
    front = scan("orange")
    note = scan("white")
    manifest = {
        "schema": "private-photo-intake/1", "collection_ref": "synthetic-collection", "batch_ref": "synthetic-batch",
        "collection": "Fixture album", "review_approved_by": "Fixture", "approved_at": "2026-12-01T12:00:00+00:00",
        "source": "Box 1", "rights": "Private review only", "custodian": "Fixture",
        "assets": [
            {"asset_ref": "photo", "path": "photo.png", "sha256": sha256(front).hexdigest(), "side": "front",
             "pair_ref": "album-page"},
            {"asset_ref": "note", "path": "note.png", "sha256": sha256(note).hexdigest(), "side": "attachment",
             "pair_ref": "album-page"},
        ],
    }
    files = [
        ("manifest", ("fixture.json", json.dumps(manifest).encode(), "application/json")),
        ("scans", ("photo.png", front, "image/png")),
        ("scans", ("note.png", note, "image/png")),
    ]
    tampered = [*files[:2], ("scans", ("note.png", front, "image/png"))]
    assert client.post("/import", files=tampered, data={"csrf": csrf}, headers=HEADERS).status_code == 400
    assert not tuple(desk.batches.iterdir())
    success = client.post("/import", files=files, data={"csrf": csrf}, headers=HEADERS)
    assert success.status_code == 200
    assert "Attachment · note.png" in success.text
    replay = client.post("/import", files=files, data={"csrf": csrf}, headers=HEADERS)
    assert "already in this workspace" in replay.text
    assert len(tuple(desk.batches.iterdir())) == 1


def test_paths_do_not_escape_workspace(session, tmp_path):
    client, desk, _ = session
    assert import_scans(session, [("../escape.png", scan("navy"))]).status_code == 400
    assert import_scans(session, [("pair-front.png", scan("navy"))]).status_code == 400
    assert import_scans(session, [("bad.png", b"invalid")]).status_code == 400
    assert not tuple(desk.batches.iterdir())
    assert not (tmp_path / "escape.png").exists()
    assert not tuple(desk.workspace.glob(".import-*"))
    result = import_scans(session, [("good.png", scan("navy"))])
    assert result.status_code == 303
    item = desk.items()[0]
    original = item.bundle.parent / "originals" / "good.png"
    outside = tmp_path / "outside.png"
    outside.write_bytes(original.read_bytes())
    original.unlink()
    original.symlink_to(outside)
    assert client.get(f"/original/{item.batch_id}/{item.photo_id}/{item.primary['asset_ref']}").status_code == 404
    with pytest.raises(ValueError, match="outside every Git checkout"):
        CuratorWorkspace(Path(__file__).parents[1] / ".desk-test-disallowed")


def test_original_file_intake_retries_keep_the_same_asset_reference(session):
    client, desk, _ = session
    files = [("one.png", scan("purple"))]
    form = {"draft": "fixed-synthetic-draft"}
    first = import_scans(session, files, **form)
    stable_ref = desk.items()[0].primary["asset_ref"]
    replay = import_scans(session, files, **form)
    assert first.status_code == replay.status_code == 303
    assert "already in this workspace" in client.get(replay.headers["location"]).text
    assert len(tuple(desk.batches.iterdir())) == 1
    assert desk.items()[0].primary["asset_ref"] == stable_ref
    assert import_scans(session, files, **form, custodian="Changed").status_code == 400


def test_search_uses_reviewed_context_and_scopes_exact_copies(session):
    from scripts.curator_evidence import decide, propose

    client, desk, _ = session
    source = [("one.png", scan("teal"))]
    assert import_scans(session, source).status_code == 303
    first = desk.items()[0]
    proposal = propose(first.bundle, first.photo_id, source_photo_id=first.photo_id, locator="Back label",
                       kind="caption", verbatim="", interpretation="Unconfirmed landmark", provenance="human",
                       author="Fixture author")
    assert "No scans match" in client.get("/?q=Unconfirmed+landmark").text
    decide(first.bundle, proposal["id"], outcome="accepted", reviewer="Curator", reviewed_text="Reviewed waterfront")
    assert "No scans match" in client.get("/?q=Unconfirmed+landmark").text
    assert "one.png" in client.get("/?q=Reviewed+waterfront").text
    assert import_scans(session, source, collection="A different collection").status_code == 303
    same = client.get(f"/?collection={first.collection_ref}")
    assert "exact copy" not in same.text
    assert import_scans(session, source, collection_ref=first.collection_ref, source="Envelope B").status_code == 303
    same = client.get(f"/?collection={first.collection_ref}")
    assert "exact copy" in same.text and "2 items in this view" in same.text


def test_human_review_staleness_undo_and_batch(session, monkeypatch):
    client, desk, csrf = session
    result = import_scans(session, [("one.png", scan("brown")), ("two.png", scan("blue"))])
    assert result.status_code == 303
    first, second = desk.items()
    fields = {
        "b": first.batch_id, "p": first.photo_id, "csrf": csrf, "region": "photo", "revision": "",
        "reviewer": "Curator", "evidence": "Caption\nAlbum page 4", "person_ref": "fixture:person",
        "action": "human_confirmed",
    }
    response = client.post("/review", data=fields, headers=HEADERS)
    assert "1 of 2 reviewed" in response.text
    assert "fixture:person" in response.text
    assert client.post("/review", data=fields, headers=HEADERS).status_code == 400
    head = desk.find(first.batch_id, first.photo_id).head("photo")
    assert head["state"] == "human_confirmed"
    revision = head["revision"]
    change = client.post("/review", data={**fields, "action": "unresolved", "revision": revision,
                                         "reviewer": "Second reader", "evidence": "Need more context"}, headers=HEADERS)
    assert change.status_code == 200
    amended = desk.find(first.batch_id, first.photo_id).head("photo")
    undo_fields = {**fields, "action": "undo", "revision": amended["revision"], "reviewer": "Undo operator",
                   "person_ref": "fixture:forged", "evidence": "This input has no authority in an undo"}

    def unavailable(workspace, collection, person_ref):
        assert (workspace, collection, person_ref) == (desk.workspace, first.collection_ref, "fixture:person")
        raise ValueError("The previous person reference is unavailable.")

    with monkeypatch.context() as missing_record:
        missing_record.setattr("scripts.curator_genealogy.verify_review_reference", unavailable)
        assert client.post("/review", data=undo_fields, headers=HEADERS).status_code == 400
    assert desk.find(first.batch_id, first.photo_id).head("photo") == amended

    undo = client.post("/review", data=undo_fields, headers=HEADERS)
    assert "1 of 2 reviewed" in undo.text and "fixture:person" in undo.text
    restored = desk.find(first.batch_id, first.photo_id).head("photo")
    assert restored["state"] == "human_confirmed"
    assert restored["evidence"] == head["evidence"] and restored["vault_person_ref"] == head["vault_person_ref"]
    assert restored["reviewer"] == head["reviewer"] and restored["undo_by"] == "Undo operator"
    assert (restored["supersedes"], restored["undo_of"], restored["restores"]) == (
        amended["revision"], amended["revision"], revision,
    )
    assert restored["revision"] not in {revision, amended["revision"]}
    undo = client.post("/review", data={**undo_fields, "revision": restored["revision"]}, headers=HEADERS)
    assert "0 of 2 reviewed" in undo.text and "Undo latest decision" not in undo.text
    revised = desk.find(first.batch_id, first.photo_id)
    assert len(revised.history["photo"]) == 4
    empty = revised.head("photo")
    assert (empty["supersedes"], empty["undo_of"], empty["restores"]) == (restored["revision"], revision, None)
    assert empty["state"] == "retracted" and empty["vault_person_ref"] is None
    assert client.post("/review", data={**undo_fields, "revision": empty["revision"]}, headers=HEADERS).status_code == 400
    bulk = client.post("/bulk", data={**fields, "items": [first.key, second.key]}, headers=HEADERS)
    assert "2 of 2 reviewed" in bulk.text
    assert {item.state for item in desk.items()} == {"unresolved"}
    assert client.post("/bulk", data={**fields, "items": [first.key, second.key]}, headers=HEADERS).status_code == 400
    new_head = desk.find(first.batch_id, first.photo_id).head("photo")
    assert client.post("/review", data={**undo_fields, "revision": new_head["revision"]}, headers=HEADERS).status_code == 200
    assert desk.find(first.batch_id, first.photo_id).head("photo")["state"] == "retracted"


def test_partial_region_review_remains_in_queue_until_complete(session, tmp_path):
    import numpy as np

    client, desk, csrf = session
    content = scan("blue")
    (tmp_path / "pair.png").write_bytes(content)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "schema": "private-photo-intake/1", "collection_ref": "fixture", "batch_ref": "regions",
        "collection": "Synthetic collection", "review_approved_by": "Fixture", "approved_at": "2026-12-01T12:00:00+00:00",
        "source": "Fixture envelope", "custodian": "Fixture", "rights": "Private review only",
        "assets": [{"asset_ref": "synthetic", "path": "pair.png", "sha256": sha256(content).hexdigest()}],
    }))

    def synthetic_regions(path, **_options):
        return [
            {"filepath": str(path), "bbox": [2, 2, 11, 12], "mu": np.eye(2, 512)[0]},
            {"filepath": str(path), "bbox": [15, 2, 24, 12], "mu": np.eye(2, 512)[1]},
        ], 32, 24

    desk.import_manifest(manifest, detector=synthetic_regions)
    item = desk.items()[0]
    assert item.state == "proposed" and not item.is_reviewed
    assert client.get(f"/crop/{item.batch_id}/{item.photo_id}/{item.regions[1]}").status_code == 200
    fields = {"b": item.batch_id, "p": item.photo_id, "csrf": csrf, "revision": "", "reviewer": "Curator",
              "evidence": "Fixture inscription", "person_ref": "fixture:person", "action": "human_confirmed"}
    first = client.post("/review", data={**fields, "region": item.regions[1]}, headers=HEADERS)
    assert "0 of 1 reviewed" in first.text and "1 of 2 regions reviewed" in first.text
    assert "Review in progress" in client.get("/?state=partial").text
    assert "No scans match" in client.get("/?state=confirmed").text
    whole = client.post("/review", data={**fields, "region": "photo", "action": "unresolved"}, headers=HEADERS)
    assert "1 of 1 reviewed" in whole.text
    updated = desk.find(item.batch_id, item.photo_id)
    revert = client.post("/review", data={**fields, "region": "photo", "action": "undo",
                                         "revision": updated.head("photo")["revision"]}, headers=HEADERS)
    assert "0 of 1 reviewed" in revert.text
    second = client.post("/review", data={**fields, "region": item.regions[2], "action": "unresolved"}, headers=HEADERS)
    assert "1 of 1 reviewed" in second.text and "2 of 2 regions reviewed" in second.text


def test_search_combines_reviewed_words_only_within_one_scoped_photo(session):
    from bs4 import BeautifulSoup
    from scripts import curator_evidence as evidence

    client, desk, _ = session
    import_scans(session, [("Lorraine-front.png", scan("navy")), ("Lorraine-back.png", scan("white")),
                            ("station.png", scan("red"))])
    front = next(i for i in desk.items() if i.title == "Lorraine-front.png")
    back = next(i for i in desk.items() if i.is_companion)
    row = evidence.propose(front.bundle, back.photo_id, source_photo_id=back.photo_id,
                           locator="Back, line two", kind="verso", verbatim="Céramic plates",
                           interpretation="", provenance="human", author="Fixture reader")

    def results(query, **scope):
        html = client.get("/", params={"q": query, **scope}).text
        return [li.get_text(" ", strip=True) for li in BeautifulSoup(html, "html.parser").select(".queue-list li")]

    assert results("Lorraine ceramic") == []
    saved = evidence.decide(front.bundle, row["id"], outcome="accepted", reviewer="Fixture reader",
                            reviewed_text="Céramic plates on the table")
    hit, = results('Lorraine "ceramic plates"')
    assert "Lorraine-front.png" in hit and "Reviewed verso" in hit
    assert results("station plates") == []
    assert results('"Lorraine ceramic"') == []
    assert results("plates", collection="other-collection") == []
    evidence.decide(front.bundle, row["id"], outcome="undo", reviewer="Fixture reader",
                    prior_revision=saved["decision"]["revision"])
    assert results("Lorraine plates") == []
