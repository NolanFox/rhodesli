"""A registry-wide metadata save carries only the date fields edited since load."""

import pytest

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient
from core.photo_registry import PhotoRegistry


@pytest.mark.parametrize("change_clock", [False, True])
def test_keep_newer_capture_when_editing_another_field(tmp_path, monkeypatch, change_clock):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    main._invalidate_all_caches()
    try:
        photo = dict(photo_id="p", path="p.jpg", collection="Old")
        db.shadow_write_photo({**photo, "date_taken": "1904", "date_taken_source": "human"}, strict=True)
        editing = PhotoRegistry.load_from_postgres()
        assert editing.get_metadata("p")["date_taken"] == "1904"
        capture = {"date_taken": "June 1924", "date_taken_source": "human"}
        db.shadow_write_photo({**photo, **capture}, strict=True)
        editing._photos["p"]["collection"] = "Renamed"
        if change_clock:
            capture["exif_datetime"] = "2011-04-25 13:41:00"
            editing._photos["p"]["exif_datetime"] = capture["exif_datetime"]
        main.save_photo_registry(editing)
        assert db.load_photo_dates(client)["p"] == capture
        current = main.load_photo_registry()
        assert current.get_metadata("p")["date_taken"] == "June 1924"
        assert current._photos["p"]["collection"] == "Renamed"
        current._photos["p"]["date_taken"] = "June 1925"
        main.save_photo_registry(current)
        assert db.load_photo_dates(client)["p"]["date_taken"] == "June 1925"
    finally:
        main._invalidate_all_caches()
