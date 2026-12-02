"""Photo-tag actions keep the actual person's acknowledged undo receipt."""

from copy import deepcopy
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock

from bs4 import BeautifulSoup
from fasthtml.common import P
import pytest

from app import identity_merge_store as store
from app import main, identity_routes
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState


@pytest.fixture
def desk(monkeypatch):
    registry = IdentityRegistry(sync_history=False)
    named = registry.create_identity(["named-region"], "fixture", name="Catalog Person", state=IdentityState.CONFIRMED)
    unknown = registry.create_identity(["unknown-region"], "fixture")
    photos = PhotoRegistry()
    photos.register_face("scan-a", "fixture-a.jpg", "named-region")
    photos.register_face("scan-b", "fixture-b.jpg", "unknown-region")
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: photos)
    monkeypatch.setattr(main, "get_photo_id_for_face", lambda face: photos.get_photo_for_face(face))
    monkeypatch.setattr(main, "_invalidate_discovery_cache", Mock())
    monkeypatch.setattr(identity_routes, "_log_audit", Mock())
    return registry, photos, named, unknown


def test_photo_tag_displays_actual_survivor_after_ack_then_refreshes_sequence(client, auth_disabled, desk, monkeypatch):
    registry, photos, named, unknown = desk
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    events = []
    published = []

    def ack(name, params):
        assert name == "apply_identity_merge"
        assert not published
        events.append(params)
        return {
            "status": "applied",
            "merge_event_id": params["p_event_id"],
            "source_history_event": {"identity_id": params["p_source_id"], "event_id": "source-event"},
        }

    def publish(trial, **kwargs):
        published.append(kwargs)
        assert events and trial.get_identity(unknown)["merged_into"] == named
        return True

    monkeypatch.setattr(store, "_rpc", ack)
    monkeypatch.setattr(main, "save_registry", publish)
    photo = Mock(return_value=(P("Current photograph"),))
    monkeypatch.setattr(main, "photo_view_content", photo)
    # Choosing the unknown while tagging the named person's face reverses the requested direction.
    response = client.post(
        "/api/face/tag",
        params={
            "face_id": "named-region",
            "target_id": unknown,
            "seq": "1",
            "context_identity_id": named,
            "sort_by": "upload_date",
        },
    )
    assert response.status_code == 200
    assert len(events) == len(published) == 1
    assert published == [{"changed_ids": {unknown, named}, "postgres_committed": True}]
    assert events[0]["p_source_id"] == unknown and events[0]["p_target_id"] == named
    assert not registry.get_identity(unknown).get("merged_into")
    soup = BeautifulSoup(response.text, "html.parser")
    assert "Tagged as Catalog Person!" in soup.get_text()
    assert soup.find("a", string="View Catalog Person")["href"].endswith(f"/person/{named}")
    undo_url = urlsplit(soup.find("button", string="Undo")["hx-post"])
    assert undo_url.path.endswith(f"/api/identity/{named}/undo-merge")
    assert parse_qs(undo_url.query) == {"merge_event_id": [events[0]["p_event_id"]]}
    refresh = urlsplit(soup.find(attrs={"hx-trigger": "mergeUndone from:body once"})["hx-get"])
    assert refresh.path.endswith("/photo/scan-a/partial")
    assert parse_qs(refresh.query) == {
        "face": ["named-region"],
        "seq": ["1"],
        "sort_by": ["upload_date"],
        "identity_id": [named],
    }
    assert photo.call_args.kwargs["seq_mode"] is True


def test_photo_tag_without_ack_does_not_publish_or_offer_undo(client, auth_disabled, desk, monkeypatch):
    registry, _, named, unknown = desk
    original = deepcopy(registry._identities)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(store, "_rpc", lambda name, params: {"status": "applied", "merge_event_id": "another"})
    monkeypatch.setattr(main, "save_registry", lambda *a, **k: pytest.fail("unacknowledged pair published"))
    response = client.post("/api/face/tag", params={"face_id": "unknown-region", "target_id": named})
    assert response.status_code == 409 and response.headers["HX-Retarget"] == "#toast-container"
    assert "Tagged as" not in response.text and "undo-merge" not in response.text
    assert registry._identities == original


@pytest.mark.parametrize("reason", ["co_occurrence", "name_conflict"])
def test_photo_tag_keeps_core_review_guards(reason, client, auth_disabled, desk, monkeypatch):
    registry, photos, named, unknown = desk
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(store, "_rpc", lambda *a: pytest.fail("conflicted pair sent to database"))
    if reason == "co_occurrence":
        photos.register_face("scan-a", "fixture-a.jpg", "unknown-region")
    else:
        registry.rename_identity(unknown, "Other Catalog Person", "fixture")
    before = deepcopy((registry._identities, registry._history))
    monkeypatch.setattr(main, "save_registry", lambda *args, **kwargs: pytest.fail("conflicted pair published"))
    response = client.post("/api/face/tag", params={"face_id": "unknown-region", "target_id": named})
    assert response.status_code == 200
    assert response.headers["HX-Retarget"] == "#toast-container" and response.headers["HX-Reswap"] == "beforeend"
    notice = BeautifulSoup(response.text, "html.parser")
    expected = (
        "already appear in the same photograph"
        if reason == "co_occurrence"
        else "Both person records already have names"
    )
    assert expected in notice.get_text() and reason not in notice.get_text()
    assert notice.find("a", string="Open this person to compare")["href"] == f"/person/{unknown}"
    assert "undo-merge" not in response.text and (registry._identities, registry._history) == before


def test_json_photo_tag_can_undo_after_reload(client, auth_disabled, desk, monkeypatch, tmp_path):
    registry, photos, named, unknown = desk
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    path = tmp_path / "identities.json"
    registry.save(path)

    def save(reg, *, changed_ids):
        reg.save(path)
        return True

    monkeypatch.setattr(main, "save_registry", save)
    monkeypatch.setattr(main, "load_registry", lambda: IdentityRegistry.load(path, sync_history=False))
    monkeypatch.setattr(main, "photo_view_content", lambda *a, **k: (P("Photograph"),))
    monkeypatch.setattr(main, "log_user_action", Mock())
    result = client.post("/api/face/tag", params={"face_id": "unknown-region", "target_id": named})
    undo_url = BeautifulSoup(result.text, "html.parser").find("button", string="Undo")["hx-post"]
    assert IdentityRegistry.load(path, sync_history=False).get_identity(unknown)["merged_into"] == named
    undone = client.post(undo_url)
    assert undone.status_code == 200 and "Merge undone" in undone.text
    reloaded = IdentityRegistry.load(path, sync_history=False)
    assert reloaded.get_anchor_face_ids(named) == ["named-region"] and reloaded.get_anchor_face_ids(unknown) == [
        "unknown-region"
    ]
    assert not reloaded.get_identity(unknown).get("merged_into")


def test_standalone_speed_loop_owns_one_toast_container_and_partial_owns_none(desk, monkeypatch):
    from fasthtml.common import to_xml

    photo = {
        "filename": "generated.jpg",
        "source": "Generated",
        "faces": [{"face_id": "unknown-region", "bbox": [10, 10, 60, 60]}],
    }
    monkeypatch.setattr(main, "get_photo_metadata", lambda _key: photo)
    monkeypatch.setattr(main, "get_photo_dimensions", lambda _key: (200, 160))
    for partial, count in ((False, 1), (True, 0)):
        content = main.photo_view_content("scan-b", is_admin=True, seq_mode=True, is_partial=partial)
        html = BeautifulSoup(to_xml(content), "html.parser")
        assert len(html.select("#toast-container")) == count
        assert bool(html.select_one("#photo-modal-content")) is (not partial)
