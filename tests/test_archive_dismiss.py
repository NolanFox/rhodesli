"""Dismissal returns a UI fragment and never starts a recommendation or a lookup for another archive."""

import pytest

from tests.test_archive_contract_people import ARCHIVES, visitor


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("panel", ["neighbors", "rejected"])
def test_owned_panel_can_be_dismissed(visitor, prefix, own, foreign, panel):
    def close(iid):
        return visitor.get(f"{prefix}/api/identity/{iid}/{panel}/close", headers={"HX-Request": "true"})

    allowed = close(f"ident-{own}")
    assert allowed.status_code == 200
    assert "no-store" in allowed.headers["cache-control"]
    if panel == "neighbors":
        assert f'neighbors-loading-ident-{own}' in allowed.text
        assert "<img" not in allowed.text
    else:
        assert not allowed.content
    for other in (f"ident-{foreign}", "ident-dup", "missing"):
        denied = close(other)
        assert denied.status_code == 404 and denied.content == b""
        assert "location" not in denied.headers
