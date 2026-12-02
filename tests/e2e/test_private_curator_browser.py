"""Exercise the standalone curator's real same-origin forms in Chromium."""

import io
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from tests.e2e.conftest import _find_free_port, _wait_for_server

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


@pytest.fixture
def curator_browser_server(tmp_path):
    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"
    workspace = tmp_path / "private-desk"
    log = tmp_path / "curator-server.log"
    with log.open("w") as output:
        proc = subprocess.Popen([
            sys.executable, "-m", "scripts.private_curator", "--workspace", str(workspace),
            "--port", str(port), "--execute",
        ], cwd=Path(__file__).resolve().parents[2], stdout=output, stderr=output)
        try:
            _wait_for_server(f"{url}/unlock")
            key = next(line.removeprefix("Local access key: ") for line in log.read_text().splitlines()
                       if line.startswith("Local access key: "))
            yield url, key, workspace
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def _upload(name, kind, color):
    with io.BytesIO() as output, Image.new("RGB", (700, 700), color) as image:
        image.save(output, format=kind)
        return {"name": name, "mimeType": f"image/{kind.lower()}", "buffer": output.getvalue()}


def test_browser_import_and_review_private_pair(page, curator_browser_server):
    url, key, workspace = curator_browser_server
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("heading", name="Bring in your first scans").wait_for()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files([
        _upload("photo-front.png", "PNG", "navy"), _upload("photo-back.tiff", "TIFF", "ivory"),
    ])
    for label, value in (
        ("New collection name", "Synthetic collection"), ("Source", "Fixture envelope"),
        ("Custodian", "Fixture custodian"), ("Reviewer", "Fixture reviewer")
    ):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_role("heading", name="photo-front.png").wait_for()
    page.get_by_role("link", name="Back", exact=True).click()
    page.reload(wait_until="load")
    preview = page.locator(".image-well img")
    assert preview.get_attribute("alt") == "Back scan of photo-back.tiff"
    assert preview.evaluate("async image => { await image.decode(); return image.naturalWidth; }") == 700
    assert not list((workspace / ".spool").iterdir())

    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.documentElement.scrollWidth") == 375
    album = page.get_by_label("Album", exact=True)
    assert not album.is_visible()
    page.get_by_role("button", name="Filters", exact=True).click()
    assert album.is_visible()
    page.get_by_role("button", name="Filters", exact=True).click()
    page.get_by_role("link", name="Human review").click()
    review = page.locator("#review")
    review.get_by_text("Record review").click()
    review.get_by_label("Evidence or review note").fill("Album date still uncertain.")
    review.get_by_role("button", name="Keep unresolved").click()
    page.get_by_text("1 of 1 reviewed").wait_for()
    review.get_by_role("button", name="Undo latest decision").click()
    page.get_by_text("0 of 1 reviewed").wait_for()


def test_browser_scoped_invite_feedback_and_revoke(page, curator_browser_server):
    url, key, _ = curator_browser_server
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files([
        _upload("postcard-front.png", "PNG", "darkred"), _upload("postcard-back.png", "PNG", "ivory"),
    ])
    for label, value in (
        ("New collection name", "Synthetic postcard album"), ("Source", "Fixture envelope"),
        ("Custodian", "Fixture custodian"), ("Reviewer", "Fixture curator"),
    ):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    context = page.locator("#context")
    page.get_by_role("link", name="Back", exact=True).click()
    context.get_by_label("Proposal type").select_option("caption")
    assert context.get_by_label("Source image").locator("option:checked").inner_text() == "postcard-back.png (back)"
    context.get_by_label("Evidence locator").fill("Verso, lower left")
    context.get_by_label("Verbatim text").fill("At the old station.")
    context.get_by_label("Interpretation, proposed caption or question").fill("At the station, probably in autumn.")
    context.get_by_label("Author").fill("Fixture curator")
    context.get_by_role("button", name="Save proposal").click()
    context.get_by_role("heading", name="Caption · Pending").wait_for()
    context.get_by_label("Reviewer", exact=True).fill("Second reader")
    context.get_by_label("Reviewed wording").fill("A family vignette at the old station.")
    context.get_by_role("button", name="Accept wording").click()
    context.get_by_role("heading", name="Caption · Accepted").wait_for()
    context.get_by_text("Sharing opens for postcard-front.png (front).").wait_for()
    context.get_by_role("link", name="Manage sharing and private feedback").click()

    approval = page.locator('form[action="/curator-evidence/approve"]')
    approval.get_by_label("Accepted caption").select_option(label="A family vignette at the old station.")
    approval.get_by_label("Image copy").select_option(label="Full-photo copy")
    approval.get_by_label("Source credit shown with the item").fill("Synthetic postcard album")
    approval.get_by_label("Permission reference", exact=True).fill("Fixture permission A")
    approval.get_by_label("Approved by").fill("Second reader")
    approval.get_by_label("I reviewed these exact selections").check()
    approval.get_by_role("button", name="Save sharing approval").click()
    invite = page.locator('form[action="/curator-evidence/invite"]')
    invite.locator('input[name="selected"]').check()
    invite.get_by_label("Recipient name or label").fill("Fixture relative")
    invite.get_by_label("Invite private feedback").check()
    invite.get_by_role("button", name="Create one-time code").click()
    code = page.get_by_label("Invitation code").input_value()
    assert code not in page.url

    recipient = page.context.browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    try:
        phone = recipient.new_page()
        phone.goto(url + "/recipient")
        phone.get_by_label("One-time invitation code").fill(code)
        phone.get_by_role("button", name="Open invitation").click()
        phone.get_by_text("A family vignette at the old station.").wait_for()
        assert phone.locator('meta[property^="og:"]').count() == 0
        assert phone.get_by_text("Verso, lower left").count() == 0
        photo = phone.get_by_role("img", name="Approved historical photograph")
        image_path = photo.get_attribute("src")
        phone.reload()
        assert photo.evaluate("async image => { await image.decode(); return image.naturalWidth; }") == 700
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert phone.get_by_role("button", name="Send private suggestion").bounding_box()["height"] >= 44
        phone.get_by_label("Suggestion for item 1").fill("The old railway station.")
        phone.get_by_role("button", name="Send private suggestion").click()
        phone.get_by_text("Suggestion sent privately to the curator.").wait_for()
        assert phone.get_by_text("The old railway station.").count() == 0

        page.get_by_role("link", name="Return to sharing").click()
        reply = page.locator('form[action="/curator-evidence/feedback"]')
        reply.get_by_label("Reviewer").fill("Second reader")
        reply.get_by_label("Reviewed wording").fill("Reported as the old station by the invited relative.")
        reply.get_by_role("button", name="Accept suggestion").click()
        page.get_by_text("Accepted by Second reader").wait_for()
        page.get_by_role("button", name="Use as caption evidence").click()
        page.get_by_text("Private invite feedback · Fixture relative").wait_for()
        context.get_by_role("link", name="Manage sharing and private feedback").click()
        page.get_by_role("button", name="Revoke invitation").click()
        page.get_by_text("Revoked. Expires", exact=False).wait_for()
        assert recipient.request.get(url + image_path).status == 404
        phone.reload()
        phone.get_by_role("heading", name="Open a private photo invitation").wait_for()
    finally:
        recipient.close()


def test_browser_download_open_offline_and_import_relative_reply(page, curator_browser_server, tmp_path):
    url, key, _ = curator_browser_server
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files(_upload("synthetic-yard.png", "PNG", "teal"))
    for label, value in (
        ("New collection name", "Synthetic family album"), ("Source", "Fixture envelope"),
        ("Custodian", "Fixture custodian"), ("Reviewer", "Fixture curator"),
    ):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_role("link", name="Manage sharing and private feedback").click()
    approval = page.locator('form[action="/curator-evidence/approve"]')
    approval.get_by_label("Image copy").select_option(label="Full-photo copy")
    approval.get_by_label("Permitted use").select_option("relative_copy")
    approval.get_by_label("Authorized recipient or destination").fill("Fixture cousin")
    approval.get_by_label("Source credit shown with the item").fill("Synthetic family album")
    approval.get_by_label("Permission reference", exact=True).fill("Fixture copy permission A")
    approval.get_by_label("Approved by").fill("Fixture curator")
    approval.get_by_label("I reviewed these exact selections").check()
    approval.get_by_role("button", name="Save sharing approval").click()
    issue = page.locator('form[action="/curator-evidence/packet"]')
    issue.locator('input[name="selected"]').check()
    issue.get_by_label("I understand the relative can keep this downloaded copy").check()
    with page.expect_download() as issued:
        issue.get_by_role("button", name="Download for this relative").click()
    packet_path = tmp_path / "rhodesli-relative-review.html"
    issued.value.save_as(packet_path)

    receiver = page.context.browser.new_context(
        offline=True, accept_downloads=True, viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True,
    )
    try:
        external = []
        phone = receiver.new_page()
        phone.on("request", lambda event: external.append(event.url) if event.url.startswith(("http://", "https://")) else None)
        phone.goto(packet_path.as_uri())
        phone.get_by_role("heading", name="Private photo review").wait_for()
        phone.get_by_text("Prepared for Fixture cousin.").wait_for()
        assert phone.get_by_text("This copy stays on your device", exact=False).is_visible()
        photo = phone.get_by_role("img", name="Approved photograph")
        assert photo.evaluate("async image => { await image.decode(); return image.naturalWidth; }") == 700
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert phone.get_by_role("button", name="Save private reply").bounding_box()["height"] >= 44
        phone.get_by_label("What do you recognize or want to correct in photo 1?").fill("This is the old courtyard.")
        with phone.expect_download() as downloaded:
            phone.get_by_role("button", name="Save private reply").click()
        reply_path = tmp_path / "rhodesli-relative-reply.json"
        downloaded.value.save_as(reply_path)
        assert external == []
        phone.screenshot(path=tmp_path / "relative-offline-phone.png", full_page=True)

        importer = page.locator('form[action="/curator-evidence/import-return"]')
        importer.get_by_label("Reply file").set_input_files(reply_path)
        importer.get_by_role("button", name="Import reply").click()
        page.get_by_text("New suggestions: 1", exact=False).wait_for()
        page.get_by_role("link", name="Return to sharing").click()
        page.locator("#feedback pre").get_by_text("This is the old courtyard.", exact=True).wait_for()
        curator = page.locator('form[action="/curator-evidence/feedback"]')
        curator.get_by_label("Reviewer").fill("Fixture curator")
        curator.get_by_role("button", name="Accept suggestion").click()
        page.get_by_text("Accepted by Fixture curator").wait_for()
        page.get_by_role("button", name="Stop replies to this copy").click()
        page.get_by_text("Revoked. Reply deadline", exact=False).wait_for()
        importer.get_by_label("Reply file").set_input_files(reply_path)
        importer.get_by_role("button", name="Import reply").click()
        page.get_by_text("expired or revoked packet", exact=False).wait_for()
        phone.reload()
        assert photo.evaluate("async image => { await image.decode(); return image.naturalWidth; }") == 700
        assert external == []
    finally:
        receiver.close()
