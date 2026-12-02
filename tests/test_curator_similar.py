"""Whole-scan comparisons with synthetic photographs and local custody."""

import hashlib
import json
import sqlite3
from io import BytesIO
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageEnhance
from starlette.testclient import TestClient

from scripts import curator_similar
from scripts.private_curator import create_app

ORIGIN = "http://127.0.0.1:8765"


def picture(kind):
    image = Image.new("RGB", (480, 320), "#b2aca0")
    if kind == "blank":
        return image
    pen = ImageDraw.Draw(image)
    if kind == "harbor":
        pen.rectangle((0, 186, 479, 319), fill="#5b837c")
        pen.polygon([(10, 194), (92, 70), (224, 205)], fill="#494046")
        pen.polygon([(122, 194), (262, 104), (315, 202)], fill="#635e54")
        pen.ellipse((320, 20, 407, 106), fill="#ded388")
        pen.polygon([(288, 252), (347, 302), (430, 251)], fill="#302726")
        pen.line((352, 131, 351, 251), fill="#271d29", width=6)
        pen.polygon([(355, 135), (422, 231), (355, 231)], fill="#f3dfba")
        for index in range(7):
            pen.line((7 + index * 23, 303 - index * 8, 182 + index * 16, 303 - index * 8), fill="#a0bca1", width=4)
    else:
        for x in range(0, 480, 40):
            for y in range(0, 320, 40):
                pen.rectangle((x, y, x + 39, y + 39), fill="#ede8e0" if (x + y) % 80 else "#261253")
    return image


def encoded(image, name, *, quality=92):
    with BytesIO() as output:
        image.save(output, "JPEG" if name.endswith(".jpg") else "PNG", quality=quality)
        return output.getvalue()


def rescan(image):
    # A second acquisition with changed resolution, framing, tones and JPEG encoding.
    reduced = image.crop((3, 2, 477, 319)).resize((260, 174), Image.Resampling.LANCZOS)
    return ImageEnhance.Contrast(ImageEnhance.Brightness(reduced).enhance(.86)).enhance(1.11)


def import_images(client, app, images, **extra):
    return client.post("/import", headers={"Origin": ORIGIN}, follow_redirects=False, data={
        "csrf": app.state.csrf, "collection": "Harbor family album", "source": "Fixture envelope",
        "custodian": "Fixture keeper", "rights": "For private review", "review_approved_by": "Fixture curator",
        **extra,
    }, files=[("scans", (name, payload, "application/octet-stream")) for name, payload in images])


def test_private_comparison_flow_keeps_originals_reviews_and_scope(tmp_path):
    app = create_app(tmp_path / "desk", port=8765, access_key="fixture")
    desk = app.state.desk
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 30000)) as client:
        origin = {"Origin": ORIGIN}
        assert client.get("/scan-comparisons").status_code == 401
        client.post("/unlock", headers=origin, data={"key": "fixture"})
        harbor = picture("harbor")
        scans = [
            ("original.png", encoded(harbor, "original.png")),
            ("rescan.jpg", encoded(rescan(harbor), "rescan.jpg", quality=60)),
            ("distinct.png", encoded(picture("distinct"), "distinct.png")),
            ("blank.png", encoded(picture("blank"), "blank.png")),
        ]
        assert import_images(client, app, scans).status_code == 303
        first = next(item for item in desk.items() if item.title == "original.png")
        copy = next(item for item in desk.items() if item.title == "rescan.jpg")
        assert import_images(client, app, [("exact-copy.png", scans[0][1])], collection_ref=first.collection_ref).status_code == 303
        assert import_images(client, app, [("foreign-copy.jpg", scans[1][1])], collection="Other album").status_code == 303
        foreign = next(item for item in desk.items() if item.title == "foreign-copy.jpg")
        desk.review(first, "photo", "", "unresolved", "Fixture curator", "Keep the ordinary review.")
        originals = {
            item.key: desk.original(item, item.primary["asset_ref"]).read_bytes() for item in desk.items()
        }
        where = f"b={first.batch_id}&p={first.photo_id}"

        page = client.get(f"/?{where}")
        assert '<details class="provenance">' in page.text and "Find possible copies" in page.text
        assert not (desk.workspace / "curator-similar.sqlite3").exists()
        page = client.get(f"/scan-comparisons?{where}")
        assert page.status_code == 200 and "rescan.jpg" in page.text
        assert "Scans checked on this page: 3" in page.text
        assert not any(name in page.text for name in ("blank.png", "distinct.png", "exact-copy.png", "foreign-copy.jpg"))
        choices = client.get(f"/scan-comparisons?{where}&choose=1").text
        assert "distinct.png" in choices and "foreign-copy.jpg" not in choices and "exact-copy.png" not in choices
        assert client.get(f"/scan-comparisons?{where}&target_batch={foreign.batch_id}&target_photo={foreign.photo_id}").status_code == 404

        fields = {
            "b": first.batch_id, "p": first.photo_id, "target_batch": copy.batch_id, "target_photo": copy.photo_id,
            "csrf": app.state.csrf, "reviewer": "Fixture curator", "action": "same_scan", "revision": "",
            "note": "Same scene and markings.",
        }
        assert client.post("/scan-comparisons", headers=origin, data={**fields, "csrf": "invalid"}).status_code == 403
        assert client.post("/scan-comparisons", headers=origin, data={
            **fields, "target_batch": foreign.batch_id, "target_photo": foreign.photo_id,
        }).status_code == 404
        recorded = client.post("/scan-comparisons", headers=origin, data=fields)
        assert recorded.status_code == 200 and '<p class="status">Same scan</p>' in recorded.text
        assert client.post("/scan-comparisons", headers=origin, data=fields).status_code == 400
        revision = curator_similar.reviews(desk, first, [copy])[copy.key]["revision"]
        reverse_order = curator_similar.reviews(desk, copy, [first])[first.key]
        assert reverse_order["revision"] == revision
        changed = client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(revision), "action": "distinct",
        })
        assert '<p class="status">Distinct scans</p>' in changed.text
        revision_two = curator_similar.reviews(desk, first, [copy])[copy.key]["revision"]
        with sqlite3.connect(desk.workspace / "curator-similar.sqlite3") as db:
            assert db.execute("SELECT name FROM sqlite_master WHERE name = 'scan_review_undo'").fetchone() is None
        undone = client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(revision_two), "action": "undo", "reviewer": "Undo operator",
        })
        assert '<p class="status">Same scan</p>' in undone.text
        restored = curator_similar.reviews(desk, first, [copy])[copy.key]
        assert restored["reviewer"] == "Fixture curator"
        undone_again = client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(restored["revision"]), "action": "undo",
        })
        assert '<p class="status">Unreviewed</p>' in undone_again.text
        assert "Undo latest decision" not in undone_again.text
        empty = curator_similar.reviews(desk, first, [copy])[copy.key]["revision"]
        assert client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(empty), "action": "undo",
        }).status_code == 400
        assert client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(empty), "action": "distinct",
        }).status_code == 200
        new_branch = curator_similar.reviews(desk, first, [copy])[copy.key]["revision"]
        assert '<p class="status">Unreviewed</p>' in client.post("/scan-comparisons", headers=origin, data={
            **fields, "revision": str(new_branch), "action": "undo",
        }).text

    assert desk.find(first.batch_id, first.photo_id).head("photo")["evidence"] == "Keep the ordinary review."
    assert len(desk.items()) == 6
    for item in desk.items():
        assert desk.original(item, item.primary["asset_ref"]).read_bytes() == originals[item.key]
    with sqlite3.connect(desk.workspace / "curator-similar.sqlite3") as db:
        decisions = db.execute("SELECT decision, members, supersedes FROM scan_review ORDER BY revision").fetchall()
        undos = db.execute("SELECT undo_of, restores, undo_by FROM scan_review_undo ORDER BY revision").fetchall()
    assert [row[0] for row in decisions] == ["same_scan", "distinct", "same_scan", "pending", "distinct", "pending"]
    assert [row[2] for row in decisions] == [None, revision, revision_two, restored["revision"], empty, new_branch]
    assert undos == [(revision_two, revision, "Undo operator"), (revision, None, "Fixture curator"),
                     (new_branch, None, "Fixture curator")]
    assert {member["sha256"] for member in json.loads(decisions[0][1])} == {
        hashlib.sha256(scans[0][1]).hexdigest(), hashlib.sha256(scans[1][1]).hexdigest(),
    }


def test_bounded_search_continues_in_collection(monkeypatch):
    def row(key, group="album", companion=False):
        return SimpleNamespace(key=str(key), collection_ref=group, primary={"sha256": str(key)}, is_companion=companion)
    first = row(0)
    other_items = [row(i) for i in range(1, 1 + curator_similar.MAX_IMAGES * 2)]
    desk = SimpleNamespace(items=lambda: [first, row("other", group="separate"), row("back", companion=True), *other_items])
    signature = curator_similar.Signature(1.5, (1.0, 0.0), 0b110)
    monkeypatch.setattr(curator_similar, "signature", lambda _item: signature)
    monkeypatch.setattr(curator_similar, "time", SimpleNamespace(monotonic=lambda: 0))
    results, count, more, suitable = curator_similar.search(desk, first, 0)
    assert count == more == curator_similar.MAX_IMAGES and suitable
    assert {item.key for _, item in results} == {item.key for item in other_items[:count]}
    next_results, count, more, _ = curator_similar.search(desk, first, more)
    assert count == curator_similar.MAX_IMAGES and more is None
    assert {item.key for _, item in next_results} == {item.key for item in other_items[count:]}

    steps = iter([0, curator_similar.SCAN_SECONDS + 1])
    monkeypatch.setattr(curator_similar, "time", SimpleNamespace(monotonic=lambda: next(steps)))
    assert curator_similar.search(desk, first, 0)[1:3] == (1, 1)


def test_paged_copy_search_refuses_a_changed_collection(tmp_path, monkeypatch):
    from bs4 import BeautifulSoup
    from urllib.parse import urlencode

    app = create_app(tmp_path, port=8765, access_key="fixture")
    monkeypatch.setattr(curator_similar, "MAX_IMAGES", 1)
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 30001)) as client:
        client.post("/unlock", data={"key": "fixture"}, headers={"Origin": ORIGIN})
        rows = [(name, encoded(picture(kind), name)) for name, kind in
                (("first.png", "harbor"), ("second.jpg", "harbor"), ("third.jpg", "other"))]
        assert import_images(client, app, rows).status_code == 303
        first = next(i for i in app.state.desk.items() if i.title == "first.png")
        url = "/scan-comparisons?" + urlencode({"b": first.batch_id, "p": first.photo_id})
        response = client.get(url)
        assert "connect-src 'self'" in response.headers["Content-Security-Policy"]
        initial = BeautifulSoup(response.text, "html.parser")
        more = initial.select_one("[data-scan-next]")["href"]
        assert initial.select_one("[data-scan-progress]").get_text() == "Checked 1 of 2 scans in this collection."
        assert client.get(more).is_success
        added = [("fourth.png", encoded(picture("blank"), "fourth.png"))]
        assert import_images(client, app, added, collection_ref=first.collection_ref).status_code == 303
        changed = client.get(more)
        assert changed.status_code == 409 and "Restart the scan search" in changed.text
