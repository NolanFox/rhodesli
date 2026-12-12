"""Date form round trips using only synthetic archive rows and temporary files."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from app import archive_scope, auth, main, supabase_data
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from tests.test_archive_contract_people import A, B, SCOPES, synthetic_archive


PHOTO = "b_only"
FORM = f"/api/photo/{PHOTO}/"
ESTIMATE = f"/tools/estimate?photo={PHOTO}"
LEFT, RIGHT = (f"/c/{archive['slug']}" for archive in (A, B))
BASE = dict(
    best_year_estimate=1911, estimated_decade=1910, probable_range=[1901, 1918], confidence="low", source="gemini"
)


@pytest.fixture
def dates(monkeypatch, tmp_path):
    db = FixtureClient(tmp_path)
    loader = main._load_date_labels
    client = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    communities = {c["slug"]: dict(c, privacy="public") for c in (A, B)}
    state = SimpleNamespace(
        client=client, user=main.get_current_user({}), owners=deepcopy(SCOPES), right=communities[B["slug"]],
        rows=db.store.rows("corrections_log"), backup=tmp_path / "corrections_log.json",
        model=deepcopy(BASE),
    )
    db.store.rows("date_labels").append({"photo_id": PHOTO, "data": state.model})
    for module in (main, auth):
        monkeypatch.setattr(module, "get_current_user", lambda sess: state.user)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_date_labels_cache", None)
    monkeypatch.setattr(main, "_load_date_labels", loader)
    monkeypatch.setattr(archive_scope, "_visibility", {})
    monkeypatch.setattr(supabase_data, "get_community_by_slug", communities.get)
    monkeypatch.setattr(supabase_data, "load_communities", lambda: list(communities.values()))
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: list(state.owners[cid]))
    yield state
    client.close()


def submit(dates, prefix=RIGHT, action="correct-date", year=1937):
    return dates.client.post(
        prefix + FORM + action, headers={"HX-Request": "true"}, data={"correction_year": str(year)}
    )


@pytest.mark.parametrize(
    "action,status,year,span,confidence",
    [("correct-date", "applied", 1937, [1935, 1939], "high"), ("confirm-date", "confirmed", 1911, [1901, 1918], "low")],
)
def test_review_survives_cold_read_without_backup(dates, action, status, year, span, confidence):
    reply = submit(dates, action=action)
    assert reply.status_code == 200 and ("Confirmed" if status == "confirmed" else "Verified") in reply.text
    hot = main._load_date_labels()[PHOTO]
    assert hot["source"] == "human" and hot["best_year_estimate"] == year
    assert hot["probable_range"] == span and hot["confidence"] == confidence
    assert hot["estimated_decade"] == year // 10 * 10 and "contributor_email" not in hot
    assert dates.model == main._date_labels_cache[PHOTO] == BASE
    (entry,) = json.loads(dates.backup.read_text())["corrections"]
    assert entry == dates.rows[0]["data"]
    assert entry["status"] == status and entry["old_value"]["year"] == 1911
    assert entry["community_id"] == B["id"] and entry["community_slug"] == B["slug"]
    dates.backup.unlink()
    dates.model.update(best_year_estimate=1948, probable_range=[1945, 1950])
    main._date_labels_cache = None
    assert main._load_date_labels()[PHOTO] == hot


def test_private_review_and_public_review_remain_separate(dates):
    dates.owners[A["id"]].add(PHOTO)
    # The public archive holds the original unqualified estimate. The second
    # archive can review its own copy without inheriting that evidence.
    main.load_photo_registry()._photos[PHOTO].update(community_id=A["id"], community_slug=A["slug"])
    dates.right["privacy"] = "private"
    assert "1911" in dates.client.get(LEFT + ESTIMATE).text
    assert submit(dates).status_code == 200
    assert "1937" in dates.client.get(RIGHT + ESTIMATE).text
    public = dates.client.get(LEFT + ESTIMATE)
    assert public.status_code == 200 and "1937" not in public.text and "1911" in public.text
    assert main._load_date_labels()[PHOTO] == BASE
    assert submit(dates, LEFT, year=1894).status_code == 200
    assert submit(dates, RIGHT, "confirm-date").status_code == 200
    assert [r["data"]["old_value"]["year"] for r in dates.rows] == [1911, 1911, 1937]
    main._date_labels_cache = None
    private = dates.client.get(RIGHT + ESTIMATE)
    assert private.status_code == 200 and "1937" in private.text and "1894" not in private.text
    dates.user = None
    assert dates.client.get(RIGHT + ESTIMATE).status_code == 404
    public = dates.client.get(LEFT + ESTIMATE)
    assert public.status_code == 200 and "1894" in public.text and "1937" not in public.text


@pytest.mark.parametrize("action", ["correct-date", "confirm-date"])
def test_non_admin_and_foreign_archive_cannot_publish(dates, action):
    assert submit(dates, LEFT, action).status_code == 404
    dates.user.is_admin = False
    assert submit(dates, RIGHT, action).status_code == 403
    assert not dates.rows and not dates.backup.exists()


def test_wrong_acknowledgement_cannot_verify_or_publish(dates, monkeypatch):
    execute = FixtureQuery.execute

    def wrong(query):
        if query._table == "corrections_log" and query._op == "insert":
            row = deepcopy(query._payload)
            row["data"]["community_id"] = A["id"]
            return FixtureResult([row])
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", wrong)
    reply = submit(dates)
    assert reply.status_code == 503 and "Verified" not in reply.text
    assert not dates.rows and not dates.backup.exists()
    assert main._load_date_labels()[PHOTO] == BASE


def test_incompatible_base_cannot_be_adopted_by_confirmation(dates):
    dates.owners[A["id"]].add(PHOTO)
    dates.model.update(community_id=B["id"], community_slug=B["slug"])
    reply = submit(dates, LEFT, "confirm-date")
    assert reply.status_code == 404 or (reply.status_code == 200 and "Label not found" in reply.text)
    assert not dates.rows and not dates.backup.exists()


@pytest.mark.parametrize(
    "change", [{"status": "pending"}, {"community_slug": A["slug"]}, {"contributor_type": "registered"}]
)
def test_only_matching_admin_decisions_are_replayed(dates, change):
    assert submit(dates).status_code == 200
    dates.rows[0]["data"].update(change)
    main._date_labels_cache = None
    response = dates.client.get(RIGHT + ESTIMATE)
    assert response.status_code == 200 and "1911" in response.text and "1937" not in response.text


def test_missing_review_history_cannot_confirm_an_older_estimate(dates, monkeypatch):
    assert submit(dates).status_code == 200
    execute = FixtureQuery.execute

    def failed(query):
        if query._table == "corrections_log" and query._op == "select":
            raise ConnectionError("synthetic outage")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", failed)
    reply = submit(dates, action="confirm-date")
    assert reply.status_code == 503 and "Confirmed" not in reply.text
    assert len(dates.rows) == 1


def test_append_merges_with_a_later_local_backup(dates, monkeypatch):
    original = main._save_corrections_log
    other = {"photo_id": "other", "field": "untouched"}

    def intervening_write(data):
        dates.backup.write_text(json.dumps({"schema_version": 1, "corrections": [other], "extra": True}))
        return original(data)

    monkeypatch.setattr(main, "_save_corrections_log", intervening_write)
    assert submit(dates).status_code == 200
    saved = json.loads(dates.backup.read_text())
    assert saved["extra"] and saved["corrections"] == [other, dates.rows[0]["data"]]
