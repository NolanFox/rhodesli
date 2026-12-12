"""Synthetic archive reads across review changes and photo sharing."""

import pytest

from app import main, supabase_data
from tests.acceptance.archive_round4 import PA, PB, lab  # noqa: F401
from tests.test_zz_r3_access import w  # noqa: F401


def _seed(lab, marker, *, person=False, legacy=False, status="approved"):
    target = "ident-joint" if person else "b_only"
    data = dict(
        annotation_id=marker, type="story", target_type="identity" if person else "photo",
        target_id=target, value=marker, status=status, user_id=lab.viewer.id, submitted_by=lab.viewer.email,
    )
    if not legacy:
        data.update(community_id=lab.b["id"], community_slug=lab.b["slug"])
    row = dict(
        annotation_id=marker, type="story", status=status, data=data,
        identity_id=target if person else None, photo_id=None if person else target,
    )
    lab.a.append(row)
    return row


def _page(lab, path, prefix=PB):
    response = lab.c.get(prefix + path)
    assert response.status_code == 200
    assert not lab.writes
    return response.text


@pytest.mark.parametrize("change", [
    {"photo_id": "a_only"}, {"status": "rejected"}, {"community_id": "a-id"}, {"type": "date"},
])
def test_warm_approval_requires_current_agreement(lab, change):
    row = _seed(lab, "ChangedStory")
    _seed(lab, "ValidNeighbor")
    # Prime even the non-request cache. No local invalidation accompanies a remote edit.
    assert "ChangedStory" in main._load_annotations()["annotations"]
    assert "ChangedStory" in _page(lab, "/activity")
    row.update(change)
    for path in ("/activity", "/photo/b_only", "/photo/b_only/partial", "/my-contributions"):
        lab.user = lab.viewer if path == "/my-contributions" else None
        body = _page(lab, path)
        assert "ValidNeighbor" in body and "ChangedStory" not in body


def test_pending_to_approved_to_removed_without_local_write(lab):
    row = _seed(lab, "ReviewedHere", person=True, status="pending")
    for status in ("pending", "approved", "rejected", "approved", None):
        if status is None:
            lab.a.clear()
        else:
            row["status"] = row["data"]["status"] = status
        for path in ("/person/ident-joint", "/activity"):
            assert ("ReviewedHere" in _page(lab, path)) == (status == "approved")
        assert "ReviewedHere" not in _page(lab, "/activity", PA)


def test_source_failure_never_replays_warm_approval(lab, monkeypatch):
    _seed(lab, "LastKnownApproval")
    assert "LastKnownApproval" in _page(lab, "/activity")
    monkeypatch.setattr(supabase_data, "load_annotations_from_supabase", lambda: None)
    assert "LastKnownApproval" not in _page(lab, "/activity")


@pytest.mark.parametrize("privacy", ["public", "unlisted", "private"])
def test_shared_photo_does_not_carry_legacy_approval(lab, privacy):
    lab.b["privacy"] = privacy
    lab.user = lab.admin
    _seed(lab, "OwnerMarked")
    _seed(lab, "NoOrigin", legacy=True)
    assert "NoOrigin" in _page(lab, "/activity")
    lab.owners[lab.a_row["id"]].add("b_only")
    for path in ("/activity", "/photo/b_only"):
        local = _page(lab, path)
        assert "OwnerMarked" in local and "NoOrigin" not in local
        lab.user = None
        other = _page(lab, path, PA)
        assert "OwnerMarked" not in other and "NoOrigin" not in other
        if privacy == "private":
            assert lab.c.get(PB + path).status_code == 404
        lab.user = lab.admin


def test_unavailable_peer_cannot_prove_exclusive_ownership(lab, monkeypatch):
    _seed(lab, "StillQualified")
    _seed(lab, "Ambiguous", legacy=True)
    load = supabase_data.load_photos_for_community
    monkeypatch.setattr(
        supabase_data, "load_photos_for_community", lambda cid: None if cid == lab.a_row["id"] else load(cid)
    )
    body = _page(lab, "/activity")
    assert "StillQualified" in body and "Ambiguous" not in body


def test_legacy_payload_cannot_supply_its_own_approval(lab):
    row = _seed(lab, "PayloadOnly", legacy=True)
    lab.a[:] = [{"annotation_id": row["annotation_id"], "data": row["data"]}]
    assert "PayloadOnly" not in _page(lab, "/activity")
    lab.a[0]["status"] = "approved"
    assert "PayloadOnly" in _page(lab, "/activity")


def test_private_activity_is_limited_to_the_submitting_admin(lab):
    lab.owners[lab.a_row["id"]].add("b_only")
    lab.b["privacy"] = "private"
    lab.user = lab.admin
    own = _seed(lab, "PrivateReceipt", legacy=True)
    own["data"].update(user_id=lab.admin.id, submitted_by=lab.admin.email)
    _seed(lab, "OtherWriter", legacy=True)
    body = _page(lab, "/activity")
    assert "PrivateReceipt" in body and "OtherWriter" not in body and lab.admin.email not in body
    assert "PrivateReceipt" not in _page(lab, "/photo/b_only")
    assert "PrivateReceipt" not in _page(lab, "/activity", PA)
    own["data"]["user_id"] = lab.viewer.id
    assert "PrivateReceipt" not in _page(lab, "/activity")
    own["data"]["user_id"] = lab.admin.id
    lab.a_row["privacy"] = "private"
    assert "PrivateReceipt" not in _page(lab, "/activity")


def test_pending_history_needs_an_origin_on_shared_photo(lab):
    _seed(lab, "OlderPending", legacy=True, status="pending")
    _seed(lab, "OwnPending", status="pending")
    lab.user = lab.viewer
    assert "OlderPending" in _page(lab, "/my-contributions")
    lab.owners[lab.a_row["id"]].add("b_only")
    body = _page(lab, "/my-contributions")
    assert "OwnPending" in body and "OlderPending" not in body
    assert "OlderPending" not in _page(lab, "/my-contributions", PA)
    assert "OwnPending" not in _page(lab, "/activity")


def test_alias_membership_is_not_a_second_exclusive_photo(lab):
    # The other archive holds only the alias of the display key.
    lab.owners[lab.b["id"]].add("inbox_shared")
    for marker, legacy in (("AliasStory", True), ("LocalStory", False)):
        row = _seed(lab, marker, legacy=legacy)
        row["photo_id"] = row["data"]["target_id"] = "hash_shared"
    body = _page(lab, "/activity")
    assert "LocalStory" in body and "AliasStory" not in body
