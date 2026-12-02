"""A mistaken merge can be undone from the person page and survives an app restart."""

import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import requests
from playwright.sync_api import expect

from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState
from tests.e2e.conftest import _find_free_port, _wait_for_server

pytestmark = [pytest.mark.e2e, pytest.mark.slow]
ROOT = Path(__file__).resolve().parents[2]
HTMX = "https://cdn.jsdelivr.net/npm/htmx.org@2.0.7/dist/htmx.js"


@contextmanager
def server(workspace, *, members=()):
    """Start a fresh interpreter with only the generated registry, photos and logs."""
    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"
    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(ROOT),
        "DATA_DIR": str(workspace / "data"),
        "PHOTOS_DIR": str(workspace / "photos"),
        "DATA_SOURCE": "json",
        "STORAGE_MODE": "local",
        "RHODESLI_SKIP_DOTENV": "1",
        "PROCESSING_ENABLED": "false",
        "NO_ALBUMENTATIONS_UPDATE": "1",
        "SITE_URL": url,
    }
    (workspace / "app" / "static").mkdir(parents=True, exist_ok=True)
    start = """
import sys
from pathlib import Path
import uvicorn
from app import main
main.logs_path = Path.cwd() / "logs"
main.static_path = Path.cwd() / "app" / "static"
if sys.argv[2:]:
    # The generated focus queue has explicit fixture membership and no database.
    main._get_community_identity_ids = lambda community: set(sys.argv[2:])
uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]), lifespan="off")
"""
    with (workspace / "server.log").open("a") as log:
        process = subprocess.Popen(
            [sys.executable, "-c", start, str(port), *members], cwd=workspace, env=env, stdout=log, stderr=log
        )
        try:
            _wait_for_server(url + "/robots.txt")
            yield url, process.pid
        finally:
            process.terminate()
            process.wait(timeout=8)


def install_browser_assets(page):
    """Allow localhost and the exact HTMX distribution used by FastHTML."""
    local = os.environ.get("RHODESLI_TEST_HTMX")
    if local:
        js = Path(local).read_bytes()
    else:
        response = requests.get(HTMX, timeout=15)
        response.raise_for_status()
        js = response.content
    assert hashlib.sha256(js).hexdigest() == "3a46c92f8cfde6fbd1db4852f094b304188e52c8069a4f2f7a37f49108ab1775"

    def route(request):
        url = request.request.url
        if url == HTMX:
            request.fulfill(body=js, content_type="text/javascript")
        elif urlsplit(url).hostname == "127.0.0.1":
            request.continue_()
        else:
            request.abort()

    page.route("**/*", route)


def click_merge(page, source_id, source_name):
    query = page.get_by_placeholder("Search to merge...")
    query.fill("")
    with page.expect_response(lambda r: "/search" in r.url and r.request.headers.get("hx-request") == "true") as search:
        query.press_sequentially(source_name)
    assert search.value.status == 200, search.value.url
    result = page.locator(f"#search-result-{source_id}")
    result.get_by_role("button", name="Merge", exact=True).click()
    page.get_by_test_id("confirm-merge-btn").click()
    page.locator("#confirm-modal-yes").click()
    if source_name == "Practice Sibling":
        conflict = page.locator("form").filter(has=page.get_by_role("radio", name=source_name, exact=False))
        conflict.get_by_role("radio", name=source_name, exact=False).check()
        conflict.get_by_role("button", name="Merge", exact=True).click()
    return query, result


@pytest.mark.parametrize("source_name", ["Unidentified Person 842", "Practice Sibling"])
def test_wrong_merge_undo_and_restart(page, tmp_path, source_name):
    ids = IdentityRegistry(sync_history=False)
    target = ids.create_identity(["fixture-a"], "test", name="Practice Anchor", state=IdentityState.CONFIRMED)
    source = ids.create_identity(["fixture-b"], "test", name=source_name, candidate_ids=["fixture-c"])
    data = tmp_path / "data"
    data.mkdir()
    path = data / "identities.json"
    ids.save(path)
    photos = PhotoRegistry()
    for face in ("fixture-a", "fixture-b", "fixture-c"):
        photos.register_face("photo-" + face, face + ".jpg", face)
    photos.save(data / "photo_index.json")

    def owner_sets():
        people = IdentityRegistry.load(path, sync_history=False)
        return {
            key: (people.get_anchor_face_ids(key), people.get_candidate_face_ids(key))
            for key in (target, source)
            if not people.get_identity(key).get("merged_into")
        }

    prior = owner_sets()
    install_browser_assets(page)
    with server(tmp_path) as (url, pid):
        page.goto(f"{url}/person/{target}", wait_until="domcontentloaded")
        query, result = click_merge(page, source, source_name)
        undo = page.get_by_role("button", name="Undo", exact=True)
        expect(undo).to_be_visible()
        merged = IdentityRegistry.load(path, sync_history=False).get_identity(target)
        assert merged["merge_history"][-1]["merge_event_id"] in undo.get_attribute("hx-post")
        if source_name == "Practice Sibling":
            assert merged["name"] == source_name
        assert owner_sets() == {target: (["fixture-a", "fixture-b"], ["fixture-c"])}
        with page.expect_response(lambda r: "/undo-merge" in r.url and r.request.method == "POST") as undone:
            undo.click()
        assert undone.value.status == 200
        expect(page.get_by_text("Merge undone.", exact=False)).to_be_visible()
        expect(result.get_by_role("button", name="Merge", exact=True)).to_be_visible()
        assert query.input_value() == source_name
        assert owner_sets() == prior

    with server(tmp_path) as (url, restarted_pid):
        assert pid != restarted_pid
        for key, count in ((target, 1), (source, 2)):
            response = page.goto(f"{url}/person/{key}", wait_until="domcontentloaded")
            assert response.status == 200
            assert urlsplit(page.url).path == f"/person/{key}"
            expect(page.get_by_text(f"Appears in {count} photo", exact=False).first).to_be_visible()
        assert owner_sets() == prior
        restored = IdentityRegistry.load(path, sync_history=False)
        assert restored.get_identity(target)["name"] == "Practice Anchor"
        assert restored.get_identity(source)["name"] == source_name
        history = restored.get_history(target)
        assert [event["action"] for event in history][-2:] == ["merge", "undo_merge"]


def test_old_undo_button_warns_and_preserves_newer_merge(page, tmp_path):
    people = IdentityRegistry(sync_history=False)
    target = people.create_identity(["one"], "test", name="Practice Anchor", state=IdentityState.CONFIRMED)
    names = ["Unidentified Person 121", "Unidentified Person 122"]
    sources = [people.create_identity([name[-3:]], "test", name=name) for name in names]
    path = tmp_path / "data" / "identities.json"
    people.save(path)
    install_browser_assets(page)
    with server(tmp_path) as (url, _):
        page.goto(f"{url}/person/{target}", wait_until="domcontentloaded")
        for key, name in zip(sources, names):
            click_merge(page, key, name)
            expect(page.locator(f"#search-result-{key}")).to_contain_text("Merged")
            if key == sources[0]:
                page.get_by_role("button", name="Review last merge").click()
                expect(page.locator("#merge-undo-result")).to_contain_text(name)
        undo_buttons = page.get_by_role("button", name="Undo", exact=True)
        expect(undo_buttons).to_have_count(2)
        before = path.read_bytes()
        panel = page.locator("#merge-undo-review")
        panel.get_by_role("button", name="Undo this merge").click()
        with page.expect_response(lambda r: "/undo-merge?" in r.url) as stale_panel:
            page.locator("#confirm-modal-yes").click()
        assert stale_panel.value.status == 409
        expect(panel).to_contain_text("A different merge is now the latest one.")
        panel.get_by_role("button", name="Review last merge").click()
        expect(panel).to_contain_text(names[1])
        assert path.read_bytes() == before
        with page.expect_response(lambda r: "/undo-merge?" in r.url) as stale:
            undo_buttons.first.click()
        assert stale.value.status == 409
        expect(page.get_by_text("A different merge is now the latest one.", exact=False)).to_be_visible()
        assert path.read_bytes() == before
        undo_buttons.click()
        expect(page.get_by_text("Merge undone.", exact=False)).to_be_visible()
        reloaded = IdentityRegistry.load(path, sync_history=False)
        assert reloaded.get_identity(sources[0])["merged_into"] == target
        assert not reloaded.get_identity(sources[1]).get("merged_into")


@pytest.mark.parametrize("later_merge", [False, True])
def test_skipped_keyboard_undo_is_bound_to_the_accepted_pair(page, tmp_path, later_merge):
    people = IdentityRegistry(sync_history=False)
    target_name = "Practice Anchor" if later_merge else "Unidentified Person 321"
    first_name = "Unidentified Person 121" if later_merge else "Practice Reader"
    target = people.create_identity(["one"], "test", name=target_name)
    first = people.create_identity(["two"], "test", name=first_name, state=IdentityState.SKIPPED)
    second = people.create_identity(["three"], "test", name="Unidentified Person 122")
    path = tmp_path / "data" / "identities.json"
    people.save(path)
    proposal = {"source_identity_id": first, "target_identity_id": target, "target_identity_name": target_name,
                "distance": 0.5}
    (path.parent / "proposals.json").write_text(json.dumps({"proposals": [proposal]}))
    install_browser_assets(page)
    with server(tmp_path, members=(target, first, second)) as (url, _):
        page.goto(f"{url}/?section=skipped&view=focus&current={first}", wait_until="domcontentloaded")
        with page.expect_response(lambda r: "/merge/" in r.url) as merged:
            page.get_by_role("button", name="Same Person", exact=False).first.click()
        receipt = json.loads(merged.value.headers["hx-trigger"])["skippedPersonMerged"]
        survivor = target if later_merge else first
        assert receipt["undoUrl"].startswith(f"/api/identity/{survivor}/undo-merge?merge_event_id=")
        assert receipt["returnUrl"].endswith(f"current={first}")
        page.wait_for_function("window._undoStack.length === 1")
        if not later_merge:
            with page.expect_response(lambda r: "/undo-merge?" in r.url) as reversed_direction:
                page.keyboard.press("z")
            assert reversed_direction.value.status == 200
            expect(page.get_by_role("button", name="Same Person", exact=False).first).to_be_visible()
            restored = IdentityRegistry.load(path, sync_history=False)
            assert all(not restored.get_identity(key).get("merged_into") for key in (target, first))
            return
        assert page.evaluate("async url => (await fetch(url, {method: 'POST'})).ok",
                             f"{url}/api/identity/{target}/merge/{second}")
        with page.expect_response(lambda r: "/undo-merge?" in r.url) as stale:
            page.keyboard.press("z")
        assert stale.value.status == 409 and stale.value.url.endswith(receipt["undoUrl"])
        warning = page.get_by_role("alert").filter(has_text="Could not verify this undo")
        expect(warning.get_by_role("link", name="Review last merge")).to_have_attribute("href", receipt["reviewUrl"])
        restored = IdentityRegistry.load(path, sync_history=False)
        assert all(restored.get_identity(key)["merged_into"] == target for key in (first, second))
