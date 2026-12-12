"""Offline archive-note regressions. Use the same synthetic lab as archive_round4."""

from copy import deepcopy

import pytest

from app import main
from core.registry import IdentityRegistry
from tests.acceptance.archive_round4 import PA, PB, lab
from tests.test_zz_r3_access import GOOD, HX, w


JOINT = "ident-joint"
NOTES = f"/api/identity/{JOINT}/notes"
HEADERS = {**GOOD, **HX}


def _panel(response, local, foreign, prefix):
    assert response.status_code == 200
    assert local in response.text and foreign not in response.text
    assert "@" not in response.text
    assert f'hx-post="{prefix}{NOTES}"' in response.text


@pytest.mark.parametrize("privacy", ["public", "private"])
def test_shared_note_panels_after_save_and_reload(lab, monkeypatch, privacy):
    async def login(*args):
        return {"email": lab.admin.email, "id": lab.admin.id}, None

    monkeypatch.setattr(main, "login_with_supabase", login)
    lab.b["privacy"] = privacy
    lab.user = lab.admin
    login_response = lab.c.post("/login/modal", data={"email": lab.admin.email, "password": "synthetic"}, headers=GOOD)
    assert login_response.status_code == 200
    a_text, b_text = "first archive entry", "second archive entry"
    b_body = f"{b_text} contact helper+tag@example.test for details"
    b = lab.c.post(PB + NOTES, data={"text": b_body}, headers=HEADERS)
    _panel(b, b_text, a_text, PB)
    a = lab.c.post(NOTES, data={"text": a_text}, headers=HEADERS)
    _panel(a, a_text, b_text, "")

    cold = IdentityRegistry.load_from_postgres()
    assert cold is not None
    notes = cold.get_notes(JOINT)
    assert len(notes) == 2
    assert {(n["text"], n["community_id"], n["community_slug"]) for n in notes} == {
        (b_body, lab.b["id"], lab.b["slug"]),
        (a_text, lab.a_row["id"], lab.a_row["slug"]),
    }
    monkeypatch.setattr(main, "load_registry", lambda: cold)
    lab.c.cookies.clear()
    for user in (lab.admin, lab.viewer, None):
        lab.user = user
        for prefix in ("", PA):
            _panel(lab.c.get(prefix + NOTES, headers=HX), a_text, b_text, "")
        panel = lab.c.get(PB + NOTES, headers=HX)
        if privacy == "private" and user is not lab.admin:
            assert panel.status_code == 404 and not panel.content
        else:
            _panel(panel, b_text, a_text, PB)
            assert "for details" in panel.text
    assert lab.c.post(PA + NOTES, data={"text": "forbidden"}, headers=HEADERS).status_code in (401, 403)
    assert len(cold.get_notes(JOINT)) == 2


def test_form_cannot_choose_another_archive(lab):
    lab.user = lab.admin
    reply = lab.c.post(
        PB + NOTES,
        data={"text": "bound to path", "community_id": lab.a_row["id"], "community_slug": lab.a_row["slug"]},
        headers=HEADERS,
    )
    if reply.status_code == 200:
        _panel(reply, "bound to path", "No notes yet.", PB)
        stored = IdentityRegistry.load_from_postgres().get_notes(JOINT)
        assert len(stored) == 1
        assert (stored[0]["community_id"], stored[0]["community_slug"]) == (lab.b["id"], lab.b["slug"])
    else:
        assert reply.status_code in (400, 403, 404) and not lab.writes
        assert not main.load_registry().get_notes(JOINT)
    other = lab.c.get(PA + NOTES)
    assert other.status_code == 200 and "bound to path" not in other.text


def test_public_profile_and_full_page_do_not_reveal_private_notes(lab):
    lab.b["privacy"] = "private"
    private = main.load_registry().add_note(JOINT, "private entry marker", author="hidden@example.test")
    private.update(community_id=lab.b["id"], community_slug=lab.b["slug"])
    for path in (f"/person/{JOINT}", NOTES):
        response = lab.c.get(PA + path)
        assert response.status_code == 200
        assert "private entry marker" not in response.text and "hidden@example.test" not in response.text
        assert ("No notes yet." if path == NOTES else "Fixture Joint") in response.text


def test_untagged_and_conflicting_notes_stay_out_of_scoped_panels(lab):
    registry = main.load_registry()
    rows = [
        {"text": "legacy-only"},
        {"text": "missing-id", "community_slug": lab.b["slug"]},
        {"text": "null-id", "community_id": None, "community_slug": lab.b["slug"]},
        {"text": "conflict", "community_id": lab.b["id"], "community_slug": lab.a_row["slug"]},
        {"text": {"nested": "bad-text"}, "community_id": lab.b["id"], "community_slug": lab.b["slug"]},
        {
            "text": "local-only",
            "community_id": lab.b["id"],
            "community_slug": lab.b["slug"],
            "author": "hidden@example.test",
            "timestamp": "x@y.test",
        },
        None,
    ]
    registry._identities[JOINT]["notes"] = deepcopy(rows)
    for user in (None, lab.admin):
        lab.user = user
        for prefix in (PA, PB):
            panel = lab.c.get(prefix + NOTES, headers=HX)
            assert panel.status_code == 200
            assert ("local-only" in panel.text) == (prefix == PB)
            assert ("No notes yet." in panel.text) == (prefix == PA)
            for marker in ("legacy-only", "missing-id", "null-id", "conflict", "bad-text", "@"):
                assert marker not in panel.text
    assert registry.get_notes(JOINT) == rows


def test_open_json_preserves_legacy_notes_and_adds_without_tags(lab, monkeypatch):
    from app import browse_routes

    monkeypatch.setattr(browse_routes, "_resolve_community_photo_scope", lambda request: (None, False))
    monkeypatch.setattr(main, "save_registry", lambda registry, changed_ids: None)
    registry = main.load_registry()
    registry.add_note(JOINT, "old local entry", author="private@example.test")
    registry.add_note(JOINT, "local byline", author="Volunteer")
    registry.add_note(JOINT, "scoped entry").update(community_id=lab.b["id"], community_slug=lab.b["slug"])
    _panel(lab.c.get(NOTES, headers=HX), "old local entry", "scoped entry", "")
    lab.user = lab.admin
    added = lab.c.post(NOTES, data={"text": "new local entry"}, headers=HEADERS)
    _panel(added, "new local entry", "scoped entry", "")
    assert "Volunteer" in added.text
    assert added.text.index("new local entry") < added.text.index("old local entry")
    assert {"community_id", "community_slug"}.isdisjoint(registry.get_notes(JOINT)[-1])


@pytest.mark.parametrize("raises", [False, True])
def test_failed_save_does_not_publish_note_or_error_details(lab, monkeypatch, raises):
    def fail(registry, changed_ids):
        if raises:
            raise RuntimeError("private@example.test")
        return False

    monkeypatch.setattr(main, "save_registry", fail)
    lab.user = lab.admin
    reply = lab.c.post(PB + NOTES, data={"text": "unsaved entry"}, headers=HEADERS)
    assert reply.status_code == 503 and "@" not in reply.text and "unsaved entry" not in reply.text
    lab.user = None
    panel = lab.c.get(PB + NOTES, headers=HX)
    assert panel.status_code == 200 and "No notes yet." in panel.text and "unsaved entry" not in panel.text
