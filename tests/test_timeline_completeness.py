"""Full and lazy timelines place each dated print once, independent of search coverage."""

import re

import pytest

from tests.test_timeline_community_scope import COMMUNITIES, timeline_data


@pytest.fixture
def prints(monkeypatch, timeline_data):
    docs, cache = timeline_data
    members = {doc["photo_id"] for doc in docs}
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", COMMUNITIES.get)
    monkeypatch.setattr("app.main._get_community_photo_ids", lambda community: members)
    return docs, cache, members


@pytest.mark.parametrize("path", ["/timeline", "/api/timeline/more"])
def test_timeline_joins_before_filtering_by_year(client, prints, path):
    from app import main

    docs, cache, members = prints
    indexed, alias = docs
    key = indexed["photo_id"]
    other = alias["cache_photo_id"]
    cache[other].update(date_taken="May 1911", date_taken_source="human")
    alternate = f"inbox_{key}"
    main.load_photo_registry().register_photo(alternate, cache[key]["filename"])
    members.add(alternate)
    main._photo_id_aliases[alternate] = key
    docs[:] = [dict(indexed, photo_id=alternate, cache_photo_id=key, best_year_estimate=1902), indexed, dict(indexed)]

    def render(**filters):
        response = client.get(path, params={"offset": 0, "context": "off", **filters})
        assert response.status_code == 200
        return response.text

    page = render()
    assert page.count(f'href="/photo/{key}"') == 1
    assert page.count(f'href="/photo/{other}"') == 1
    assert "May 1911" in page and str(indexed["best_year_estimate"]) in page
    assert f'href="/photo/{key}"' not in render(start=1902, end=1902)
    assert f'href="/photo/{other}"' in render(start=1911, end=1911, collection=cache[other]["collection"])


def test_timeline_without_search_rows_keeps_range_and_labels(client, prints, monkeypatch):
    docs, cache, _ = prints
    key = docs[0]["photo_id"]
    cache[docs[1]["cache_photo_id"]]["exif_datetime"] = "2020-03-02 12:00:00"
    docs.clear()
    estimate = {"best_year_estimate": 1914, "probable_range": [1910, 1919]}
    monkeypatch.setattr("app.main._load_date_labels", lambda: {key: {"date_estimation": estimate}})

    response = client.get("/timeline?context=off")
    assert response.status_code == 200
    page = response.text
    assert page.count('data-testid="timeline-photo-card"') == 1
    assert "1910–1919" in page
    assert 'data-testid="confidence-bar"' not in page
    labels = re.findall(r"<label\b[^>]*>(.*?)</label>", page, re.S)
    for caption, control in (("Person", "person-filter"), ("Collection", "collection-filter")):
        assert any(caption in label and f'data-testid="{control}"' in label for label in labels)
