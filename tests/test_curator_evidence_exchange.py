"""Synthetic evidence and least-privilege exchange through the private desk."""

import hashlib
import io
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from urllib.parse import urlencode
from zipfile import ZipFile

import pytest
from PIL import Image
from starlette.testclient import TestClient

from scripts import curator_evidence as evidence
from scripts import curator_exchange as exchange
from scripts import curator_portable as portable
from scripts.private_curator import create_app


_ORIGIN = "http://127.0.0.1:8765"
_HEADERS = {"Origin": _ORIGIN}


def _client(app):
    return TestClient(app, base_url=_ORIGIN, client=("127.0.0.1", 50000), follow_redirects=False)


def _jpeg(color):
    output = io.BytesIO()
    image = Image.new("RGB", (1700, 900), color)
    exif = Image.Exif()
    exif[270] = "Private embedded source metadata"
    image.save(output, format="JPEG", exif=exif)
    return output.getvalue()


@pytest.fixture
def archive(tmp_path):
    app = create_app(tmp_path / "desk", port=8765, access_key="fixture-key")
    operator = _client(app)
    assert operator.post("/unlock", data={"key": "fixture-key"}, headers=_HEADERS).status_code == 303
    for label, pictures in (
        (
            "First collection",
            [("postcard-front.jpg", "darkred"), ("postcard-back.jpg", "bisque"), ("station.jpg", "steelblue")],
        ),
        ("Second collection", [("private-street.jpg", "green")]),
    ):
        response = operator.post(
            "/import",
            headers=_HEADERS,
            files=[("scans", (name, _jpeg(color), "image/jpeg")) for name, color in pictures],
            data={
                "csrf": app.state.csrf,
                "collection": label,
                "collection_ref": "",
                "review_approved_by": "Sample Curator",
                "source": "Private intake source",
                "custodian": "Private intake custodian",
                "rights": "Private review only",
                "pair_sides": "yes",
            },
        )
        assert response.status_code == 303, response.text
    return app, operator, {row.title: row for row in app.state.desk.items()}


def _values(app, item, **values):
    return {"csrf": app.state.csrf, "b": item.batch_id, "p": item.photo_id, **values}


def _media_query(item, **values):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **values})


def _choice(operator, item, variant="photo"):
    page = operator.get(f"/curator-evidence/exchange?{_media_query(item)}")
    assert page.status_code == 200
    return re.search(r'value="(' + re.escape(variant) + r'\|[a-f0-9]{64}\|[a-f0-9]{64})"', page.text).group(1)


def _csrf(page):
    return re.search(r'name="csrf" value="([^\"]+)"', page.text).group(1)


def _caption(item, source, *, accepted=True):
    row = evidence.propose(
        item.bundle,
        item.photo_id,
        source_photo_id=source.photo_id,
        kind="caption",
        locator="Private lower left, line 2",
        verbatim="Private literal wording",
        interpretation="Unreviewed caption",
        provenance="local_tool",
        author="Fixture helper",
        method="Local draft 1.0",
        confidence="uncertain",
    )
    if accepted:
        return evidence.decide(
            item.bundle, row["id"], outcome="accepted", reviewer="Curator", reviewed_text="Approved caption <letter>"
        )
    return row


def _approval(app, item, *, purpose="family_review", caption_id="", variant="photo", recipient="Fixture relative"):
    caption_revision = next(
        (
            row["decision"]["revision"]
            for row in evidence.list_proposals(item.bundle, item.photo_id)
            if row["id"] == caption_id
        ),
        None,
    )
    return exchange.approve(
        app.state.desk.workspace,
        item,
        asset_ref=item.primary["asset_ref"],
        purpose=purpose,
        credit="Approved source credit",
        consent="Consent receipt ref 7",
        approver="Curator",
        caption_id=caption_id,
        caption_revision=caption_revision,
        variant=variant,
        expected_image_sha256=hashlib.sha256(exchange.derivative(item, variant)).hexdigest() if variant else "",
        authorized_destination={
            "private_handoff": "Private genealogy staging",
            "relative_copy": recipient,
            "family_review": "",
        }[purpose],
    )


def _open(recipient, code):
    start = recipient.get("/recipient")
    assert "Open a private photo invitation" in start.text
    return recipient.post("/recipient/open", data={"csrf": _csrf(start), "code": code}, headers=_HEADERS)


def test_proposals_bind_verso_source_and_preserve_raw_text_through_edits(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    back = items["postcard-back.jpg"]
    other = items["private-street.jpg"]
    fields = _values(
        app,
        item,
        kind="translation",
        locator="Verso line 3",
        source_asset=back.primary["asset_ref"],
        verbatim="  [word?] Then\n",
        interpretation="A proposed translation",
        provenance="local_tool",
        author="Sample drafter",
        method="Offline transcription 0.2",
        confidence="uncertain",
    )
    assert (
        operator.post(
            "/curator-evidence/propose", data={**fields, "source_asset": other.primary["asset_ref"]}, headers=_HEADERS
        ).status_code
        == 400
    )
    assert (
        operator.post("/curator-evidence/propose", data={**fields, "method": ""}, headers=_HEADERS).status_code == 400
    )
    saved = operator.post("/curator-evidence/propose", data=fields, headers=_HEADERS)
    assert saved.status_code == 303
    portal = operator.get(saved.headers["location"])
    assert "postcard-back.jpg (back)" in portal.text
    (proposal,) = evidence.list_proposals(item.bundle, item.photo_id)
    assert proposal["source_sha256"] == back.primary["sha256"]
    assert proposal["source_asset_ref"] == back.primary["asset_ref"]
    assert proposal["state"] == "pending"
    review = _values(
        app,
        item,
        proposal=proposal["id"],
        outcome="accepted",
        reviewer="Sample curator",
        reviewed_text="  Corrected wording\n",
        return_to="//another.example/path",
    )
    accepted = operator.post("/curator-evidence/review", data=review, headers=_HEADERS)
    assert accepted.status_code == 303
    assert accepted.headers["location"].startswith("/?b=")
    assert operator.post("/curator-evidence/review", data=review, headers=_HEADERS).status_code == 400
    (current,) = evidence.list_proposals(item.bundle, item.photo_id)
    assert current["state"] == "accepted"
    assert current["verbatim"] == fields["verbatim"]
    assert current["interpretation"] == fields["interpretation"]
    assert current["decision"]["reviewed_text"] == review["reviewed_text"]
    corrected = operator.post(
        "/curator-evidence/review",
        data={**review, "outcome": "rejected", "reason": "Wrong row", "revision": current["decision"]["revision"]},
        headers=_HEADERS,
    )
    assert corrected.status_code == 303
    assert evidence.list_proposals(item.bundle, item.photo_id)[0]["state"] == "rejected"
    assert evidence.list_proposals(item.bundle, back.photo_id) == []
    assert (item.bundle / "curator-evidence.sqlite3").stat().st_mode & 0o077 == 0


def test_offline_proposal_retry_returns_current_review_and_rejects_changed_draft(archive):
    _, _, items = archive
    front = items["postcard-front.jpg"]
    back = items["postcard-back.jpg"]
    arguments = {
        "source_photo_id": back.photo_id,
        "source_asset_ref": back.primary["asset_ref"],
        "locator": "Verso, line 1",
        "kind": "verso",
        "verbatim": "Page before words.",
        "interpretation": "",
        "provenance": "local_tool",
        "author": "Fixture task",
        "method": "Engine 0.5",
        "proposal_key": "a" * 32,
    }
    with ThreadPoolExecutor(max_workers=4) as workers:
        rows = list(workers.map(lambda _: evidence.propose(front.bundle, front.photo_id, **arguments), range(4)))
    assert [row["id"] for row in rows] == ["a" * 32] * 4
    assert len(evidence.list_proposals(front.bundle, front.photo_id)) == 1
    accepted = evidence.decide(
        front.bundle, rows[0]["id"], outcome="accepted", reviewer="Human Curator", reviewed_text="Page beside words."
    )
    assert evidence.propose(front.bundle, front.photo_id, **arguments) == accepted
    with pytest.raises(ValueError, match="different proposal content"):
        evidence.propose(front.bundle, front.photo_id, **{**arguments, "verbatim": "Different wording"})


def test_single_redeem_only_scoped_bytes_and_curator_moderates_private_feedback(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    station = items["station.jpg"]
    outside = items["private-street.jpg"]
    workspace = app.state.desk.workspace
    row = _caption(item, items["postcard-back.jpg"], accepted=False)
    fields = _values(
        app,
        item,
        asset_ref=item.primary["asset_ref"],
        purpose="family_review",
        credit="Credit",
        consent="Rights receipt",
        approver="Curator",
        caption_id=row["id"],
        variant=_choice(operator, item),
    )
    assert operator.post("/curator-evidence/approve", data=fields, headers=_HEADERS).status_code == 400
    assert (
        operator.post("/curator-evidence/approve", data={**fields, "approved": "yes"}, headers=_HEADERS).status_code
        == 400
    )
    accepted = evidence.decide(
        item.bundle, row["id"], outcome="accepted", reviewer="Curator", reviewed_text="Approved caption <letter>"
    )
    assert (
        operator.post("/curator-evidence/approve", data={**fields, "approved": "yes"}, headers=_HEADERS).status_code
        == 400
    )
    fields["caption_id"] = f"{row['id']}|{accepted['decision']['revision']}"
    assert (
        operator.post("/curator-evidence/approve", data={**fields, "approved": "yes"}, headers=_HEADERS).status_code
        == 303
    )
    (wrapped,) = exchange.list_approvals(workspace, item.collection_ref)
    first = wrapped["id"]
    assert wrapped["caption_revision"] == accepted["decision"]["revision"]
    another = _approval(app, station)
    elsewhere = _approval(app, outside)
    invite = _values(app, item, recipient="Relative fixture", days=7, feedback_allowed="yes")
    unsuitable = operator.post(
        "/curator-evidence/invite", data={**invite, "selected": [first, elsewhere]}, headers=_HEADERS
    )
    assert unsuitable.status_code == 400
    issued = operator.post("/curator-evidence/invite", data={**invite, "selected": [first, another]}, headers=_HEADERS)
    assert issued.status_code == 200, issued.text
    code = re.search(r'value="([^\"]+)" aria-label="Invitation code"', issued.text).group(1)
    assert code not in str(issued.headers)
    assert code.encode() not in (workspace / "curator-exchange.sqlite3").read_bytes()
    assert (workspace / "curator-exchange.sqlite3").stat().st_mode & 0o077 == 0

    recipient = _client(app)
    guest = _client(app)
    assert recipient.get(f"/recipient/image/{first}").status_code == 404
    assert recipient.get(f"/curator-evidence/exchange?b={item.batch_id}&p={item.photo_id}").status_code == 401
    assert recipient.get(f"/original/{item.batch_id}/{item.photo_id}/{item.primary['asset_ref']}").status_code == 401
    assert recipient.post("/recipient/open", data={"code": code}, headers=_HEADERS).status_code == 404
    opened = _open(recipient, code)
    assert opened.status_code == 303 and opened.headers["location"] == "/recipient"
    assert "HttpOnly" in opened.headers.get_list("set-cookie")[0]
    assert _open(guest, code).status_code == 404
    page = recipient.get("/recipient")
    assert page.headers["x-robots-tag"].startswith("noindex")
    assert "no-store" in page.headers["cache-control"]
    assert "Approved caption &lt;letter&gt;" in page.text
    assert "og:image" not in page.text
    assert "Private lower left" not in page.text and "Unreviewed caption" not in page.text
    assert "Relative fixture" not in page.text and "Rights receipt" not in page.text
    image = recipient.get(f"/recipient/image/{first}")
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(image.content)) as decoded:
        decoded.load()
        assert max(decoded.size) == 1400 and not decoded.getexif()
    assert hashlib.sha256(image.content).hexdigest() != item.primary["sha256"]
    assert recipient.get(f"/recipient/image/{another}").status_code == 200
    assert recipient.get(f"/recipient/image/{elsewhere}").status_code == 404
    form = {"csrf": _csrf(page), "approval": first, "suggestion": "Private note from recipient"}
    assert (
        recipient.post("/recipient/feedback", data=form, headers={"Origin": "https://another.example"}).status_code
        == 403
    )
    assert (
        recipient.post("/recipient/feedback", data={**form, "approval": elsewhere}, headers=_HEADERS).status_code == 404
    )
    assert recipient.post("/recipient/feedback", data=form, headers=_HEADERS).status_code == 303
    assert recipient.post("/recipient/feedback", data=form, headers=_HEADERS).status_code == 404
    next_page = recipient.get("/recipient")
    assert "Suggestion sent privately" in next_page.text
    assert form["suggestion"] not in next_page.text
    (feedback,) = exchange.list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id)
    promote = _values(app, item, feedback=feedback["id"], reviewed_at=1)
    assert operator.post("/curator-evidence/promote-feedback", data=promote, headers=_HEADERS).status_code == 400
    review = _values(
        app,
        item,
        feedback=feedback["id"],
        reviewer="Curator",
        text="Edited context",
        outcome="accepted",
        note="Corroborate locally",
    )
    assert operator.post("/curator-evidence/feedback", data=review, headers=_HEADERS).status_code == 303
    (reviewed,) = exchange.list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id)
    assert reviewed["reviewed_text"] == "Edited context" and reviewed["text"] == form["suggestion"]
    assert "Edited context" not in recipient.get("/recipient").text
    pending_number = len(evidence.list_proposals(item.bundle, item.photo_id))
    assert operator.post("/curator-evidence/promote-feedback", data=promote, headers=_HEADERS).status_code == 400
    promote["reviewed_at"] = reviewed["reviewed_at"]
    assert operator.post("/curator-evidence/promote-feedback", data=promote, headers=_HEADERS).status_code == 303
    assert operator.post("/curator-evidence/promote-feedback", data=promote, headers=_HEADERS).status_code == 303
    promoted = evidence.list_proposals(item.bundle, item.photo_id)
    assert len(promoted) == pending_number + 1
    (relative_caption,) = [record for record in promoted if record["provenance"] == "recipient_feedback"]
    assert relative_caption["state"] == "accepted" and relative_caption["feedback_ref"] == feedback["id"]
    assert relative_caption["source_asset_ref"] == item.primary["asset_ref"]
    assert relative_caption["verbatim"] == form["suggestion"]
    assert relative_caption["decision"]["reviewed_text"] == "Edited context"
    assert len(exchange.list_approvals(workspace, item.collection_ref)) == 2
    assert "Edited context" not in recipient.get("/recipient").text

    second_note = {**form, "approval": another}
    assert recipient.post("/recipient/feedback", data=second_note, headers=_HEADERS).status_code == 303
    (declined,) = exchange.list_feedback(workspace, station.collection_ref, station.batch_id, station.photo_id)
    reject_review = _values(
        app, station, feedback=declined["id"], reviewer="Curator", outcome="rejected", note="Unrelated"
    )
    assert operator.post("/curator-evidence/feedback", data=reject_review, headers=_HEADERS).status_code == 303
    (rejected,) = exchange.list_feedback(workspace, station.collection_ref, station.batch_id, station.photo_id)
    reject_promotion = _values(app, station, feedback=rejected["id"], reviewed_at=rejected["reviewed_at"])
    assert (
        operator.post("/curator-evidence/promote-feedback", data=reject_promotion, headers=_HEADERS).status_code == 400
    )
    assert evidence.list_proposals(station.bundle, station.photo_id) == []

    assert (
        operator.post(
            "/curator-evidence/revoke", data=_values(app, item, record=first, record_type="approval"), headers=_HEADERS
        ).status_code
        == 303
    )
    assert recipient.get(f"/recipient/image/{first}").status_code == 404
    assert recipient.get(f"/recipient/image/{another}").status_code == 200
    (invitation,) = exchange.list_invites(workspace, item.collection_ref)
    assert (
        operator.post(
            "/curator-evidence/revoke",
            data=_values(app, item, record=invitation["id"], record_type="invite"),
            headers=_HEADERS,
        ).status_code
        == 303
    )
    assert recipient.get(f"/recipient/image/{another}").status_code == 404


def test_expiry_and_one_time_redemption_are_atomic(archive):
    app, _, items = archive
    item = items["postcard-front.jpg"]
    workspace = app.state.desk.workspace
    approved = _approval(app, item)
    _approval(app, items["private-street.jpg"])
    invite, code = exchange.issue(workspace, item.collection_ref, [approved], recipient="Limited scope", days=1)
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda _: exchange.redeem(workspace, code), range(4)))
    (session,) = [value for value in results if value]
    assert exchange.recipient_image(workspace, session, approved)
    with pytest.raises(ValueError, match="unavailable"):
        exchange.send_feedback(workspace, session, approved, "Viewer permissions only")
    with sqlite3.connect(workspace / "curator-exchange.sqlite3") as database:
        database.execute("UPDATE invite SET expires_at = 1 WHERE id = ?", (invite,))
    assert exchange.recipient_view(workspace, session) is None
    assert exchange.recipient_image(workspace, session, approved) is None
    assert exchange.redeem(workspace, code) is None


def test_export_requires_handoff_approval_and_contains_exact_safe_payload(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    row = _caption(item, items["postcard-back.jpg"])
    family = _approval(app, item)
    handoff = _approval(app, item, purpose="private_handoff", caption_id=row["id"])
    other = _approval(app, items["private-street.jpg"], purpose="private_handoff")
    fields = _values(app, item, destination="Private genealogy staging")
    for invalid in ([family], [handoff, other], [handoff, handoff]):
        rejected = operator.post("/curator-evidence/export", data={**fields, "selected": invalid}, headers=_HEADERS)
        assert rejected.status_code == 400
    result = operator.post("/curator-evidence/export", data={**fields, "selected": [handoff]}, headers=_HEADERS)
    assert result.status_code == 200
    wrong_destination = operator.post(
        "/curator-evidence/export",
        data={**fields, "selected": [handoff], "destination": "Different destination"},
        headers=_HEADERS,
    )
    assert wrong_destination.status_code == 400
    with ZipFile(io.BytesIO(result.content)) as packet:
        assert set(packet.namelist()) == {"receipt.json", "photos/photo-1.jpg"}
        receipt = json.loads(packet.read("receipt.json"))
        assert receipt["destination"] == fields["destination"]
        (asset,) = receipt["assets"]
        assert asset["asset_ref"] == item.primary["asset_ref"]
        assert asset["consent"]["reference"] == "Consent receipt ref 7"
        assert asset["approved_caption"] == row["decision"]["reviewed_text"]
        assert asset["caption_provenance"] == "local_tool" and asset["derivative_type"] == "full_photo"
        assert asset["sha256"] == hashlib.sha256(packet.read(asset["derivative"])).hexdigest()
        assert asset["sha256"] != item.primary["sha256"]
        assert "Private lower left" not in json.dumps(receipt) and "Private literal wording" not in json.dumps(receipt)
    raw_photo = item.bundle / item.photo["path"]
    raw_photo.write_bytes(_jpeg("cyan"))
    with pytest.raises(ValueError, match="receipt"):
        exchange.derivative(item, "photo")
    # The already approved packet remains pinned to its reviewed bytes.
    saved = operator.post("/curator-evidence/export", data={**fields, "selected": [handoff]}, headers=_HEADERS)
    assert saved.status_code == 200


def test_genealogy_handoff_checks_current_review_and_separate_consent(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    desk = app.state.desk
    _, revision = desk.review(
        item,
        "photo",
        "",
        "human_confirmed",
        "Fixture curator",
        "Independent album record",
        person_ref="fixture-vault-person-7",
    )
    approval_fields = _values(
        app,
        item,
        asset_ref=item.primary["asset_ref"],
        purpose="private_handoff",
        credit="Credit",
        consent="Photo permission",
        approver="Curator",
        variant=_choice(operator, item),
        approved="yes",
        authorized_destination="Private genealogy staging",
        association=f"photo|{revision}",
        association_consent="Association permission fixture 8",
    )
    for invalid in (
        {"association_consent": ""},
        {"association": "photo|stale"},
        {"purpose": "family_review", "authorized_destination": ""},
    ):
        result = operator.post("/curator-evidence/approve", data={**approval_fields, **invalid}, headers=_HEADERS)
        assert result.status_code == 400
    result = operator.post("/curator-evidence/approve", data=approval_fields, headers=_HEADERS)
    assert result.status_code == 303
    (approval,) = exchange.list_approvals(desk.workspace, item.collection_ref)
    fields = _values(app, item, destination="Private genealogy staging", selected=[approval["id"]])
    exported = operator.post("/curator-evidence/export", data=fields, headers=_HEADERS)
    assert exported.status_code == 200
    with ZipFile(io.BytesIO(exported.content)) as packet:
        receipt = json.loads(packet.read("receipt.json"))
    assert receipt["assets"][0]["genealogy_association"] == {
        "person_ref": "fixture-vault-person-7",
        "region_ref": "photo",
        "review_revision": revision,
        "association_permission": "Association permission fixture 8",
    }
    assert "Independent album record" not in json.dumps(receipt)
    current = desk.find(item.batch_id, item.photo_id)
    desk.review(current, "photo", revision, "undo", "Fixture curator", "Undo the review revision")
    withdrawn = operator.post("/curator-evidence/export", data=fields, headers=_HEADERS)
    assert withdrawn.status_code == 400
    assert "genealogy association changed" in withdrawn.text


def test_cropped_and_caption_only_approvals_have_narrow_media_scope(archive):
    app, _, items = archive
    item = items["postcard-front.jpg"]
    row = _caption(item, items["postcard-back.jpg"])
    crop_folder = item.bundle / "crops"
    crop_folder.mkdir(exist_ok=True)
    Image.new("RGB", (80, 45), "green").save(crop_folder / "fixture-crop.jpg")
    with_crop = replace(item, photo={**item.photo, "face_ids": ["fixture-crop"]})
    crop = _approval(app, with_crop, variant="crop:fixture-crop")
    caption = _approval(app, item, variant="", caption_id=row["id"])
    with pytest.raises(ValueError, match="this item"):
        _approval(app, item, variant="crop:fixture-crop")
    workspace = app.state.desk.workspace
    _, crop_code = exchange.issue(workspace, item.collection_ref, [crop], recipient="Crop reviewer", days=1)
    _, caption_code = exchange.issue(workspace, item.collection_ref, [caption], recipient="Caption reviewer", days=1)
    crop_session = exchange.redeem(workspace, crop_code)
    caption_session = exchange.redeem(workspace, caption_code)
    with Image.open(io.BytesIO(exchange.recipient_image(workspace, crop_session, crop))) as decoded:
        assert decoded.size == (80, 45)
    assert exchange.recipient_image(workspace, caption_session, crop) is None
    assert exchange.recipient_image(workspace, caption_session, caption) is None
    (received,) = exchange.recipient_view(workspace, caption_session)["items"]
    assert received["caption"] == row["decision"]["reviewed_text"] and not received["variant"]


def test_crop_must_match_exact_signed_preview_after_replacement_or_removal(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    index_path = item.bundle / "data" / "photo_index.json"
    registry = json.loads(index_path.read_text())
    registry["photos"][item.photo_id]["face_ids"] = ["fixture-crop"]
    index_path.write_text(json.dumps(registry))
    crop = item.bundle / "crops" / "fixture-crop.jpg"
    crop.parent.mkdir(exist_ok=True)
    Image.new("RGB", (80, 60), "green").save(crop)
    choice = _choice(operator, item, "crop:fixture-crop")
    first_preview = operator.get(f"/curator-evidence/preview?{_media_query(item, choice=choice)}")
    assert first_preview.status_code == 200
    assert hashlib.sha256(first_preview.content).hexdigest() == choice.split("|")[1]
    form = _values(
        app,
        item,
        asset_ref=item.primary["asset_ref"],
        purpose="relative_copy",
        authorized_destination="Fixture relative",
        variant=choice,
        credit="Approved source",
        consent="Fixture retained copy permission",
        approver="Curator",
        approved="yes",
    )
    Image.new("RGB", (80, 60), "blue").save(crop)
    stale = operator.post("/curator-evidence/approve", data=form, headers=_HEADERS)
    assert stale.status_code == 400 and "image copy changed" in stale.text
    crop.unlink()
    unavailable = operator.post("/curator-evidence/approve", data=form, headers=_HEADERS)
    assert unavailable.status_code == 400 and "preview is unavailable" in unavailable.text
    assert exchange.list_approvals(app.state.desk.workspace, item.collection_ref) == []
    Image.new("RGB", (80, 60), "red").save(crop)
    form["variant"] = _choice(operator, item, "crop:fixture-crop")
    response = operator.post("/curator-evidence/approve", data=form, headers=_HEADERS)
    assert response.status_code == 303
    (approval,) = exchange.list_approvals(app.state.desk.workspace, item.collection_ref)
    assert approval["image_sha256"] == form["variant"].split("|")[1] != choice.split("|")[1]


def test_portable_review_limits_copy_use_and_imports_scoped_replies_atomically(archive):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    station = items["station.jpg"]
    outside = items["private-street.jpg"]
    workspace = app.state.desk.workspace
    approved_caption = _caption(item, items["postcard-back.jpg"])
    photo_copy = _approval(app, item, purpose="relative_copy", caption_id=approved_caption["id"])
    station_copy = _approval(app, station, purpose="relative_copy")
    another_recipient = _approval(app, station, purpose="relative_copy", recipient="Another relative")
    another_collection = _approval(app, outside, purpose="relative_copy")
    loopback = _approval(app, item, purpose="family_review")
    handoff = _approval(app, item, purpose="private_handoff")
    issue = _values(app, item, recipient="Fixture relative", retention="yes", days=14)
    for invalid in ([loopback], [handoff], [photo_copy, another_recipient], [photo_copy, another_collection]):
        assert (
            operator.post("/curator-evidence/packet", data={**issue, "selected": invalid}, headers=_HEADERS).status_code
            == 400
        )
    no_ack = operator.post(
        "/curator-evidence/packet", data={**issue, "selected": [photo_copy], "retention": ""}, headers=_HEADERS
    )
    assert no_ack.status_code == 400
    packet = operator.post(
        "/curator-evidence/packet", data={**issue, "selected": [photo_copy, station_copy]}, headers=_HEADERS
    )
    assert packet.status_code == 200 and "attachment" in packet.headers["content-disposition"]
    assert "Prepared for Fixture relative" in packet.text and "copy stays on your device" in packet.text
    assert "Approved caption &lt;letter&gt;" in packet.text and "Private literal wording" not in packet.text
    assert "Approved source credit" in packet.text and "Consent receipt ref 7" not in packet.text
    assert "http://" not in packet.text and "https://" not in packet.text and "og:" not in packet.text
    packet_id = re.search(r'data-packet="([a-f0-9]+)"', packet.text).group(1)
    code = re.search(r'data-code="([^"]+)"', packet.text).group(1)
    assert exchange.redeem(workspace, code) is None
    assert code.encode() not in (workspace / "curator-exchange.sqlite3").read_bytes()

    def upload(target, suggestions, *, bearer=code, id=packet_id):
        reply = {
            "schema": "rhodesli-relative-reply/1",
            "packet": id,
            "code": bearer,
            "suggestions": [{"item": ref, "text": text} for ref, text in suggestions],
        }
        return operator.post(
            "/curator-evidence/import-return",
            data=_values(app, target),
            files={"reply": ("reply.json", json.dumps(reply).encode(), "application/json")},
            headers=_HEADERS,
        )

    assert upload(outside, [(photo_copy, "A reply")]).status_code == 400
    assert upload(item, [(photo_copy, "A reply")], bearer="z" * 43).status_code == 400
    assert upload(item, [(photo_copy, "A reply"), (another_collection, "Foreign item")]).status_code == 400
    assert exchange.list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id) == []
    assert upload(item, [(photo_copy, "A reply"), (photo_copy, "Duplicate item")]).status_code == 400
    valid = upload(item, [(photo_copy, "A reply")])
    assert valid.status_code == 200 and "New suggestions: 1" in valid.text
    repeated = upload(item, [(photo_copy, "A reply")])
    assert repeated.status_code == 200 and "already imported" in repeated.text
    assert upload(item, [(photo_copy, "Different wording")]).status_code == 400
    (feedback,) = exchange.list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id)
    assert feedback["text"] == "A reply" and feedback["outcome"] is None
    exchange.revoke(workspace, item.collection_ref, station_copy, invite=False)
    assert upload(item, [(station_copy, "Returned after permission was withdrawn")]).status_code == 400
    exchange.revoke(workspace, item.collection_ref, packet_id, invite=True)
    assert upload(item, [(photo_copy, "A reply")]).status_code == 400
    assert "Approved caption" in packet.text  # The copy already downloaded still exists.
    future, future_code, _, _ = exchange.issue_portable(
        workspace, item.collection_ref, [photo_copy], recipient="Fixture relative", days=1
    )
    with sqlite3.connect(workspace / "curator-exchange.sqlite3") as database:
        database.execute("UPDATE invite SET expires_at = 1 WHERE id = ?", (future,))
    assert upload(item, [(photo_copy, "A late reply")], bearer=future_code, id=future).status_code == 400
    with pytest.raises(ValueError, match="128 KB"):
        portable.read_reply(b" " * (portable.MAX_REPLY_BYTES + 1))


@pytest.mark.parametrize("legacy_version", [0, 1])
def test_populated_legacy_ledgers_preserve_reviews_and_loopback_entitlements(archive, legacy_version):
    app, operator, items = archive
    item = items["postcard-front.jpg"]
    back = items["postcard-back.jpg"]
    workspace = app.state.desk.workspace
    arguments = {
        "source_photo_id": back.photo_id,
        "source_asset_ref": back.primary["asset_ref"],
        "locator": "Verso line 1",
        "kind": "caption",
        "verbatim": "Original",
        "interpretation": "Proposed wording",
        "provenance": "human",
        "author": "Fixture curator",
        "proposal_key": "e" * 32,
    }
    proposal = evidence.propose(item.bundle, item.photo_id, **arguments)
    accepted = evidence.decide(
        item.bundle, proposal["id"], outcome="accepted", reviewer="Curator", reviewed_text="Reviewed"
    )
    approval = _approval(app, item, caption_id=proposal["id"])
    _, active_code = exchange.issue(workspace, item.collection_ref, [approval], recipient="Active relative", days=2)
    session = exchange.redeem(workspace, active_code)
    _, unused_code = exchange.issue(workspace, item.collection_ref, [approval], recipient="Waiting relative", days=2)
    with sqlite3.connect(item.bundle / "curator-evidence.sqlite3") as db:
        db.execute("ALTER TABLE proposal DROP COLUMN feedback_ref")
        db.execute(f"PRAGMA user_version = {legacy_version}")
    with sqlite3.connect(workspace / "curator-exchange.sqlite3") as db:
        for column in (
            "authorized_destination",
            "association_region",
            "association_revision",
            "association_consent",
            "person_ref",
            "private_label",
        ):
            db.execute(f"ALTER TABLE approval DROP COLUMN {column}")
        db.execute("ALTER TABLE invite DROP COLUMN mode")
        db.execute(f"PRAGMA user_version = {legacy_version}")

    reopened = operator.get(f"/curator-evidence/exchange?{_media_query(item)}")
    assert reopened.status_code == 200 and "Earlier approval" in reopened.text
    (proposal,) = evidence.list_proposals(item.bundle, item.photo_id)
    assert proposal == accepted and not proposal["feedback_ref"]
    assert evidence.propose(item.bundle, item.photo_id, **arguments) == accepted
    assert exchange.recipient_image(workspace, session, approval)
    assert exchange.redeem(workspace, active_code) is None
    opened = exchange.redeem(workspace, unused_code)
    assert exchange.recipient_view(workspace, opened)["items"][0]["caption"] == "Reviewed"
    assert {row["mode"] for row in exchange.list_invites(workspace, item.collection_ref)} == {"loopback"}
    with pytest.raises(ValueError, match="purpose"):
        exchange.issue_portable(workspace, item.collection_ref, [approval], recipient="Waiting relative", days=1)


def test_historical_context_keeps_photo_text_separate_from_the_cited_reference(archive):
    app, operator, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    fields = _values(app, front, kind="historical_context", source_asset=back.primary["asset_ref"],
                     locator="Back, first line", verbatim="At the fair",
                     interpretation="This might refer to the fixture fair.", author="Fixture reader",
                     provenance="human", source_excerpt="The fair opened in August.")
    assert operator.post("/curator-evidence/propose", data=fields, headers=_HEADERS).status_code == 400
    fields["citation"] = "Synthetic municipal program, 1932, p. 4"
    assert operator.post("/curator-evidence/propose", data=fields, headers=_HEADERS).status_code == 303
    proposal, = evidence.list_proposals(front.bundle, front.photo_id)
    assert proposal["state"] == "pending" and proposal["source_sha256"] == back.primary["sha256"]
    assert proposal["verbatim"] == "At the fair" and proposal["source_excerpt"] == fields["source_excerpt"]
    assert proposal["citation"] == fields["citation"]


def test_pre_citation_ledger_keeps_reviewed_wording(archive):
    _, _, items = archive
    front = items["postcard-front.jpg"]
    accepted = _caption(front, items["postcard-back.jpg"])
    with sqlite3.connect(front.bundle / "curator-evidence.sqlite3") as db:
        db.execute("ALTER TABLE proposal DROP COLUMN citation")
        db.execute("ALTER TABLE proposal DROP COLUMN source_excerpt")
        db.execute("PRAGMA user_version = 2")
    row, = evidence.list_proposals(front.bundle, front.photo_id)
    assert row["decision"] == accepted["decision"] and row["state"] == "accepted"
    assert row["citation"] == row["source_excerpt"] == ""


def test_album_reply_inbox_is_scoped_and_keeps_promotion_explicit(archive):
    from bs4 import BeautifulSoup
    from scripts.curator_family_inbox import url

    app, operator, items = archive
    first, second, outside = (items[name] for name in ("postcard-front.jpg", "station.jpg", "private-street.jpg"))
    workspace = app.state.desk.workspace

    def reply(*photos):
        scope = photos[0].collection_ref
        approvals = [_approval(app, photo, purpose="relative_copy") for photo in photos]
        packet, code, _, _ = exchange.issue_portable(workspace, scope, approvals, recipient="Fixture relative", days=2)
        inputs = [(ref, "Recollection of " + photo.title) for ref, photo in zip(approvals, photos, strict=True)]
        return exchange.import_portable_feedback(workspace, scope, packet, code, inputs)

    assert reply(first, second) == 2 and reply(outside) == 1
    desk = BeautifulSoup(operator.get("/", params={"collection": first.collection_ref}).text, "html.parser")
    link = desk.select_one('[aria-label="Family replies"] a')
    assert link["href"] == url(first.collection_ref) and "2 pending" in link.get_text()
    page = operator.get(link["href"])
    assert outside.title not in page.text
    assert _client(app).get(link["href"]).status_code == 401
    photos = BeautifulSoup(page.text, "html.parser").select("section")
    assert {s.h2.a.get_text() for s in photos} == {first.title, second.title}
    for section in photos:
        target = first if section.h2.a.get_text() == first.title else second
        image = section.img["src"]
        assert operator.get(image).content == exchange.derivative(target, "photo")
        assert operator.get(image.replace(target.collection_ref, outside.collection_ref)).status_code == 404
        assert _client(app).get(image).status_code == 401
        form = section.form
        fields = {control["name"]: control["value"] for control in form.select('input[type="hidden"]')}
        fields.update(reviewer="Private curator", outcome="accepted" if target == first else "rejected",
                      note="Compared with the scan", text="Tram terminus")
        failed = operator.post(form["action"], headers=_HEADERS, data={**fields, "outcome": "rejected", "note": ""})
        assert failed.status_code == 400 and "Return to family replies" in failed.text
        failed_form = BeautifulSoup(failed.text, "html.parser").form
        assert failed_form.select_one('[name=reviewer]')["value"] == fields["reviewer"]
        assert failed_form.select_one('[name=text]').get_text() == fields["text"]
        assert operator.post(form["action"], headers=_HEADERS, data={**fields, "inbox_scope": outside.collection_ref}).status_code == 404
        assert operator.post(form["action"], headers=_HEADERS, data=fields).headers["location"] == link["href"]
    assert "All family replies have been reviewed" in operator.get(link["href"]).text
    assert "No scans match" in operator.get("/", params={"q": "Tram terminus"}).text
    reviewed = BeautifulSoup(operator.get(url(first.collection_ref, reviewed=True)).text, "html.parser")
    form = reviewed.select_one('form[action$="/promote-feedback"]')
    fields = {control["name"]: control["value"] for control in form.select('input[type="hidden"]')}
    response = operator.post(form["action"], headers=_HEADERS, data=fields)
    assert response.headers["location"] == url(first.collection_ref, reviewed=True)
    assert "View in evidence" in operator.get(response.headers["location"]).text
    assert "Reviewed caption" in operator.get("/", params={"q": "Tram terminus"}).text
