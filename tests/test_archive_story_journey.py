"""Visitors use the controls actually rendered by two synthetic archives."""

from copy import deepcopy

import pytest

from tests.test_archive_contract_people import A, ARCHIVES, B
from tests.test_archive_contributions import story, visitor  # noqa: F401
from tests.test_archive_navigation import Markup
from tests.test_archive_stories import stories  # noqa: F401


class ContributionPage(Markup):
    """Collect the browser's form defaults without loading scripts or media."""

    def __init__(self, response):
        self.forms = []
        self.current = None
        super().__init__(response)

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        a = dict(attrs)
        if tag == "form":
            action = a.get("hx-post", "")
            if action.endswith(("/api/annotations/submit", "/comment")):
                self.current = {}
                self.forms.append((a, self.current))
        if self.current is None:
            return
        if tag in ("input", "textarea") and "name" in a:
            self.current[a["name"]] = a.get("value", "")
        if tag == "select":
            self.select = a["name"]
        if tag == "option" and (self.select not in self.current or "selected" in a):
            self.current[self.select] = a["value"]

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None

    def submit(self, client, destination):
        ((attrs, data),) = self.forms
        assert attrs["method"].lower() == "post" and attrs["action"] == attrs["hx-post"] == destination
        assert attrs["hx-target"] == "this" and attrs["hx-swap"] == "outerHTML"
        data["text" if "text" in data else "value"] = "Unreviewed memory"
        response = client.post(attrs["action"], data=data, headers={"HX-Request": "true"})
        assert response.status_code == 200 and "pending review" in response.text
        assert "hx-retarget" not in response.headers and "Unreviewed memory" not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_story_requires_explicit_matching_archive_on_every_public_surface(visitor, prefix, own, foreign):
    client, rows, _ = visitor
    community, other = (A, B) if own == "a" else (B, A)
    base = dict(target_type="identity", target_id="ident-joint", type="story", status="approved")
    local = dict(base, community_id=community["id"])
    rows.update(
        local=dict(local, value="Local memory", submitted_by="Private byline", reason="Private note"),
        remote=dict(base, community_id=other["id"], value="Remote memory"),
        legacy=dict(base, value="Missing origin"),
        slug=dict(base, community_slug=community["slug"], value="Slug only"),
        conflict=dict(local, community_slug=other["slug"], value="Contradictory origin"),
        pending=dict(local, status="pending", value="Unreviewed memory"),
        structured=dict(local, value={"detail": "Internal detail"}),
        foreign_target=dict(local, target_id=f"ident-{foreign}", value="Wrong target"),
        unrelated=dict(local, type="bio", value="Separate biography"),
    )
    for path in ("/activity", "/person/ident-joint", "/person/ident-joint/photos"):
        response = client.get(prefix + path)
        assert response.status_code == 200 and "Local memory" in response.text
        for marker in (
            "Private byline",
            "Private note",
            "Remote memory",
            "Missing origin",
            "Slug only",
            "Contradictory origin",
            "Unreviewed memory",
            "Internal detail",
            "Wrong target",
        ):
            assert marker not in response.text
        if path != "/activity":
            assert "Separate biography" not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("surface", ["person/ident-joint", "photo/{own}_only", "photo/{own}_only/partial"])
def test_visitor_can_send_the_displayed_form_for_review(visitor, prefix, own, foreign, surface):
    client, rows, synced = visitor
    path = prefix + "/" + surface.format(own=own)
    page = ContributionPage(client.get(path))
    person = surface.startswith("person/")
    if person:
        (cta,) = [a for tag, a in page.elements if tag == "a" and a.get("href") == "#annotations"]
        assert "data-action" not in cta and "data-share-url" not in cta
        assert sum(a.get("id") == "annotations" for _, a in page.elements) == 1
    elif not path.endswith("/partial"):
        assert any(tag == "details" and "open" in attrs for tag, attrs in page.elements)
    nav = prefix if own == "b" else ""
    page.submit(client, nav + "/api/annotations/submit")
    (row,) = rows.values()
    assert synced == [{row["annotation_id"]: row}]
    assert row["community_id"] == (A if own == "a" else B)["id"]
    assert row["community_slug"] == (A if own == "a" else B)["slug"]
    assert row["status"] == "pending_unverified" and row["value"] == "Unreviewed memory"
    if person:
        assert (row["target_type"], row["target_id"], row["type"]) == ("identity", "ident-joint", "story")
    else:
        assert (row["target_type"], row["target_id"]) == ("photo", own + "_only")
    assert "Unreviewed memory" not in client.get(path).text
    assert "Unreviewed memory" not in client.get(prefix + "/activity").text


def test_connected_profile_uses_verified_insert_and_only_displays_reviewed_text(stories):
    from app import main

    prefix = ARCHIVES[-1][0]
    path = "/person/ident-joint"
    page = ContributionPage(stories.client.get(prefix + path))
    page.submit(stories.client, prefix + "/api/person/ident-joint/comment")
    (row,) = stories.rows
    assert row["data"]["community_id"] == B["id"] and row["status"] == "pending_unverified"
    assert "Unreviewed memory" not in stories.client.get(prefix + path).text
    row["data"].update(status="approved", value="Reviewed memory", author="Hidden byline")
    row["status"] = "approved"
    main._invalidate_annotations_cache()
    reviewed = stories.client.get(prefix + path)
    assert "Reviewed memory" in reviewed.text and "Hidden byline" not in reviewed.text
    assert "Reviewed memory" not in stories.client.get(path).text


@pytest.mark.parametrize("endpoint", ["submit", "guest-submit", "login-and-submit", "duplicate"])
def test_revocation_while_loading_annotations_precedes_even_cache_changes(visitor, monkeypatch, endpoint):
    from app import archive_scope, main

    client, rows, synced = visitor
    prefix = ARCHIVES[-1][0]
    root = prefix + "/api/annotations/"
    fields = story("b_only")
    if endpoint == "login-and-submit":
        assert client.post(root + "stash-and-login", data=fields).status_code == 200
        fields = {"email": "fixture@example.test", "password": "synthetic"}
    if endpoint == "duplicate":
        endpoint = "submit"
        assert client.post(root + endpoint, data=fields).status_code == 200
        (existing,) = rows.values()
        existing.pop("confirmations", None)
        synced.clear()
    before = deepcopy(rows)
    load = main._load_annotations

    def revoke_during_read():
        data = load()
        monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda community: set())
        archive_scope.invalidate()
        return data

    monkeypatch.setattr(main, "_load_annotations", revoke_during_read)
    response = client.post(root + endpoint, data=fields)
    assert response.status_code in (404, 503) and "hx-refresh" not in response.headers
    assert rows == before and not synced


def test_candidate_without_local_anchor_cannot_publish_or_receive_stories(visitor, monkeypatch):
    from app import main

    client, rows, synced = visitor
    person = main.load_registry()._identities["ident-joint"]
    monkeypatch.setitem(person, "candidate_ids", person["anchor_ids"])
    monkeypatch.setitem(person, "anchor_ids", [])
    rows["old"] = dict(
        target_type="identity",
        target_id="ident-joint",
        type="story",
        value="Withheld story",
        status="approved",
        community_id=A["id"],
    )
    page = client.get("/person/ident-joint")
    assert page.status_code == 200 and not ContributionPage(page).forms
    assert "Withheld story" not in page.text and "Withheld story" not in client.get("/activity").text
    fields = dict(story("ident-joint"), target_type="identity")
    assert client.post("/api/annotations/submit", data=fields).status_code == 404
    assert list(rows) == ["old"] and not synced


def test_denied_mutation_after_read_leaves_shared_snapshot_untouched(visitor, monkeypatch):
    from contextlib import contextmanager

    from app import archive_scope, main

    client, rows, synced = visitor
    loaded = False
    original = main._load_annotations

    def load():
        nonlocal loaded
        loaded = True
        return original()

    @contextmanager
    def deny_after_load(request, *, target_scope):
        yield not loaded

    monkeypatch.setattr(main, "_load_annotations", load)
    monkeypatch.setattr(archive_scope, "mutation_scope", deny_after_load)
    response = client.post("/api/annotations/submit", data=story("a_only"))
    assert loaded and response.status_code == 404
    assert not rows and not synced
