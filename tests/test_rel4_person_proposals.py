"""A new batch suggestion must stay separate from a reviewed date, including on retry."""
from copy import deepcopy

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery
from scripts.batch_gemini_for_person import _save_date_estimate


@pytest.mark.parametrize("during_update", [False, True])
def test_batch_proposes_instead_of_replacing_a_review(tmp_path, monkeypatch, during_update):
    client = FixtureClient(tmp_path)
    capture = {"date_taken": "1925", "date_taken_source": "human"}
    reviewed = {"best_year_estimate": 1927, "source": "human", "_photo_date": capture}
    original = {"photo_id": "print", "best_year_estimate": 1927, "data": deepcopy(reviewed)}
    client.store.rows("date_labels").append(original)
    if during_update:
        original["data"].pop("source")
        execute = FixtureQuery.execute

        def review(query):
            if query._op == "update" and "source" not in original["data"]:
                original.update(data=deepcopy(reviewed), updated_at="2025-05-01T00:00:00+00:00")
            return execute(query)

        monkeypatch.setattr(FixtureQuery, "execute", review)

    result = _save_date_estimate(client, "print", {
        "best_year_estimate": 1932, "source": "model", "human_date_correction": 1932,
    })
    saved, = client.store.rows("date_labels")
    assert saved["best_year_estimate"] == 1927
    assert saved["data"] == {**reviewed, "model_date_proposal": {"best_year_estimate": 1932, "source": "model"}}
    assert result == {k: v for k, v in saved["data"].items() if k != "_photo_date"}
