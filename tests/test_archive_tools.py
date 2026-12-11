"""Archive-only browsing of existing tools. No inference or uploads."""

import pytest
from tests.test_archive_contract_people import ARCHIVES, _EmptyDB, synthetic_archive


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import main

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    monkeypatch.setattr(
        main,
        "_load_date_labels",
        lambda: {"a_only": {"best_year_estimate": 1935}, "b_only": {"best_year_estimate": 1965}},
    )
    return client


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_own_tools_and_legacy_destination(visitor, prefix, own, foreign):
    dest = "/c/fox-family" if own == "b" else ""
    for route in ("/tools/estimate", "/tools/compare", "/tools/search"):
        assert f'href="{dest}{route}"' in visitor.get(prefix + "/tools").text
    for route, target, status in (
        ("/compare", "/tools/compare", 302),
        ("/estimate", "/tools/estimate", 302),
        ("/facecompare", "/tools/compare", 301),
    ):
        response = visitor.get(prefix + route)
        assert response.status_code == status
        assert response.headers["location"] == dest + target


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_estimate_browse_and_detail(visitor, prefix, own, foreign):
    for path in ("/tools/estimate", "/api/estimate/photos?page=0", f"/tools/estimate?photo={own}_only"):
        response = visitor.get(prefix + path)
        assert response.status_code == 200
        assert f"fixture-{own}_only.jpg" in response.text
        assert f"fixture-{foreign}_only.jpg" not in response.text
        assert "hash_shared" not in response.text
        if "?photo=" in path:
            assert ("1935" if own == "a" else "1965") in response.text
    for denied in (f"{foreign}_only", "inbox_shared", "hash_shared"):
        for path in ("/tools/estimate", "/estimate"):
            assert visitor.get(f"{prefix}{path}?photo={denied}").status_code == 404


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_workspace_only_prefills_owned_records_without_inference(visitor, prefix, own, foreign):
    response = visitor.get(f"{prefix}/tools/compare?photo_id={own}_only&person_id=ident-joint")
    assert response.status_code == 200
    assert f"fixture-{own}_only.jpg" in response.text
    assert f"joint_{foreign}" not in response.text
    assert "Fixture Joint" in response.text
    assert "/api/compare/execute" not in response.text
    for query in (
        f"person_id=ident-{foreign}",
        f"photo_id={foreign}_only",
        "photo_id=hash_shared",
        f"face_id=inbox_joint_{foreign}",
    ):
        for path in ("/tools/compare", "/compare", "/facecompare"):
            assert visitor.get(f"{prefix}{path}?{query}").status_code == 404
