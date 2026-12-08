"""People page search understands surname spelling variants (photo-intel phase 2).

Before: /people?q=Capelluto matched only names literally containing "capelluto", while the
sidebar search (IdentityRegistry.search_identities) already expanded surname variants.
"""

from unittest.mock import MagicMock

import pytest
from starlette.testclient import TestClient

from app.main import app
from core.registry import IdentityRegistry, IdentityState, name_matches_term_sets, query_term_sets
from tests.test_people_name_filter import _make_identity, _mock_people_page_dependencies

PEOPLE = [
    _make_identity("id-1", "Leon Capeluto"),
    _make_identity("id-2", "Rica Capelouto"),
    _make_identity("id-3", "Esther Capuano"),
    _make_identity("id-4", "Albert Fox"),
    _make_identity("id-5", "Leon Hasson"),
]


@pytest.fixture
def registry():
    reg = MagicMock(spec=IdentityRegistry)
    reg.list_identities = lambda state=None: list(PEOPLE) if state in (None, IdentityState.CONFIRMED) else []
    reg.list_proposed_matches = MagicMock(return_value=[])
    return reg


def _people(registry, q):
    with _mock_people_page_dependencies(registry):
        html = TestClient(app).get(f"/people?q={q}").text
    return {i["identity_id"] for i in PEOPLE if f"/person/{i['identity_id']}" in html}


def test_variant_spelling_finds_the_whole_family(registry):
    found = _people(registry, "Capelluto")
    assert found == {"id-1", "id-2", "id-3"}


def test_multi_word_query_requires_every_word(registry):
    assert _people(registry, "Leon Capelluto") == {"id-1"}
    assert _people(registry, "Leon") == {"id-1", "id-5"}


def test_plain_substring_search_unchanged(registry):
    assert _people(registry, "Fox") == {"id-4"}
    assert _people(registry, "zzz") == set()


def test_helpers():
    sets = query_term_sets("Leon Capelluto")
    assert sets[0] == {"leon"} and "capeluto" in sets[1] and "capuano" in sets[1]
    assert name_matches_term_sets("Leon Capeluto", sets)
    assert not name_matches_term_sets("Rica Capeluto", sets)
    assert query_term_sets("") == []


def test_word_order_and_case_do_not_matter(registry):
    assert _people(registry, "capelluto LEON") == {"id-1"}
