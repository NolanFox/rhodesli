"""A stored date belongs to its row. Both timeline renderers must agree on the same print."""

from copy import deepcopy

import pytest

from app import main
from app.fixture_supabase import FixtureClient
from tests.test_archive_contract_people import synthetic_archive


@pytest.fixture
def dated_print(monkeypatch, tmp_path):
    load = main._load_date_labels
    db = FixtureClient(tmp_path)
    client = synthetic_archive(monkeypatch, tmp_path, db)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_load_date_labels", load)
    monkeypatch.setattr(main, "_date_labels_cache", None)
    monkeypatch.setattr(main, "_load_photo_locations", dict)
    docs = [{"photo_id": "b_only", "best_year_estimate": 1936}]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    payload = {"photo_id": "b_only", "best_year_estimate": 1944, "scene_description": "Blue ribbon"}
    db.store.rows("date_labels").append({"photo_id": "b_only", "data": payload})
    yield client, payload, docs
    client.close()


def check_year(client, year, excluded):
    for path in ("/timeline", "/api/timeline/more"):
        for selected, expected in ((year, 1), (excluded, 0)):
            response = client.get(
                "/c/fox-family" + path,
                params={"start": selected, "end": selected, "offset": 0, "context": "off"},
                headers={"HX-Request": "true"} if path.startswith("/api") else {},
            )
            assert response.status_code == 200
            assert response.text.count('href="/c/fox-family/photo/b_only"') == expected


def test_matching_store_label_precedes_search_index(dated_print):
    client, _, _ = dated_print
    check_year(client, 1944, 1936)
    assert "Blue ribbon" in client.get("/c/fox-family/photo/b_only").text


@pytest.mark.parametrize(
    "conflict",
    [
        {"photo_id": "a_only"},
        {"cache_photo_id": "a_only"},
        {"date_estimation": {"photo_id": "a_only"}},
        {"date_estimation": {"cache_photo_id": "a_only"}},
    ],
)
def test_contradictory_owner_discards_whole_payload_and_keeps_local_index(dated_print, conflict):
    client, payload, _ = dated_print
    payload.update(conflict)
    original = deepcopy(payload)
    check_year(client, 1936, 1944)
    for path in ("/photo/b_only", "/api/photo/b_only/ai-sections", "/tools/estimate?photo=b_only"):
        response = client.get("/c/fox-family" + path)
        assert response.status_code == 200
        assert "Blue ribbon" not in response.text and "1944" not in response.text
    assert main._load_date_labels()["b_only"] == original


def test_store_key_alone_suffices_when_index_and_embedded_id_are_absent(dated_print):
    client, payload, docs = dated_print
    docs.clear()
    del payload["photo_id"]
    check_year(client, 1944, 1936)


def test_registered_alias_keeps_current_date_and_one_card(dated_print, monkeypatch):
    from app import supabase_data
    from tests.test_archive_contract_people import SCOPES

    client, payload, docs = dated_print
    alias = "inbox_alias"
    main.load_photo_registry().register_photo(alias, "fixture-b_only.jpg")
    main._photo_id_aliases[alias] = "b_only"
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: list(SCOPES[cid] | {alias}))
    docs.append(dict(docs[0], photo_id=alias, cache_photo_id="b_only"))
    payload.update(photo_id=alias, cache_photo_id="b_only")
    check_year(client, 1944, 1936)


def test_estimate_keeps_only_owned_picker_targets(dated_print):
    from bs4 import BeautifulSoup

    client, _, _ = dated_print
    prefix = "/c/fox-family"
    for path in ("/tools/estimate", "/tools/estimate?photo=b_only"):
        response = client.get(prefix + path)
        assert response.status_code == 200
        page = BeautifulSoup(response.text, "html.parser")
        (choice,) = page.select("main#main-content #estimate-photo-grid a")
        assert choice["href"] == prefix + "/tools/estimate?photo=b_only"
        assert choice["aria-label"] == "Select photo 1 of 1"
        assert not page.select('input[type="file"]')
