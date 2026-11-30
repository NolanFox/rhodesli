"""E2E test fixtures: starts a real FastHTML server for Playwright to test against."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests


def _find_free_port() -> int:
    """Find an available TCP port on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(url: str, timeout: float = 30) -> None:
    """Poll a URL until it responds or timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            r = requests.get(url, timeout=2)
            if r.status_code < 500:
                return
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(0.3)
    raise TimeoutError(f"Server at {url} did not start within {timeout}s")


@pytest.fixture(scope="session")
def browser_archive_data(tmp_path_factory):
    """Give each browser worker its own writable snapshot of archive metadata."""
    source = Path(__file__).resolve().parents[2] / "data"
    destination = tmp_path_factory.mktemp("browser-archive") / "data"
    destination.mkdir()
    for name in (
        "ancestry_links.json",
        "birth_year_estimates.json",
        "date_labels.json",
        "embeddings.npy",
        "gedcom_matches.json",
        "identities.json",
        "location_dictionary.json",
        "photo_index.json",
        "photo_locations.json",
        "photo_search_index.json",
        "relationships.json",
        "rhodes_context_events.json",
        "surname_variants.json",
    ):
        shutil.copy2(source / name, destination / name)
    return destination


@pytest.fixture(scope="session")
def app_server(browser_archive_data):
    """Start the FastHTML app on a random port, yield its base URL, then tear down.

    The server runs as a subprocess with auth disabled so that all routes
    are accessible without mocking Supabase.
    """
    port = _find_free_port()
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

    env = {
        **os.environ,
        "PORT": str(port),
        "HOST": "127.0.0.1",
        "DEBUG": "false",  # no reload in tests
        "PROCESSING_ENABLED": "false",
        "RHODESLI_ARCHIVE_UPLOADS_PAUSED": "false",
        "PYTHONUNBUFFERED": "1",
        # Auth disabled — no Supabase env vars set, so is_auth_enabled() returns False
        "STORAGE_MODE": "local",
        "DATA_DIR": str(browser_archive_data),
        "DATA_SOURCE": "json",
        "RHODESLI_SKIP_DOTENV": "1",
        "NO_ALBUMENTATIONS_UPDATE": "1",
    }
    for name in ("RAILWAY_ENVIRONMENT", "STORAGE_DIR", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        env.pop(name, None)

    base_url = f"http://127.0.0.1:{port}"
    server_log = browser_archive_data.parent / "server.log"
    with server_log.open("w") as output:
        proc = subprocess.Popen(
            [sys.executable, "app/main.py"], cwd=project_root, env=env, stdout=output, stderr=output
        )
        try:
            _wait_for_server(base_url, timeout=30)
            yield base_url
        except TimeoutError as exc:
            raise RuntimeError(f"App server failed to start on port {port}. See {server_log}.") from exc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


@pytest.fixture(scope="session")
def browser_context_args():
    """Override default Playwright browser context args."""
    return {
        "viewport": {"width": 1280, "height": 720},
        "ignore_https_errors": True,
    }


@pytest.fixture(autouse=True)
def _block_heavy_resources(page):
    """Block images, fonts, and external CDN scripts to prevent TCP pool exhaustion.

    The single-threaded uvicorn server can't handle 124 concurrent image requests
    per page load across 19 tests. We block heavy resources so tests focus on
    DOM structure and interactivity, not asset loading.
    """
    page.route(
        "**/*.{jpg,jpeg,png,gif,webp,svg,woff,woff2,ttf,eot}",
        lambda route: route.abort(),
    )
    # Keep only the scripts needed for HTMX + hyperscript interactivity.
    def _route_external(route):
        url = route.request.url
        if "cdn.jsdelivr.net/npm/htmx.org" in url or "unpkg.com/hyperscript.org" in url:
            route.continue_()
            return
        route.abort()

    page.route("https://cdn.tailwindcss.com/**", lambda route: route.abort())
    page.route("https://fonts.googleapis.com/**", lambda route: route.abort())
    page.route("https://fonts.gstatic.com/**", lambda route: route.abort())
    page.route("https://cdn.jsdelivr.net/**", _route_external)
    page.route("https://unpkg.com/**", _route_external)
    yield
