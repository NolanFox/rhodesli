"""Browser fixture for intake, validation, and persistent pending previews."""

import base64
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from itsdangerous import TimestampSigner
from PIL import Image

from tests.e2e.conftest import _find_free_port, _wait_for_server

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

_FIXTURE_ADMIN = "admin@example.test"
_SECRET = "archive-browser-fixture"


@pytest.fixture
def archive_browser_server(tmp_path):
    port = _find_free_port()
    repo = Path(__file__).resolve().parents[2]
    env = {
        **os.environ,
        "SESSION_SECRET": _SECRET,
        "ADMIN_EMAILS": _FIXTURE_ADMIN,
        "DATA_DIR": str(tmp_path),
        "DATA_SOURCE": "json",
        "STORAGE_MODE": "local",
        "PROCESSING_ENABLED": "false",
        "RHODESLI_ARCHIVE_UPLOADS_PAUSED": "false",
        "RHODESLI_SKIP_DOTENV": "1",
    }
    for name in ("STORAGE_DIR", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        env.pop(name, None)
    code = (
        "from app import main; import uvicorn; "
        "main.is_auth_enabled = lambda: True; "
        f"uvicorn.run(main.app, host='127.0.0.1', port={port}, lifespan='off')"
    )
    log = tmp_path / "browser-server.log"
    with log.open("w") as output:
        process = subprocess.Popen([sys.executable, "-c", code], env=env, cwd=repo, stdout=output, stderr=output)
        url = f"http://127.0.0.1:{port}"
        try:
            _wait_for_server(f"{url}/login")
            yield url
        finally:
            process.terminate()
            process.wait(timeout=10)


@pytest.mark.parametrize("width", (390, 1280))
def test_stage_and_preview_after_refresh(page, archive_browser_server, width):
    url = archive_browser_server
    page.route("**/admin/staging-preview/**", lambda route: route.continue_())
    page.set_viewport_size({"width": width, "height": 900})
    assert page.request.get(f"{url}/upload").status == 401
    session = {"auth": {"id": "fixture-admin", "email": _FIXTURE_ADMIN}}
    cookie = TimestampSigner(_SECRET).sign(base64.b64encode(json.dumps(session).encode())).decode()
    page.context.add_cookies([{"name": "session_", "value": cookie, "url": url}])
    page.goto(f"{url}/upload", wait_until="domcontentloaded")
    file_input = page.locator("#upload-file-input")
    file_input.set_input_files({"name": "broken.png", "mimeType": "image/png", "buffer": b"not an image"})
    submit = page.locator("#upload-submit-btn")
    submit.click()
    status = page.locator("#upload-status")
    status.get_by_text("The image could not be decoded.").wait_for()
    assert submit.is_visible()
    assert page.get_by_text("broken.png").is_visible()
    page.get_by_role("button", name="Remove broken.png").click()

    content = io.BytesIO()
    with Image.new("RGB", (150, 100), "steelblue") as image:
        image.save(content, format="PNG")
    file_input.set_input_files({"name": "synthetic.png", "mimeType": "image/png", "buffer": content.getvalue()})
    page.locator("#upload-collection").fill("Synthetic collection")
    page.locator("#upload-source").fill("Synthetic source")
    submit.click()
    status.get_by_text("1 photo staged").wait_for()
    status.get_by_role("link", name="View in Pending Uploads").click()
    page.wait_for_url("**/admin/pending")
    page.reload(wait_until="domcontentloaded")
    page.get_by_text("Synthetic collection").first.wait_for()
    assert page.get_by_label("Publication receipt").is_visible()
    staged = page.locator("img[src*='staging-preview']").first
    staged.scroll_into_view_if_needed()
    response = page.request.get(url + staged.get_attribute("src"))
    assert response.ok
    with Image.open(io.BytesIO(response.body())) as image:
        image.load()
        assert image.size == (150, 100)
    assert staged.evaluate("async img => { await img.decode(); return img.naturalWidth; }") == 150
