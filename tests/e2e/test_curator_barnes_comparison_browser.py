"""Replay the documented false Barnes sibling suggestion on a copy of the prepared practice desk."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

import pytest

from scripts.curator_face_comparisons import comparison
from scripts.curator_genealogy import lookup_person
from scripts.curator_workspace import CuratorWorkspace
from tests.e2e.conftest import _wait_for_server

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

NOTE = (
    "The case note identifies William Sharpe Barnes, father of R. I. Barnes (LOC 2011647956). "
    "Jesse Sharpe Barnes is his brother and has a separate named regimental portrait (LOC 2011648526)."
)


@contextmanager
def launch(album, run, logs):
    # Run the owner's actual launcher, each time with a new port, session, process and access key.
    env = {
        **os.environ,
        "RHODESLI_PROJECT_DIR": str(Path(__file__).resolve().parents[2]),
        "RHODESLI_PROJECT_PYTHON": sys.executable,
    }
    log = logs / f"desk-{run}.log"
    with log.open("w") as handle:
        proc = subprocess.Popen(
            [str(album / "Open Practice Archive.command"), "--no-browser"],
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                content = log.read_text()
                url = re.search(r"http://127\.0\.0\.1:\d+", content)
                key = re.search(r"^Local access key: (\S+)$", content, re.M)
                if url and key:
                    break
                if proc.poll() is not None:
                    pytest.fail("Practice launcher exited before accepting local connections")
                time.sleep(0.1)
            assert url and key
            _wait_for_server(url[0] + "/unlock")
            yield url[0], key[1], proc.pid
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


def test_documented_false_sibling_exclusion_survives_restart(browser, tmp_path):
    if not (home := os.getenv("RHODESLI_BARNES_PRACTICE")):
        pytest.skip("Requires the prepared local two-photograph Barnes teaching archive")
    home = Path(home)
    album = tmp_path / "replay"
    album.mkdir(mode=0o700)
    shutil.copytree(home / "starting-desk", album / "private-desk")
    shutil.copyfile(home / "Open Practice Archive.command", album / "Open Practice Archive.command")
    (album / "Open Practice Archive.command").chmod(0o700)
    desk = CuratorWorkspace(album / "private-desk")
    query = next(i for i in desk.items() if i.primary["asset_ref"] == "LOC-2011647956")
    (region,) = query.regions[1:]
    external, processes = [], []
    for run in (1, 2):
        with (
            launch(album, run, tmp_path) as (url, key, pid),
            browser.new_context(viewport={"width": 390, "height": 844}) as ctx,
        ):
            processes.append(pid)

            def check_origin(route):
                if urlsplit(route.request.url).hostname == "127.0.0.1":
                    route.continue_()
                else:
                    external.append(route.request.url)
                    route.abort()

            ctx.route("**/*", check_origin)
            page = ctx.new_page()
            page.goto(url)
            page.get_by_label("Access key").fill(key)
            page.get_by_role("button", name="Unlock").click()
            page.get_by_role("link", name="Context and sharing").click()
            assert "father of R. I. Barnes" in page.locator("#context").inner_text()
            unknown = page.locator(f'[id="review-{region}"]')
            unknown.get_by_role("link", name="Compare with confirmed faces").click()
            card = page.get_by_role("article")
            if run == 1:
                assert card.count() == 1 and "1.244" in card.inner_text()
                assert card.get_by_role("heading", name="Jesse Sharpe Barnes", exact=True).is_visible()
                assert page.get_by_text("Only one person has a scored reference", exact=False).is_visible()
                with ctx.expect_page() as popup:
                    card.get_by_role("link", name="Open reference photo").click()
                source = popup.value
                source.get_by_role("link", name="Context and sharing").click()
                assert "1901" in source.locator("#context").inner_text()
                source.close()
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=tmp_path / "barnes-original-suggestion.png")
                page.screenshot(path=tmp_path / "barnes-complete-comparison.png", full_page=True)
                card.get_by_label("Evidence for this decision").fill(NOTE)
                card.get_by_label("Reviewer").fill("Practice researcher")
                card.get_by_role("button", name="Rule out for this region").click()
                page.get_by_role("link", name="Visual suggestions (0)").wait_for()
            else:
                page.get_by_role("link", name="Ruled out (1)").click()
                card.get_by_text(NOTE, exact=True).wait_for()
                assert "Practice researcher" in card.inner_text()
                card.get_by_text(NOTE, exact=True).scroll_into_view_if_needed()
                page.screenshot(path=tmp_path / "barnes-persisted-exclusion.png")
                card.get_by_role("button", name="Restore candidate").click()
                page.get_by_role("link", name="Visual suggestions (1)").click()
                card.get_by_text("Comparison history", exact=True).click()
                card.get_by_text(NOTE, exact=True).wait_for()
                assert "Restored by" in card.inner_text()
                page.screenshot(path=tmp_path / "barnes-restored-suggestion.png")
            current = desk.find(query.batch_id, query.photo_id)
            assert current.head(region) is None
            [candidate], scored = comparison(desk, current, region)
            assert scored and candidate.dismissed == (run == 1) and candidate.reference.startswith("gedcom:")
            assert (
                lookup_person(desk.workspace, query.collection_ref, candidate.reference)["name"]
                == "Jesse Sharpe Barnes"
            )
    assert processes[0] != processes[1] and external == []
    untouched = CuratorWorkspace(home / "starting-desk")
    unchanged = untouched.find(query.batch_id, query.photo_id)
    [candidate], _ = comparison(untouched, unchanged, region)
    assert unchanged.head(region) is None and not candidate.dismissed
    receipt = {
        "unique_source_photos": 2,
        "unique_sibling_pairs": 1,
        "processes": 2,
        "external_requests": 0,
        "initial_suggestions": 1,
        "after_exclusion": 0,
        "restored_suggestions": 1,
        "note_after_restart": True,
        "note_after_restore": True,
        "assigned_query_ids": 0,
        "starting_copy_untouched": True,
        "display_name": "Jesse Sharpe Barnes",
        "single_reference_notice": True,
        "desk_distance": candidate.distance,
    }
    (tmp_path / "barnes-browser-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
