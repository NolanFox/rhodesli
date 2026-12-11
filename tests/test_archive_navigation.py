"""Archive navigation with synthetic photos and the actual HTML controls."""

import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from tests.test_archive_contract_people import ARCHIVES, _EmptyDB, synthetic_archive


class Markup(HTMLParser):
    def __init__(self, response):
        super().__init__()
        assert response.status_code == 200
        self.elements = []
        self.feed(response.text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def links(self):
        return [attrs["href"] for tag, attrs in self.elements if tag == "a" and "href" in attrs]


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    return synthetic_archive(monkeypatch, tmp_path, _EmptyDB())


@pytest.mark.parametrize("prefix", [prefix for prefix, _, _ in ARCHIVES])
def test_landing_has_one_focusable_main_before_the_heading(visitor, prefix):
    page = Markup(visitor.get(prefix + "/"))
    mains = [i for i, (tag, _) in enumerate(page.elements) if tag == "main"]
    targets = [i for i, (_, attrs) in enumerate(page.elements) if attrs.get("id") == "main-content"]
    assert len(mains) == 1 and mains == targets
    assert page.elements[mains[0]][1]["tabindex"] == "-1"
    assert mains[0] < next(i for i, (tag, _) in enumerate(page.elements) if tag == "h1")
    assert all(i < mains[0] for i, (tag, _) in enumerate(page.elements) if tag == "nav")


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("path", ["/tools", "/tools/search"])
def test_tools_header_opens_the_selected_archive(visitor, prefix, own, foreign, path):
    links = Markup(visitor.get(prefix + path)).links()
    dest = prefix if own == "b" else ""
    for section in ("/photos", "/collections", "/people", "/timeline"):
        assert {link for link in links if link.endswith(section)} == {dest + section}
    grid = visitor.get(next(link for link in links if link.endswith("/photos")))
    assert grid.status_code == 200
    assert f"fixture-{own}_only" in grid.text and f"fixture-{foreign}_only" not in grid.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_all_grid_controls_keep_other_filters_and_only_show_local_results(visitor, monkeypatch, prefix, own, foreign):
    from app import main

    query = "studio + café & 'print'"
    docs = [
        dict(photo_id=f"{key}_only", estimated_decade=1950, controlled_tags=["portrait"], searchable_text=query)
        for key in (own, foreign)
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    # Both archives must match the decade. A 1908 label from the shared fixture
    # would otherwise remove B before we could check the controls or isolation.
    labels = {"a_only": {"best_year_estimate": 1956}, "b_only": {"best_year_estimate": 1958}}
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)
    params = dict(
        search_q=query,
        filter_collection=f"Collection {own}_only",
        media_filter="front_only",
        sort_by="oldest",
        tag="portrait",
        decade="1950",
    )
    path = (prefix if own == "b" else "") + "/photos"
    page = Markup(visitor.get(prefix + "/photos", params=params))
    changes = dict(search_q="café & 'print'", filter_collection="", media_filter="all", sort_by="newest")
    controls = [a for tag, a in page.elements if tag in ("input", "select") and a.get("name") in changes]
    assert sorted(a["name"] for a in controls) == sorted(changes)
    for attrs in controls:
        field = attrs["name"]
        assert attrs["aria-label"]
        handler = attrs["onkeydown" if field == "search_q" else "onchange"]
        if field == "search_q":
            assert "Enter" in handler and "!event.isComposing" in handler
        base = re.search(r"location\.href='([^']+)'\s*\+\s*encodeURIComponent\(this.value\)", handler)[1]
        url = base + quote(changes[field], safe="")
        assert urlsplit(url).path == path
        assert parse_qs(urlsplit(url).query, keep_blank_values=True) == {
            key: [value] for key, value in {**params, field: changes[field]}.items()
        }
        result = visitor.get(url)
        assert result.status_code == 200
        assert f"fixture-{own}_only" in result.text and f"fixture-{foreign}_only" not in result.text

    # The All decade pill and selected tag must each clear just their own field.
    pills = [urlsplit(url) for url in page.links() if urlsplit(url).path == path and "?" in url]
    for removed in ("decade", "tag"):
        expected = {key: [value] for key, value in params.items() if key != removed}
        assert any(parse_qs(pill.query) == expected for pill in pills)


@pytest.mark.parametrize("path", ["/photos", "/api/photos/more"])
def test_current_local_label_overrides_stale_index_decade(visitor, monkeypatch, path):
    from app import main

    # Keep the original labels (A 1956, B 1908) with both indexed as 1950s.
    docs = [
        dict(photo_id=pid, estimated_decade=1950, controlled_tags=["portrait"], searchable_text="studio")
        for pid in ("a_only", "b_only")
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    url = "/c/fox-family" + path
    params = dict(page=1, search_q="studio", tag="portrait", media_filter="front_only", sort_by="oldest")
    current = visitor.get(url, params={**params, "decade": 1900})
    assert current.status_code == 200
    assert "fixture-b_only" in current.text and "1908" in current.text and "fixture-a_only" not in current.text
    if path == "/photos":
        assert "1900s (1)" in current.text and "1950s (" not in current.text
    stale = visitor.get(url, params={**params, "decade": 1950})
    assert stale.status_code == 200
    assert "fixture-b_only" not in stale.text and "fixture-a_only" not in stale.text


def test_empty_filtered_grid_can_recover_in_the_same_archive(visitor):
    prefix, own, foreign = ARCHIVES[-1]
    path = prefix + "/photos"
    empty = visitor.get(path, params={"filter_collection": "absent"})
    assert "No photos match your filters" in empty.text
    link = re.search(r'<a[^>]*href="([^"]+)"[^>]*>\s*Clear filters\s*</a>', empty.text)[1]
    assert link == path
    grid = visitor.get(link)
    assert grid.status_code == 200
    assert f"fixture-{own}_only" in grid.text and f"fixture-{foreign}_only" not in grid.text


def test_paging_keeps_a_literal_all_search_and_collection(visitor, monkeypatch):
    from app import main, supabase_data
    from tests.test_archive_contract_people import B

    prefix, _, _ = ARCHIVES[-1]
    keys = [f"sample_{i:02}" for i in range(49)]
    for key in keys:
        filename = key + ".jpg"
        main.load_photo_registry().register_photo(key, filename, collection="all")
        main._photo_cache[key] = dict(photo_id=key, filename=filename, faces=[], collection="all")
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: keys if cid == B["id"] else [])
    monkeypatch.setattr(main, "_load_search_index", lambda: [dict(photo_id=k, searchable_text="hall") for k in keys])
    params = dict(search_q="all", filter_collection="all", media_filter="front_only", sort_by="filename_az")
    page = Markup(visitor.get(prefix + "/photos", params=params))
    seen = []
    for number in (2, 3):
        seen.extend(url for url in page.links() if "/photo/" in url)
        (url,) = [a["hx-get"] for _, a in page.elements if a.get("id") == "photos-lazy-sentinel"]
        assert urlsplit(url).path == prefix + "/api/photos/more"
        assert parse_qs(urlsplit(url).query) == {"page": [str(number)], **{k: [v] for k, v in params.items()}}
        page = Markup(visitor.get(url, headers={"HX-Request": "true"}))
    seen.extend(url for url in page.links() if "/photo/" in url)
    assert seen == [f"{prefix}/photo/{key}" for key in keys]
