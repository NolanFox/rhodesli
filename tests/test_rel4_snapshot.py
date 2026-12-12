"""A projection needs consecutive matching scans when it spans data pages."""

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery


@pytest.mark.parametrize("continuous", [False, True])
@pytest.mark.parametrize("projection", ["labels", "captures"])
def test_read_drift_is_bounded(monkeypatch, tmp_path, continuous, projection):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    rows = client.store.rows("date_labels")
    rows.extend({"photo_id": key, "data": {}} for key in "abcd")
    calls = []
    execute = FixtureQuery.execute

    def move(query):
        calls.append(query._table)
        epoch = len(calls) if continuous else min(2, len(calls))
        for row in rows:
            row["data"] = {"best_year_estimate": 1920 + epoch, "_photo_date": {"date_taken": str(1920 + epoch)}}
        return execute(query.limit(2))

    monkeypatch.setattr(FixtureQuery, "execute", move)
    if projection == "labels":
        result = db.load_date_labels_from_supabase()
        if continuous:
            assert result is None
        else:
            assert result == {k: {"best_year_estimate": 1922} for k in "abcd"}
    elif continuous:
        with pytest.raises(ConnectionError):
            db.load_photo_dates(client)
    else:
        assert db.load_photo_dates(client) == {k: {"date_taken": "1922"} for k in "abcd"}
    assert calls == ["date_labels"] * 9
