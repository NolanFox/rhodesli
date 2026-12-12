"""Only a complete, unambiguous local pair can appear in account history."""

import json
import re

import pytest

from tests.test_archive_account import _annotation, account  # noqa: F401
from tests.test_archive_contract_people import ARCHIVES


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_merge_history_excludes_unchecked_fields_before_totals(account, prefix, own, foreign):
    target = f"ident-{own}"
    pair = {"target_id": target, "source_id": "ident-joint"}
    values = {
        "local": json.dumps(pair),
        "nested": json.dumps(dict(pair, other={"photo_id": f"{foreign}_only"})),
        "array": json.dumps(dict(pair, references=[{"identity_id": f"ident-{foreign}"}])),
        "extra": json.dumps(dict(pair, detail="extra-field-marker")),
        "duplicate": f'{{"source_id":"ident-{foreign}","source_id":"ident-joint","target_id":"{target}"}}',
        "wrong-target": json.dumps(dict(pair, target_id="ident-joint")),
        "wrong-source": json.dumps(dict(pair, source_id=f"ident-{foreign}")),
        "object-source": json.dumps(dict(pair, source_id={"photo_id": f"{foreign}_only"})),
        "missing": json.dumps({"target_id": target}),
        "malformed": "{",
    }
    account.db.rows["annotations"] = [
        _annotation(
            key,
            type="merge_suggestion",
            target_type="identity",
            target_id=target,
            community_id=f"{own}-id",
            value=value,
        )
        for key, value in values.items()
    ]

    response = account.client.get(prefix + "/my-contributions")
    assert response.status_code == 200
    assert "ident-joint" in response.text and target in response.text
    for marker in (f"{foreign}_only", f"ident-{foreign}", "extra-field-marker"):
        assert marker not in response.text
    assert response.text.count("Merge Suggestion") == 1
    assert re.findall(r"<p[^>]*>\s*(\d+)\s*</p>", response.text) == ["1", "0", "1", "0"]
