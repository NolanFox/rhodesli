"""Profile provenance with the offline two-archive fixture."""

from copy import deepcopy

import pytest

from app import main
from core.registry import IdentityRegistry, project_identity_metadata
from tests.acceptance.archive_round4 import PA, PB, lab  # noqa: F401
from tests.test_zz_r3_access import GOOD, HX, w  # noqa: F401


JOINT = "ident-joint"
API = f"/api/identity/{JOINT}/metadata"
PERSON = f"/person/{JOINT}"
HEADERS = {**GOOD, **HX}


def _post(client, prefix, **fields):
    response = client.post(prefix + API, data=fields, headers=HEADERS)
    assert response.status_code == 200 and "Updated" in response.text
    return response.text


def _reload(monkeypatch):
    cold = IdentityRegistry.load_from_postgres()
    assert cold is not None
    monkeypatch.setattr(main, "load_registry", lambda: cold)
    return cold.get_identity(JOINT)


@pytest.mark.parametrize("privacy", ["private", "public"])
def test_partition_survives_alternating_edits_and_cold_reads(lab, monkeypatch, privacy):
    lab.b["privacy"] = privacy
    lab.user = lab.admin
    details = {
        "bio": "Second text", "relationship_notes": "Second detail", "birth_place": "Second port",
        "death_place": "Second island", "maiden_name": "Second marker", "generation_qualifier": "Second suffix",
        "birth_year": "1873", "death_year": "1937",
    }
    body = _post(lab.c, PB, **details)
    assert "Second text" in body and f'hx-get="{PB}{API}-form"' in body
    _reload(monkeypatch)
    body = _post(lab.c, PA, bio="First text", birth_place="First port")
    assert "First text" in body and "Second" not in body
    _reload(monkeypatch)
    body = _post(lab.c, PB, bio="Revised text")
    assert "Revised text" in body and "Second detail" in body and "First text" not in body
    cold = _reload(monkeypatch)
    assert details.keys().isdisjoint(cold) and details.keys().isdisjoint(cold["metadata"])
    assert len(lab.db.store.rows("identities")) == 1
    for snapshot in (cold, IdentityRegistry.load(main.REGISTRY_PATH).get_identity(JOINT)):
        profiles = snapshot["metadata"]["archive_profiles"]
        assert profiles[lab.a_row["id"]]["fields"] == {"bio": "First text", "birth_place": "First port"}
        assert profiles[lab.b["id"]] == {
            "community_id": lab.b["id"], "community_slug": lab.b["slug"],
            "fields": {**details, "bio": "Revised text", "birth_year": 1873, "death_year": 1937},
        }

    for user in (lab.admin, lab.viewer, None):
        lab.user = user
        for path in (API + "-display", API + "-form", PERSON, PERSON + "/photos"):
            for prefix in ("", PA, PB):
                response = lab.c.get(prefix + path, headers=HX)
                if prefix == PB and privacy == "private" and user is not lab.admin:
                    assert response.status_code == 404 and not response.content
                    continue
                if path.endswith("-form") and user is not lab.admin:
                    assert response.status_code in (401, 403)
                    continue
                assert response.status_code == 200
                assert ("First port" in response.text) == (prefix != PB)
                if path.startswith(API):
                    assert ("First text" in response.text) == (prefix != PB)
                    assert ("Revised text" in response.text) == (prefix == PB)
                for marker in ("Second port", "Second island", "Second marker", "1873"):
                    assert (marker in response.text) == (prefix == PB)
                if prefix != PB:
                    assert all(value not in response.text for value in details.values())
    assert main.load_registry().get_identity(JOINT) == cold


@pytest.mark.parametrize("where", ["row", "metadata"])
@pytest.mark.parametrize("tags", ["missing", "partial", "conflicting", "valid"])
def test_legacy_profile_requires_consistent_origin(lab, monkeypatch, where, tags):
    lab.user = lab.admin
    row = main.load_registry()._identities[JOINT]
    legacy = row if where == "row" else row.setdefault("metadata", {})
    legacy.update(bio="Legacy text", birth_place="Legacy port", birth_year=1877)
    if tags != "missing":
        legacy["community_id"] = lab.b["id"]
    if tags in ("conflicting", "valid"):
        legacy["community_slug"] = (lab.a_row if tags == "conflicting" else lab.b)["slug"]
    project_identity_metadata(row)
    if where == "metadata" and tags != "missing":
        assert "bio" not in row and "birth_year" not in row
    before = deepcopy(row)
    monkeypatch.setattr(main, "_load_ml_review_decisions", lambda: {})
    monkeypatch.setattr(main, "_load_birth_year_estimates", lambda: {JOINT: {"birth_year_estimate": 1883}})
    for prefix in (PA, PB):
        for path in (API + "-display", API + "-form", PERSON, PERSON + "/photos"):
            response = lab.c.get(prefix + path, headers=HX)
            assert response.status_code == 200
            local = tags == "valid" and prefix == PB
            assert ("Legacy port" in response.text) == local
            assert ("1877" in response.text) == local
            if path.startswith(API):
                assert ("Legacy text" in response.text) == local
                assert "1883" not in response.text
    assert row == before


def test_one_shared_photo_does_not_prove_origin_or_allow_reassignment(lab, monkeypatch):
    lab.user = lab.admin
    lab.owners[lab.a_row["id"]].add("b_only")
    row = main.load_registry()._identities[JOINT]
    row["anchor_ids"] = ["inbox_joint_b"]
    row["metadata"] = {"bio": "Unassigned text", "extension": [1], "notes": [{"text": "Old note"}]}
    project_identity_metadata(row)
    response = lab.c.post(
        PB + API, data={"bio": "Local text", "community_id": lab.a_row["id"], "community_slug": lab.a_row["slug"]},
        headers=HEADERS,
    )
    if response.status_code != 200:
        assert response.status_code in (400, 403, 404) and not lab.writes
        _post(lab.c, PB, bio="Local text")
    cold = _reload(monkeypatch)
    metadata = cold["metadata"]
    assert metadata["bio"] == "Unassigned text" and metadata["extension"] == [1]
    assert metadata["notes"] == [{"text": "Old note"}]
    assert set(metadata["archive_profiles"]) == {lab.b["id"]}
    for prefix in (PA, PB):
        response = lab.c.get(prefix + API + "-display", headers=HX)
        assert response.status_code == 200 and "Unassigned text" not in response.text
        assert ("Local text" in response.text) == (prefix == PB)
    lab.user = lab.viewer
    denied = lab.c.post(PB + API, data={"bio": "Denied text"}, headers=HEADERS)
    assert denied.status_code == 403
    assert _reload(monkeypatch) == cold


def test_conflicting_bucket_is_neither_displayed_nor_overwritten(lab):
    lab.user = lab.admin
    row = main.load_registry()._identities[JOINT]
    row["metadata"] = {"archive_profiles": {lab.b["id"]: {
        "community_id": lab.b["id"], "community_slug": lab.a_row["slug"], "fields": {"bio": "Ambiguous text"},
    }}}
    before = deepcopy(row)
    for prefix in (PA, PB):
        panel = lab.c.get(prefix + API + "-form", headers=HX)
        assert panel.status_code == 200 and "Ambiguous text" not in panel.text
    response = lab.c.post(PB + API, data={"bio": "Replacement text"}, headers=HEADERS)
    assert response.status_code >= 400 and "Updated" not in response.text
    assert row == before and not lab.writes


def test_combined_save_keeps_canonical_name_separate_from_local_details(lab, monkeypatch):
    lab.user = lab.admin
    _post(lab.c, PA, bio="Retained detail")
    _reload(monkeypatch)
    body = _post(lab.c, PB, display_name="Fixture Edited", bio="Scoped detail", generation_qualifier="Local suffix")
    assert "Fixture Edited" in body and "Local suffix" in body and "Retained detail" not in body
    cold = _reload(monkeypatch)
    assert cold["name"] == "Fixture Edited"
    for row in (cold, cold["metadata"]):
        assert "bio" not in row and "generation_qualifier" not in row
    for prefix in (PA, PB):
        response = lab.c.get(prefix + API + "-form", headers=HX)
        assert response.status_code == 200 and "Fixture Edited" in response.text
        assert ("Retained detail" in response.text) == (prefix == PA)
        assert ("Scoped detail" in response.text) == (prefix == PB)
        assert ("Local suffix" in response.text) == (prefix == PB)


def test_open_json_retains_legacy_display_without_selecting_a_partition(lab, monkeypatch):
    from app import browse_routes

    lab.user = lab.admin
    _post(lab.c, PB, bio="Archive text", birth_year="1873")
    _reload(monkeypatch)
    monkeypatch.setattr(browse_routes, "_resolve_community_photo_scope", lambda request: (None, False))
    monkeypatch.setattr(main, "save_registry", lambda registry, changed_ids: None)
    row = main.load_registry()._identities[JOINT]
    row.update(bio="Offline text", birth_year=1894)
    response = lab.c.get(API + "-form", headers=HX)
    assert response.status_code == 200 and "Offline text" in response.text and "1894" in response.text
    assert "Archive text" not in response.text and "1873" not in response.text
    body = _post(lab.c, "", bio="Updated offline")
    assert "Updated offline" in body and row["bio"] == "Updated offline"
    assert row["metadata"]["archive_profiles"][lab.b["id"]]["fields"]["bio"] == "Archive text"
