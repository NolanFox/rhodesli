"""Follow the analysis refresh control from each photo viewer."""

import pytest

from tests.test_archive_contract_people import ARCHIVES, visitor  # noqa: F401
from tests.test_archive_navigation import Markup


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("suffix", ["", "/partial"])
def test_analysis_refresh_stays_in_photo_archive(visitor, monkeypatch, prefix, own, foreign, suffix):
    from app import main

    locations = {f"{key}_only": {"location_name": f"location-{key}"} for key in (own, foreign)}
    monkeypatch.setattr(main, "_load_photo_locations", lambda: locations)
    monkeypatch.setattr(main, "_load_annotations", lambda: {"annotations": {}})
    pid = f"{own}_only"
    hx = {"HX-Request": "true"}
    page = Markup(visitor.get(f"{prefix}/photo/{pid}{suffix}", headers=hx if suffix else {}))
    urls = [attrs["hx-get"] for _, attrs in page.elements if attrs.get("hx-trigger") == "refreshAnalysis from:body"]
    dest = prefix if own == "b" else ""
    assert urls == [f"{dest}/api/photo/{pid}/ai-sections"]

    refresh = visitor.get(urls[0], headers=hx)
    assert refresh.status_code == 200
    assert f"location-{own}" in refresh.text and f"location-{foreign}" not in refresh.text
    assert visitor.get(f"{dest}/api/photo/{foreign}_only/ai-sections", headers=hx).status_code == 404
