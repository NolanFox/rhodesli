"""Public map and tree acceptance. Synthetic evidence only, including the GEDCOM owner."""

import json
import re

import pytest

from tests.test_archive_contract_people import ARCHIVES, _EmptyDB, synthetic_archive


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import archive_scope, main

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    locations = {
        pid: dict(location_name=f"Town {pid}", region=f"Region {pid}", location_key=pid, lat=1, lng=2)
        for pid in ("a_only", "b_only", "inbox_shared", "hash_shared")
    }
    dates = {"a_only": {"estimated_decade": 1950}, "b_only": {"estimated_decade": 1900}}
    monkeypatch.setattr(main, "_load_photo_locations", lambda: locations)
    monkeypatch.setattr(main, "_load_date_labels", lambda: dates)
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset())
    rels = [
        dict(person_a=parent, person_b="ident-joint", type="parent_child", source="manual")
        for parent in ("ident-a", "ident-b", "ident-dup", "@PRIVATE@")
    ]
    rels.append(dict(person_a="ident-joint", person_b="@PRIVATE@", type="spouse", source="gedcom"))
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": rels})
    monkeypatch.setattr(main, "_load_current_gedcom_relationship_edges", lambda: [])
    monkeypatch.setattr(main, "_load_gedcom_face_links", lambda: {"ident-dup": {"gedcom_id": "@PRIVATE@"}})
    monkeypatch.setattr(main, "_load_gedcom_matches", lambda: {"matches": []})
    return client


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_tree_shell_and_scoped_queries(visitor, prefix, own, foreign):
    shell = visitor.get(f"{prefix}/tree?person=ident-{own}&photo_id={own}_only")
    assert shell.status_code == 200 and "initRhodesliTree" in shell.text
    assert ("Fixture Alpha" if own == "a" else "Fixture Bravo") in shell.text
    for path in (
        f"/tree?person=ident-{foreign}",
        f"/tree?person=ident-{own}&person=ident-{foreign}",
        f"/tree?person=merged-{own}",
        "/tree?photo_id=inbox_shared",
        f"/tree?photo_id={foreign}_only",
        "/tree?person=@PRIVATE@",
        "/map?person=ident-dup",
        f"/map?people=ident-{own},ident-{foreign}",
        f"/api/tree/data?person_id=ident-{foreign}",
        f"/api/tree/data?people=ident-{own},ident-{foreign}",
        "/api/tree/expand?person_id=@PRIVATE@",
        f"/api/tree/expand?person_id=ident-{foreign}",
    ):
        response = visitor.get(prefix + path)
        assert response.status_code == 404 and "location" not in response.headers, path


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_tree_nested_evidence_and_expansion(visitor, prefix, own, foreign):
    parent = "ident-" + own
    nav = "" if own == "a" else prefix
    for path in (
        "/api/tree/data",
        "/api/tree/data?person_id=ident-joint&depth=3",
        f"/api/tree/data?people={parent},ident-joint",
        "/api/tree/expand?person_id=ident-joint&direction=parents",
        f"/api/tree/expand?person_id={parent}&direction=children",
    ):
        response = visitor.get(prefix + path)
        assert response.status_code == 200
        payload = response.json()
        assert payload.get("focal_person", payload.get("source_person")) in {parent, "ident-joint"}
        if "people=" in path:
            assert payload["photo_people"] == [parent, "ident-joint"]
        for token in (f"ident-{foreign}", "@PRIVATE@", "ident-dup", "inbox_joint_", "hash_shared"):
            assert token not in response.text
        nodes = {row["id"]: row for row in payload["nodes"]}
        assert set(nodes) == {parent, "ident-joint"}
        assert nodes[parent]["rels"] == {"children": ["ident-joint"]}
        joint = nodes["ident-joint"]
        assert list(joint["rels"].values()) == [parent]
        data = joint["data"]
        assert data["identity_url"] == f"{nav}/person/ident-joint"
        assert data["shared_photos"] == {parent: 1}
        assert data["avatar"] == "" and data["all_faces"] == []
        assert not any(v for k, v in data.items() if k.startswith("has_more_"))


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_search_filters_before_limit(visitor, prefix, own, foreign):
    from app import main

    registry = main.load_registry()
    for n in range(30):
        iid = f"unowned-{n}"
        registry._identities[iid] = dict(
            identity_id=iid, name=f"Fixture 00{n}", state="CONFIRMED", anchor_ids=[], candidate_ids=[]
        )
    response = visitor.get(prefix + "/api/tree/search?q=Fixture")
    assert response.status_code == 200
    assert {row["id"] for row in response.json()["results"]} == {f"ident-{own}", "ident-joint"}


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_map_scopes_locations_selectors_and_photo_links(visitor, prefix, own, foreign):
    nav = "" if own == "a" else prefix
    for suffix in ("", "?person=ident-joint", f"?people=ident-{own},ident-joint"):
        response = visitor.get(f"{prefix}/map{suffix}")
        assert response.status_code == 200
        assert f'action="{nav}/map"' in response.text and f"{nav}/photo/" in response.text
        assert f"Town {own}_only" in response.text and f"Collection {own}_only" in response.text
        assert f"ident-{own}" in response.text and "ident-joint" in response.text
        assert ("1950s" if own == "a" else "1900s") in response.text
        for token in (f"ident-{foreign}", f"{foreign}_only", "ident-dup", "hash_shared", "inbox_shared"):
            assert token not in response.text
        markers = json.loads(re.search(r"var markers = (\[.*\]);", response.text).group(1))
        assert len(markers) == 1 and markers[0]["count"] == 1
        photo = markers[0]["photos"][0]
        assert photo["photo_id"] == f"{own}_only" and photo["url"] == ""


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_media_requires_publication_and_ownership(visitor, monkeypatch, prefix, own, foreign):
    from app import archive_scope

    media = {f"photos/fixture-{s}_only.jpg" for s in ("a", "b")} | {f"crops/inbox_joint_{s}.jpg" for s in ("a", "b")}
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset(media))
    result = visitor.get(prefix + "/api/tree/data?person_id=ident-joint")
    assert result.status_code == 200
    joint = next(row["data"] for row in result.json()["nodes"] if row["id"] == "ident-joint")
    assert len(joint["all_faces"]) == 1 and joint["face_count"] == 1
    assert joint["all_faces"][0]["face_id"] == f"inbox_joint_{own}"
    assert f"inbox_joint_{own}.jpg" in joint["avatar"] and f"inbox_joint_{foreign}" not in result.text
    page = visitor.get(prefix + "/map")
    assert page.status_code == 200 and f"fixture-{own}_only.jpg" in page.text
    assert f"fixture-{foreign}_only.jpg" not in page.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_tree_rejects_unproven_edges_even_with_local_endpoints(visitor, monkeypatch, prefix, own, foreign):
    from app import main

    pair = dict(person_a=f"ident-{own}", person_b="ident-joint", type="parent_child", source="manual")
    rows = [
        dict(pair, source="gedcom"),
        dict(pair, source="gedcom_current"),
        dict(pair, community_id=f"{foreign}-id"),
        dict(pair, photo_id=f"{foreign}_only"),
        dict(pair, removed=True),
        dict(pair, confidence="theory"),
        dict(pair, person_a=f"merged-{own}"),
    ]
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": rows})
    monkeypatch.setattr(main, "_load_current_gedcom_relationship_edges", lambda: [dict(pair, source="gedcom_current")])
    result = visitor.get(prefix + "/api/tree/data?person_id=ident-joint&show_theory=false")
    assert result.status_code == 200
    nodes = result.json()["nodes"]
    assert [n["id"] for n in nodes] == ["ident-joint"]
    assert nodes[0]["rels"] == {} and not nodes[0]["data"]["has_more_parents"]
    assert nodes[0]["data"]["shared_photos"] == {}
    positive = visitor.get(prefix + "/api/tree/data?person_id=ident-joint&show_theory=true")
    assert {n["id"] for n in positive.json()["nodes"]} == {"ident-joint", f"ident-{own}"}


def test_map_rejects_stale_metadata_aliases_and_escapes_script_values(visitor, monkeypatch):
    from app import main

    stale = dict(location_name="Foreign town", location_key="x", lat=1, lng=2)
    # _load_photo_locations dual-keys records, including aliases computed from filenames.
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {"b_only": stale, "a_only": stale})
    result = visitor.get("/map")
    assert result.status_code == 200 and "Foreign town" not in result.text and "0 photos" in result.text
    fresh = dict(stale, location_name="</script><b>Fixture</b>")
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {"a_only": fresh})
    result = visitor.get("/map")
    assert result.status_code == 200 and "</script><b>Fixture" not in result.text
    markers = json.loads(re.search(r"var markers = (\[.*\]);", result.text).group(1))
    assert markers[0]["name"] == fresh["location_name"]
