"""Synthetic tests for manually marked geometry, history and release gates."""

from hashlib import sha256
from io import BytesIO
from urllib.parse import urlencode

import pytest
from PIL import Image, ImageDraw

from scripts import curator_exchange as exchange
from scripts.curator_regions import marked_regions
from tests.test_private_curator import HEADERS, import_scans, scan, session  # noqa: F401


def oriented_scan(image_format="JPEG"):
    with Image.new("RGB", (80, 50), "navy") as image, BytesIO() as output:
        ImageDraw.Draw(image).rectangle((4, 6, 13, 18), fill="red")
        exif = image.getexif()
        exif[274] = 6
        image.save(output, image_format, quality=100, subsampling=0, exif=exif)
        return output.getvalue()


def _form(item, csrf, **kwargs):
    return {"b": item.batch_id, "p": item.photo_id, "asset": item.primary["asset_ref"], "digest": item.primary["sha256"],
            "revision": "0", "width": "50", "height": "80", "csrf": csrf, "action": "propose", "operator": "Curator",
            "x1": "31", "y1": "4", "x2": "44", "y2": "14", **kwargs}


def _crop_url(item, region):
    return f"/crop/{item.batch_id}/{item.photo_id}/{region}"


def test_manual_region_lifecycle_and_existing_approval_snapshot(session):
    client, desk, csrf = session
    source = oriented_scan()
    assert import_scans(session, [("1-front.jpg", source), ("1-back.png", scan("ivory"))]).status_code == 303
    item = next(item for item in desk.items() if not item.is_companion)
    assert (item.photo["width"], item.photo["height"]) == (50, 80)
    prior_index = (item.bundle / "data/photo_index.json").read_bytes()
    assert item.regions == ["photo"]
    form = _form(item, csrf)
    routes = "/regions?" + urlencode({key: form[key] for key in ("b", "p", "asset")})
    assert client.get(routes).status_code == 200
    assert "Region bounds (50 × 80 pixels)" in client.get(routes).text
    proposal = client.post("/regions", data=form, headers=HEADERS, follow_redirects=False)
    assert proposal.status_code == 303
    item = desk.find(item.batch_id, item.photo_id)
    region_id, = item.manual_region_ids
    row = item.manual_regions[region_id]
    assert proposal.headers["location"].endswith("#review-" + region_id)
    assert row["source_sha256"] == sha256(source).hexdigest()
    assert row["action"] == "proposed" and item.head(region_id) is None and item.state == "proposed"
    result = client.get(_crop_url(item, region_id))
    assert result.status_code == 200 and result.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(result.content)) as crop:
        assert crop.size == (13, 10) and not crop.getexif()
        r, g, b = crop.getpixel((6, 5))
        assert r > 220 and g < 30 and b < 30
    assert client.post("/regions", data=form, headers=HEADERS).status_code == 400

    variant = "crop:" + region_id
    assert exchange.derivative(item, variant) == result.content
    with pytest.raises(ValueError, match="changed"):
        exchange.reviewed_derivative(item, variant, "0" * 64)
    approval = exchange.approve(desk.workspace, item, asset_ref=form["asset"], purpose="family_review",
                                credit="Example credit", consent="Fixture permission", approver="Curator",
                                variant=variant, expected_image_sha256=sha256(result.content).hexdigest())
    assert approval

    review_data = {"b": item.batch_id, "p": item.photo_id, "csrf": csrf, "region": region_id, "reviewer": "Curator",
                   "evidence": "Caption on reverse identifies the sitter.", "person_ref": "fixture:person", "revision": "",
                   "action": "human_confirmed"}
    saved = client.post("/review", data=review_data, headers=HEADERS)
    assert saved.status_code == 200 and "Human confirmed" in saved.text
    item = desk.find(item.batch_id, item.photo_id)
    reviewed = item.head(region_id)
    assert reviewed["vault_person_ref"] == "fixture:person"
    edited = _form(item, csrf, revision=str(row["revision"]), region=region_id, x2="45")
    for action in ("replace", "withdraw"):
        failed = client.post("/regions", data={**edited, "action": action}, headers=HEADERS)
        assert failed.status_code == 400 and "Undo the current human review" in failed.text
    assert client.post("/review", data={**review_data, "action": "undo", "revision": reviewed["revision"]}, headers=HEADERS).status_code == 200
    assert client.post("/regions", data={**edited, "action": "replace"}, headers=HEADERS).status_code == 200
    entry = desk.find(item.batch_id, item.photo_id)
    new_id, = entry.manual_region_ids
    assert new_id != region_id
    assert entry.manual_regions[region_id]["action"] == "withdrawn"
    assert entry.manual_regions[region_id]["related_region"] == new_id
    assert entry.manual_regions[new_id]["related_region"] == region_id
    assert entry.history[region_id][0]["revision"] == reviewed["revision"]
    assert entry.head(new_id) is None
    assert client.get(_crop_url(entry, region_id)).status_code == 404
    with exchange._db(desk.workspace) as db:
        assert db.execute("SELECT image FROM approval WHERE id=?", (approval,)).fetchone()["image"] == result.content

    latest = max(row["revision"] for row in entry.manual_regions.values())
    assert client.post("/regions", data=_form(entry, csrf, action="withdraw", revision=str(latest), region=new_id), headers=HEADERS).status_code == 200
    entry = desk.find(item.batch_id, item.photo_id)
    latest = max(row["revision"] for row in entry.manual_regions.values())
    assert client.post("/regions", data=_form(entry, csrf, action="restore", revision=str(latest), region=region_id), headers=HEADERS).status_code == 200
    entry = desk.find(item.batch_id, item.photo_id)
    assert entry.manual_region_ids == [region_id]
    assert client.get(_crop_url(entry, region_id)).content == result.content
    assert (entry.bundle / "data/photo_index.json").read_bytes() == prior_index
    assert desk.original(entry, entry.primary["asset_ref"]).read_bytes() == source


def test_manual_region_requires_authentic_geometry_and_front_scope(session):
    client, desk, csrf = session
    assert import_scans(session, [("2-front.jpg", oriented_scan()), ("2-back.png", scan("ivory"))]).status_code == 303
    front = next(item for item in desk.items() if not item.is_companion)
    back = next(item for item in desk.items() if item.is_companion)
    form = _form(front, csrf)
    assert client.post("/regions", data=form).status_code == 403
    assert client.post("/regions", data={**form, "csrf": "bad"}, headers=HEADERS).status_code == 403
    for invalid in ({"asset": back.primary["asset_ref"]}, {"digest": "0" * 64}, {"width": "80"},
                    {"x2": "51"}, {"x2": "31"}, {"x1": "nan"}, {"operator": " "},
                    {"p": back.photo_id, "asset": back.primary["asset_ref"], "digest": back.primary["sha256"]}):
        assert client.post("/regions", data={**form, **invalid}, headers=HEADERS).status_code == 400
    route = "/regions?" + urlencode({"b": front.batch_id, "p": front.photo_id, "asset": back.primary["asset_ref"]})
    assert client.get(route).status_code == 400
    assert not marked_regions(front.bundle, front.photo_id)
    staged = front.bundle / front.photo["path"]
    staged.write_bytes(scan("green"))
    failed = client.post("/regions", data=form, headers=HEADERS)
    assert failed.status_code == 400 and "intake checksum" in failed.text
    assert not marked_regions(front.bundle, front.photo_id)


def test_tiff_preview_and_manual_crop_use_the_same_oriented_coordinates(session):
    client, desk, csrf = session
    assert import_scans(session, [("oriented.tiff", oriented_scan("TIFF"))]).status_code == 303
    item, = desk.items()
    with Image.open(item.image()) as preview:
        assert preview.size == (50, 80)
    response = client.post("/regions", data=_form(item, csrf), headers=HEADERS)
    assert response.status_code == 200
    item = desk.find(item.batch_id, item.photo_id)
    region, = item.manual_region_ids
    with Image.open(BytesIO(client.get(_crop_url(item, region)).content)) as crop:
        assert crop.size == (13, 10)
        r, g, b = crop.getpixel((6, 5))
        assert r > 220 and g < 30 and b < 30
