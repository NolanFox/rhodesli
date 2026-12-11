"""Synthetic /connect checks for local, confirmed paths and graph serialization."""

import html
import json
import re

import pytest

from tests.test_archive_contract_people import ARCHIVES, SCOPES, _EmptyDB, synthetic_archive


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import main, page_routes

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    registry = main.load_registry()
    rows = []
    for side in ("a", "b"):
        # A separate photo makes an isolated endpoint with no legitimate connection.
        iid, pid, fid = f"isolated-{side}", f"private-{side}", f"inbox_isolated_{side}"
        monkeypatch.setitem(SCOPES, f"{side}-id", SCOPES[f"{side}-id"] | {pid})
        main._photo_cache[pid] = {"photo_id": pid, "filename": pid + ".jpg", "faces": [{"face_id": fid}]}
        main._face_to_photo_cache[fid] = pid
        main.load_photo_registry().register_face(pid, pid + ".jpg", fid)
        registry._identities[f"unknown-{side}"]["name"] = f"Pending {side}"
        registry._identities[iid] = dict(
            identity_id=iid, name=f"Isolated {side}", state="CONFIRMED", anchor_ids=[fid], candidate_ids=[]
        )
        pair = dict(person_a=f"ident-{side}", person_b="ident-joint", type="parent_child", source="manual")
        rows.append(dict(pair, label="PRIVATE-ANNOTATION"))
        rows.extend(
            [
                dict(pair, person_b=iid, source="gedcom"),
                dict(pair, person_b=iid, source="gedcom_current"),
                dict(pair, person_b=iid, removed=True),
                dict(pair, person_b=iid, confidence="theory"),
                dict(pair, person_b=iid, community_id="unrelated"),
                dict(pair, person_a="ident-dup", person_b=iid),
                dict(pair, person_a="ident-dup"),
                dict(pair, person_a=f"unknown-{side}", person_b=iid),
                dict(pair, person_a=f"unknown-{side}"),
            ]
        )
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": rows})

    def reject_global(*args, **kwargs):
        pytest.fail("A scoped path must not consult the global graph or GEDCOM")

    monkeypatch.setattr(page_routes, "_load_social_graph", reject_global)
    monkeypatch.setattr(main, "_load_gedcom_individuals", reject_global)
    monkeypatch.setattr(main, "_load_current_gedcom_relationship_edges", reject_global)
    return client


def _graph(response):
    return json.loads(re.search(r"var data = (\{.*\});", response.text).group(1))


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_connect_offers_confirmed_local_people_and_edges_only(visitor, prefix, own, foreign):
    response = visitor.get(prefix + "/connect")
    assert response.status_code == 200
    nav = "" if own == "a" else prefix
    assert f'action="{nav}/connect"' in response.text
    for iid in (f"ident-{own}", "ident-joint", f"isolated-{own}"):
        assert f'value="{iid}"' in response.text
    for token in (
        f"ident-{foreign}",
        f"isolated-{foreign}",
        "ident-dup",
        "merged-",
        "unknown-",
        "Pending ",
        "PRIVATE-ANNOTATION",
        "inbox_",
        "hash_shared",
        "private-",
        ".jpg",
    ):
        assert token not in response.text
    graph = _graph(response)
    expected = {f"ident-{own}", "ident-joint"}
    assert expected <= {n["id"] for n in graph["nodes"]} <= expected | {f"isolated-{own}"}
    assert all(n["photo_count"] == 1 for n in graph["nodes"])
    assert {e["category"] for e in graph["links"]} == {"family", "photo"}
    for edge in graph["links"]:
        assert {edge["source"], edge["target"]} == expected
        if edge["category"] == "photo":
            assert edge["photo_count"] == 1


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_connect_paths_and_share_urls_stay_in_archive(visitor, prefix, own, foreign):
    suffix = f"/connect?person_a=ident-{own}&person_b=ident-joint"
    response = visitor.get(prefix + suffix)
    assert response.status_code == 200 and "1 degree of separation" in response.text
    text = html.unescape(response.text)
    nav = "" if own == "a" else prefix
    assert f'href="{nav}/person/ident-{own}"' in text
    assert f'href="{nav}/person/ident-joint"' in text
    assert f'href="{nav}/tree?person=ident-{own}"' in text
    assert f'data-share-url="{nav}{suffix}"' in text
    assert "parent of" in text and "photographed with (in 1 photo)" in text
    assert f"ident-{foreign}" not in text and "PRIVATE-ANNOTATION" not in text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_connect_rejects_missing_foreign_merged_and_pending_selectors(visitor, prefix, own, foreign):
    partial = visitor.get(f"{prefix}/connect?person_a=ident-{own}")
    assert partial.status_code == 200 and "connection-result" not in partial.text
    for iid in (f"ident-{foreign}", "not-registered", f"merged-{own}", f"unknown-{own}", "ident-dup", "@XREF@"):
        for suffix in (
            f"?person_a={iid}",
            f"?person_a=ident-joint&person_b={iid}",
            f"?person_a={iid}&person_a=ident-{own}&person_b=ident-joint",
        ):
            bad = visitor.get(prefix + "/connect" + suffix)
            assert bad.status_code == 404 and "location" not in bad.headers


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_connect_never_traverses_private_or_speculative_bridges(visitor, prefix, own, foreign):
    result = visitor.get(f"{prefix}/connect?person_a=ident-joint&person_b=isolated-{own}")
    assert result.status_code == 200 and "No known connection" in result.text
    assert "tree-link" not in result.text and "connection-path" not in result.text


def test_connect_names_do_not_break_out_of_graph_script(visitor):
    from app import main

    name = "</script><b>Fixture</b>"
    main.load_registry()._identities["ident-a"]["name"] = name
    response = visitor.get("/connect")
    assert response.status_code == 200 and name not in response.text
    assert name in {n["name"] for n in _graph(response)["nodes"]}
