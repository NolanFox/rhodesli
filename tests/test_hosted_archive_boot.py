"""An existing archive serves without automatic repair or backup rotation during restart."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest


def test_containment_start_only_verifies_an_existing_volume(monkeypatch, tmp_path):
    from scripts import init_railway_volume as boot

    root = tmp_path / "existing"
    monkeypatch.setattr(boot, "VOLUME_DATA_DIR", str(root))
    monkeypatch.setattr(boot, "MARKER_DIR", str(root))
    init, backup = Mock(), Mock()
    monkeypatch.setattr(boot, "init_volume", init)
    monkeypatch.setattr(boot, "_run_r2_backup", backup)
    assert not boot.start_volume(existing_only=True) and not root.exists()
    root.mkdir()
    for name in [".initialized", *boot.REQUIRED_DATA_FILES]:
        (root / name).write_bytes(b"existing")
    manifest = {p.name:(p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    assert boot.start_volume(existing_only=True)
    assert manifest == {p.name:(p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    init.assert_not_called()
    backup.assert_not_called()
    assert "--preserve-hosted" in (Path(__file__).resolve().parents[1] / "Dockerfile").read_text().split("CMD ")[-1]


@pytest.mark.parametrize("host_marker", ["STORAGE_DIR", "RAILWAY_PROJECT_ID", "RAILWAY_ENVIRONMENT"])
def test_hosted_lifespan_has_no_startup_or_shutdown_side_effects(monkeypatch, host_marker):
    from app import main

    monkeypatch.setenv(host_marker, "synthetic-host")
    start, stop = AsyncMock(), AsyncMock()
    monkeypatch.setattr(main, "startup_event", start)
    monkeypatch.setattr(main, "shutdown_event", stop)

    async def restart():
        async with main.lifespan(main.app):
            pass

    asyncio.run(restart())
    start.assert_not_awaited()
    stop.assert_not_awaited()
