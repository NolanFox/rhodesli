"""Offline profile route checks. Use the same synthetic fixtures as archive_round4."""

from contextlib import contextmanager
from copy import deepcopy

import pytest

from app import archive_scope, main
from app import identity_routes
from tests.test_zz_r3_access import GOOD, HX, w  # noqa: F401
from tests.acceptance.archive_round4 import PA, PB, lab  # noqa: F401


TARGET = "ident-b"
PROFILE = f"{PB}/api/identity/{TARGET}/"
BOTH = {"display_name": "  Edited fixture  ", "bio": "  Edited bio  "}
HEADERS = {**GOOD, **HX}


@pytest.fixture
def profile(lab, monkeypatch):
    """Keep both ownership checks real. Capture the row at save time, before storage projection."""
    lab.user = lab.admin
    lab.checks_at_entry = []
    lab.saves = []
    lab.revoke_at = None
    lab.save_ok = True
    real_scope = archive_scope.mutation_scope
    active = []

    @contextmanager
    def check(*args, **kwargs):
        target = kwargs.get("identities")
        lab.checks_at_entry.append(target)
        if lab.revoke_at == len(lab.checks_at_entry):
            archive_scope.invalidate()
        with real_scope(*args, **kwargs) as permitted:
            active.append((target, permitted))
            try:
                yield permitted
            finally:
                active.pop()

    def capture(registry, *, changed_ids):
        row = deepcopy(registry.get_identity(TARGET))
        lab.saves.append((list(active), set(changed_ids), row))
        return lab.save_ok

    monkeypatch.setattr(archive_scope, "mutation_scope", check)
    monkeypatch.setattr(main, "save_registry", capture)
    return lab


@pytest.mark.parametrize(
    "route,fields",
    [
        ("metadata", BOTH),
        ("metadata", {"display_name": BOTH["display_name"]}),
        ("metadata", {"bio": BOTH["bio"]}),
        ("rename", {"name": BOTH["display_name"]}),
    ],
)
def test_profile_saves_complete_edit_once(profile, route, fields):
    response = profile.c.post(PROFILE + route, data=fields, headers=HEADERS)
    assert response.status_code == 200
    assert profile.checks_at_entry == [(TARGET,)] * len(fields)
    assert len(profile.saves) == 1
    active, changed, row = profile.saves[0]
    assert active == [((TARGET,), True)] * len(fields)
    assert changed == {TARGET}
    if "bio" in fields:
        assert row["bio"] == "Edited bio" and "Edited bio" in response.text
    else:
        assert "bio" not in row
    if "display_name" in fields or "name" in fields:
        assert row["name"] == "Edited fixture" and "Edited fixture" in response.text
        main.log_user_action.assert_called_once()
        identity_routes._log_audit.assert_called_once()
    else:
        assert row["name"] == "Fixture Bravo"
        main.log_user_action.assert_not_called()
        identity_routes._log_audit.assert_not_called()
    if route == "metadata":
        assert f"Updated ({len(fields)} field" in response.text
        if "display_name" in fields:
            assert f"outerHTML:#name-{TARGET}" in response.text


def assert_unchanged(profile, before):
    registry = main.load_registry()
    assert (registry._identities, registry._history) == before
    assert not profile.saves and not profile.writes
    main.log_user_action.assert_not_called()
    identity_routes._log_audit.assert_not_called()


@pytest.mark.parametrize("step", [1, 2])
def test_profile_revocation_precedes_any_mutation(profile, step):
    registry = main.load_registry()
    before = deepcopy((registry._identities, registry._history))
    profile.revoke_at = step
    response = profile.c.post(PROFILE + "metadata", data=BOTH, headers=HEADERS)
    assert response.status_code == 404
    assert profile.checks_at_entry == [(TARGET,)] * step
    assert_unchanged(profile, before)


@pytest.mark.parametrize(
    "route,fields",
    [
        ("rename", {"name": "Fixture Bravo"}),
        ("metadata", {"display_name": "Fixture Bravo", "bio": "Discarded edit"}),
    ],
)
def test_profile_duplicate_does_not_disclose_foreign_identifier(profile, route, fields):
    profile.b["privacy"] = "private"
    registry = main.load_registry()
    before = deepcopy((registry._identities, registry._history))
    response = profile.c.post(f"{PA}/api/identity/ident-a/{route}", data=fields, headers=HEADERS)
    assert response.status_code == 400
    assert response.headers["HX-Retarget"] == "#toast-container"
    assert "name is unavailable" in response.text
    assert TARGET not in response.text and "(ID:" not in response.text
    assert_unchanged(profile, before)


def test_profile_failed_save_skips_success_and_route_audit(profile):
    profile.save_ok = False
    response = profile.c.post(PROFILE + "metadata", data=BOTH, headers=HEADERS)
    assert len(profile.saves) == 1
    assert response.status_code == 503 and "Updated (" not in response.text
    main.log_user_action.assert_not_called()
    identity_routes._log_audit.assert_not_called()
