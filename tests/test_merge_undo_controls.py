"""An unbound request cannot reverse whichever protected receipt happens to be latest."""

from unittest.mock import Mock

from core.registry import IdentityRegistry


def test_missing_protected_token_links_to_the_survivor_before_attempting_undo(client, monkeypatch, auth_disabled):
    from app import identity_merge_store, main

    people = IdentityRegistry(sync_history=False)
    person = people.create_identity(["generated"], "fixture")
    monkeypatch.setattr(main, "load_registry", lambda: people)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    apply = Mock(side_effect=AssertionError("unbound undo reached the store"))
    monkeypatch.setattr(identity_merge_store, "undo", apply)
    answer = client.post(f"/api/identity/{person}/undo-merge")
    assert answer.status_code == 409
    assert f'/person/{person}#merge-undo-review' in answer.text
    assert "Review last merge" in answer.text
    apply.assert_not_called()
