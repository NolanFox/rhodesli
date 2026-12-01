"""Exercise continuing a family's offline reply without browsers storing a copy."""

import json

import pytest

from scripts.curator_portable import read_reply, render_packet


@pytest.mark.e2e
def test_relative_can_resume_only_the_matching_file_and_keep_new_wording(page, tmp_path):
    ids = [f"{n:032x}" for n in range(1, 4)]
    rows = [{"id": item, "image": b"", "caption": f"Practice caption {n}", "credit": "Practice archive"}
            for n, item in enumerate(ids)]
    packet = tmp_path / "photos.html"
    packet.write_bytes(render_packet("c" * 32, "a" * 43, 2000000000, "Practice relative", rows))
    page.set_viewport_size({"width": 390, "height": 844})
    external = []
    page.on("request", lambda req: external.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    page.context.set_offline(True)
    page.goto(packet.as_uri())
    page.get_by_label("What do you recognize or want to correct in photo 1?").fill("The first viewpoint")
    page.get_by_role("button", name="Next").click()
    assert not page.get_by_role("heading", name="Photo 1").is_visible()
    page.get_by_label("What do you recognize or want to correct in photo 2?").fill("The second viewpoint")
    with page.expect_download() as download:
        page.get_by_role("button", name="Save private reply").click()
    destination = tmp_path / "draft.json"
    download.value.save_as(destination)
    _, _, suggestions = read_reply(destination.read_bytes())
    assert suggestions == [(ids[0], "The first viewpoint"), (ids[1], "The second viewpoint")]
    page.reload()
    page.get_by_text("Continue a saved reply", exact=True).click()
    restore = page.get_by_label("Saved reply file")
    unrelated = {**json.loads(destination.read_bytes()), "packet": "e" * 32}
    restore.set_input_files({"name": "other.json", "mimeType": "application/json", "buffer": json.dumps(unrelated).encode()})
    page.get_by_text("Choose a saved reply from this photo copy.", exact=False).wait_for()
    assert page.locator("textarea").first.input_value() == ""
    restore.set_input_files(destination)
    page.get_by_text("Restored 2 replies.", exact=True).wait_for()
    assert page.get_by_role("heading", name="Photo 3").is_visible()
    page.get_by_role("button", name="Previous").click()
    page.locator("textarea:visible").fill("New detail from memory")
    restore.set_input_files(destination)
    page.get_by_text("This file has different wording", exact=False).wait_for()
    assert page.locator("textarea:visible").input_value() == "New detail from memory" and not external
    page.reload()
    page.get_by_text("Continue a saved reply", exact=True).click()
    page.get_by_label("I already sent this file", exact=False).check()
    restore.set_input_files(destination)
    page.get_by_text("Earlier replies restored", exact=False).wait_for()
    assert page.locator("textarea[readonly]").count() == 2
    page.locator("textarea:visible").fill("A third viewpoint")
    with page.expect_download() as addition:
        page.get_by_role("button", name="Save private reply").click()
    extra = tmp_path / "addition.json"
    addition.value.save_as(extra)
    assert read_reply(extra.read_bytes())[2] == [(ids[2], "A third viewpoint")]
