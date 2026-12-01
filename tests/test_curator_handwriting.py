"""Source, orientation, and review boundaries of the offline handwriting pane."""

from hashlib import sha256
from io import BytesIO
from urllib.parse import parse_qsl, urlsplit

from bs4 import BeautifulSoup
from PIL import Image

from scripts.curator_evidence import decide, list_proposals, propose
from scripts.curator_reading import HANDWRITING_METHOD
from tests.test_private_curator import HEADERS, import_scans, scan, session  # noqa: F401


def _rotated_tiff():
    output = BytesIO()
    with Image.new("RGB", (100, 70), (239, 236, 224)) as image:
        image.paste((57, 29, 19), (15, 12, 32, 19))
        exif = image.getexif()
        exif[274] = 6
        image.save(output, "TIFF", exif=exif)
    return output.getvalue()


def test_handwriting_uses_pinned_verso_and_preserves_literal_text(session, monkeypatch):
    client, desk, _ = session
    monkeypatch.setattr("scripts.curator_reading.has_ocr", lambda: False)
    monkeypatch.setattr("scripts.curator_reading.has_model", lambda: False)
    verso = _rotated_tiff()
    result = import_scans(session, [("note-front.png", scan("green")), ("note-back.tiff", verso),
                                    ("other.png", scan("purple"))])
    assert result.status_code == 303
    by_name = {item.title: item for item in desk.items()}
    item, source = by_name["note-front.png"], by_name["note-back.tiff"]
    back = f"/?b={item.batch_id}&p={item.photo_id}&side={source.primary['asset_ref']}"
    review = BeautifulSoup(client.get(back).text, "html.parser")
    manual = next(link["href"] for link in review.select("#context a") if link.text == "Transcribe handwriting")
    form = BeautifulSoup(client.get(manual).text, "html.parser")
    fields = {field["name"]: field["value"] for field in form.select('input[type="hidden"]')}
    assert (fields["width"], fields["height"]) == ("70", "100")
    assert fields["source_ref"] == source.primary["asset_ref"]
    assert fields["digest"] == sha256(verso).hexdigest()
    preview_url = form.select_one(".region-scan")["src"]
    result = client.get(preview_url)
    assert result.headers["cache-control"] == "no-store, private"
    assert Image.open(BytesIO(result.content)).size == (70, 100)
    path, query = urlsplit(preview_url).path, dict(parse_qsl(urlsplit(preview_url).query))
    box = {"x1": "10", "y1": "12", "x2": "53", "y2": "42"}
    preview_pixels = client.get(path, params={**query, **box}).content
    assert Image.open(BytesIO(preview_pixels)).size == (43, 30)
    assert client.get(path, params={**query, **box, "digest": "0" * 64}).status_code == 404
    assert client.get(path, params={**query, **box, "x2": "71"}).status_code == 404
    unrelated = by_name["other.png"].primary
    assert client.get(path, params={**query, "source_ref": unrelated["asset_ref"], "digest": unrelated["sha256"]}).status_code == 404

    literal = "First [a?] line\nSecond [illegible] line"
    data = {**fields, **box, "locator": "Back, first two lines", "verbatim": literal,
            "interpretation": "May refer to a house", "author": "Fixture reader"}
    action = "/curator-reading/handwriting"
    assert client.post(action, data={**data, "csrf": "wrong"}, headers=HEADERS).status_code == 403
    invalid = client.post(action, data={**data, "x2": "999"}, headers=HEADERS)
    assert invalid.status_code == 400
    assert BeautifulSoup(invalid.text, "html.parser").select_one('textarea[name="verbatim"]').text == literal
    assert not list_proposals(item.bundle, item.photo_id)
    for _ in range(2):
        assert client.post(action, data=data, headers=HEADERS, follow_redirects=False).status_code == 303
    proposal, = list_proposals(item.bundle, item.photo_id)
    assert (proposal["state"], proposal["kind"], proposal["provenance"]) == ("pending", "verso", "human")
    assert proposal["source_photo_id"] == source.photo_id
    assert proposal["source_sha256"] == sha256(verso).hexdigest()
    assert proposal["locator"] == "Back, first two lines · Displayed pixel area 10,12–53,42 of 70×100"
    assert proposal["verbatim"] == literal and proposal["interpretation"] == data["interpretation"]
    for method, location in (("Old typed note", proposal["locator"]), (HANDWRITING_METHOD, "Malformed bounds 30,20–1,2")):
        propose(item.bundle, item.photo_id, source_photo_id=source.photo_id, source_asset_ref=source.primary["asset_ref"],
                kind="verso", method=method, locator=location, provenance="human", verbatim="Old line",
                interpretation="", author="Fixture reader")
    review = BeautifulSoup(client.get(back).text, "html.parser")
    crop_link, = [link["href"] for link in review.select("#context article a") if link.text == "Open saved crop (new tab)"]
    assert client.get(crop_link).content == preview_pixels
    failed_lookup = crop_link.replace(f"p={item.photo_id}", f"p={by_name['other.png'].photo_id}")
    assert client.get(failed_lookup).status_code == 404
    decide(item.bundle, proposal["id"], outcome="accepted", reviewer="Second reader", reviewed_text=literal)
    assert crop_link in [link["href"] for link in BeautifulSoup(client.get(back).text, "html.parser").select("#context article a")]
    assert client.get(crop_link).content == preview_pixels
    original = desk.original(source, source.primary["asset_ref"])
    assert original.read_bytes() == verso
    original.write_bytes(scan("red"))
    try:
        assert client.get(crop_link).status_code == 404
        assert client.get(preview_url).status_code == 404
    finally:
        original.write_bytes(verso)
    client.cookies.clear()
    assert client.get(preview_url).status_code == 401
    assert client.get(crop_link).status_code == 401
