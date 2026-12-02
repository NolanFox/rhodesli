"""An operator starts at most one source-bound offline detector per private desk."""

import subprocess
import sys
from urllib.parse import urlencode

import pytest

from tests.test_private_curator import HEADERS, import_scans, scan, session  # noqa: F401


class Child:
    """A real sleeping subprocess inherits the real reservation just like the detector."""

    def __init__(self, monkeypatch):
        from scripts import curator_hint_jobs as jobs

        self.argv = []
        self.processes = []

        def launch(args, **options):
            self.argv.append(args)
            proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **options)
            self.processes.append(proc)
            return proc

        monkeypatch.setattr(jobs, "_launch", launch)
        monkeypatch.setattr(jobs, "detector_installed", lambda: True)

    def finish(self):
        for proc in self.processes:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


@pytest.fixture
def child(monkeypatch):
    child = Child(monkeypatch)
    try:
        yield child
    finally:
        child.finish()


def routes(item, csrf):
    ref = {"b": item.batch_id, "p": item.photo_id, "asset": item.primary["asset_ref"]}
    return "/regions?" + urlencode(ref), {
        **ref,
        "csrf": csrf,
        "digest": item.primary["sha256"],
        "action": "prepare_hints",
    }


def test_duplicate_click_and_desk_restart_observe_live_job(session, child):
    from scripts import curator_hint_jobs as jobs
    from scripts.curator_workspace import CuratorWorkspace

    client, desk, csrf = session
    assert import_scans(session, [("first.png", scan("red")), ("second.png", scan("blue"))]).status_code == 303
    first, second = desk.items()
    url, form = routes(first, csrf)
    other_url, other_form = routes(second, csrf)
    assert 'value="prepare_hints"' in client.get(url).text
    for attempt in (form, form, other_form):
        assert client.post("/regions", data=attempt, headers=HEADERS, follow_redirects=False).status_code == 303
    assert len(child.argv) == 1
    assert child.argv[0][:3] == [sys.executable, "-m", "scripts.curator_region_hints"]
    assert child.argv[0][child.argv[0].index("--expected-sha256") + 1] == first.primary["sha256"]
    from bs4 import BeautifulSoup

    running = BeautifulSoup(client.get(url).text, "html.parser")
    assert "Preparing rectangles on this Mac" in running.get_text()
    refresh = running.find("a", string="Check progress")["href"]
    refresh_again = BeautifulSoup(client.get(refresh).text, "html.parser").find("a", string="Check progress")["href"]
    assert refresh.split("#", 1)[0] != refresh_again.split("#", 1)[0]
    assert "Another scan is being processed" in client.get(other_url).text
    reopened = CuratorWorkspace(desk.workspace).find(first.batch_id, first.photo_id)
    assert jobs.status(reopened, reopened.primary) == "running"
    child.finish()
    assert jobs.status(reopened, reopened.primary) == "ended"
    assert "Retry face detection" in client.get(url).text
    assert client.post("/regions", data=form, headers=HEADERS).status_code == 200
    assert len(child.argv) == 2


def test_offline_installation_source_bound_and_already_prepared(session, child, monkeypatch):
    from scripts import curator_hint_jobs as jobs
    from scripts.curator_region_hints import _db

    client, desk, csrf = session
    assert import_scans(session, [("scan.png", scan("red"))]).status_code == 303
    (item,) = desk.items()
    url, form = routes(item, csrf)
    assert client.post("/regions", data=form).status_code == 403
    assert client.post("/regions", data={**form, "csrf": ""}, headers=HEADERS).status_code == 403
    assert client.post("/regions", data={**form, "digest": "0" * 64}, headers=HEADERS).status_code == 400
    monkeypatch.setattr(jobs, "detector_installed", lambda: False)
    assert 'value="prepare_hints"' not in client.get(url).text
    assert client.post("/regions", data=form, headers=HEADERS).status_code == 400
    monkeypatch.setattr(jobs, "detector_installed", lambda: True)
    with _db(item, write=True) as db:
        db.execute("INSERT INTO run VALUES (?,?,?,?,?)", (item.photo_id, item.primary["sha256"], 32, 24, "model"))
    assert client.post("/regions", data=form, headers=HEADERS).status_code == 200
    assert 'value="prepare_hints"' not in client.get(url).text
    assert len(child.argv) == 0
