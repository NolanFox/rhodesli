"""Independent round-two acceptance. Synthetic archives and in-process TestClient only."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import Mock
import html
import json
import re
import pytest

from tests.test_archive_contract_edges import archives
from tests.test_archive_account import account
from tests.test_archive_contract_events import _EventDB, _event
from tests.test_archive_contract_people import _EmptyDB, synthetic_archive
from tests.test_archive_contributions import story

A, B = "/c/rhodes", "/c/fox-family"
HX = {"HX-Request": "true", "HX-Current-URL": "http://testserver/c/fox-family/tools"}
FOREIGN = ("ident-b", "Fixture Bravo", "inbox_bravo", "fixture-b_only", "inbox_joint_b", "Fixture Collision")


# r2 (coordinator, frozen inline; NOT imported from campaign tests): tests 26/27 need the guarded story RPC.
# Connected setup: every annotations write must be a membership-guarded INSERT for the row's own archive;
# each guarded insert is recorded in `sync` exactly as the old sync spy recorded it. Ordinary syncs must be
# non-story. All test assertions are unchanged.
_CONNECTED = {"test_26_pending_fields", "test_27_login_replay_shared_person"}


def _connected_db(monkeypatch, tmp_path, sync):
    from app.fixture_supabase import FixtureClient, FixtureQuery
    from tests.test_archive_contract_people import SCOPES

    db = FixtureClient(tmp_path / "connected-store")
    db.store.rows("photos").extend(
        {"photo_id": pid, "path": f"fixture-{pid}.jpg"} for ids in SCOPES.values() for pid in ids
    )
    execute = FixtureQuery.execute

    def record(q):
        result = execute(q)
        if q._table == "annotations" and q._op != "select":
            assert q._op == "insert" and q._membership_guard, (q._op, getattr(q, "_membership_guard", None))
            for row in result.data:
                archive = row["data"]["community_id"]
                assert q._membership_guard == (archive, sorted(SCOPES[archive]))
                sync.append({row["annotation_id"]: row["data"]})
        return result

    monkeypatch.setattr(FixtureQuery, "execute", record)
    return db


def _connected_after(monkeypatch):
    from app import main, supabase_data
    from tests.test_archive_contract_people import A as ROW_A, B as ROW_B

    communities = {row["slug"]: dict(row, privacy="public") for row in (ROW_A, ROW_B)}
    monkeypatch.setattr(supabase_data, "get_community_by_slug", communities.get)
    monkeypatch.setattr(main, "DATA_SOURCE", "json")


def _non_story(sync):
    def other(delta):
        assert all(item.get("type") != "story" for item in delta.values()), delta
        sync.append(delta)

    return other



@pytest.fixture
def world(monkeypatch, tmp_path, request):
    from app import main, supabase_data, engagement_routes
    from importlib.util import find_spec

    rows, sync = {}, []
    connected = request.node.originalname in _CONNECTED
    db = _connected_db(monkeypatch, tmp_path, sync) if connected else _EmptyDB()
    client = synthetic_archive(monkeypatch, tmp_path, db)
    if connected:
        _connected_after(monkeypatch)
    monkeypatch.setattr(main, "_load_annotations", lambda: {"annotations": rows})
    monkeypatch.setattr(engagement_routes, "_annotations_cache", None)
    monkeypatch.setattr(supabase_data, "sync_annotations", _non_story(sync) if connected else sync.append)
    monkeypatch.setattr(
        main,
        "_load_relationship_graph",
        lambda: {
            "relationships": [
                dict(person_a="ident-" + s, person_b="ident-joint", type="parent_child", source="manual")
                for s in ("a", "b")
            ]
        },
    )
    monkeypatch.setattr(
        main,
        "_load_photo_locations",
        lambda: {
            k: dict(location_name="Town " + k, region="Area " + k, lat=1, lng=2, location_key=k)
            for k in ("a_only", "b_only", "hash_shared")
        },
    )
    monkeypatch.setattr(
        main,
        "_load_search_index",
        lambda: [
            {"photo_id": "a_only", "best_year_estimate": 1956},
            {"photo_id": "b_only", "best_year_estimate": 1908},
        ],
    )
    monkeypatch.setattr(main, "photos_path", tmp_path)
    keys = set()
    for k in ("a_only", "b_only"):
        name = f"fixture-{k}.jpg"
        (tmp_path / name).write_bytes(k.encode())
        keys.add("photos/" + name)
    if find_spec("app.archive_scope"):
        from app import archive_scope

        monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset(keys))
    monkeypatch.setattr("app.rate_limit.check_rate_limit", lambda *a, **k: True)

    async def login(*args):
        return {"id": "t-user", "email": "user@example.test"}, None

    monkeypatch.setattr(main, "login_with_supabase", login)
    monkeypatch.setattr(main, "get_oauth_url", lambda provider: "/fixture")
    return SimpleNamespace(c=client, rows=rows, sync=sync)


@pytest.mark.parametrize("kind", ["json", "form", "headers", "encoded-query", "cookie"])
@pytest.mark.parametrize("suffix", ["", "/partial"])
def test_01_photo_context(world, kind, suffix):
    path = A + "/photo/a_only" + suffix

    def request(iid):
        body = {"identity_id": iid}
        opts = {"headers": dict(HX)}
        suffix = ""
        if kind == "headers":
            opts["headers"] = list(HX.items()) + [("iDeNtiTy-Id", "ident-a"), ("IDENTITY-ID", iid)]
        elif kind == "encoded-query":
            suffix = "?ident%69ty_id=ident-a&identity_id=" + iid
        elif kind == "cookie":
            opts["headers"]["Cookie"] = "identity_id=ident-a; identity_id=" + iid
        else:
            opts["json" if kind == "json" else "data"] = body
        return world.c.request("GET", path + suffix, **opts)

    own, other = request("ident-a"), request("ident-b")
    assert own.status_code == 200 and ("context_identity_id=ident-a" if suffix else "Back to Fixture Alpha") in own.text
    assert other.status_code in (200, 400, 404) and not any(t in other.text for t in FOREIGN), (
        other.status_code,
        [t for t in FOREIGN if t in other.text],
        re.findall(r".{0,40}ident-b.{0,45}", other.text)[:2],
    )


@pytest.mark.parametrize("kind", ["json", "cookie", "nested", "query", "encoded-form", "header"])
def test_02_bulk(archives, client, auth_enabled, admin_user, kind):
    path = A + "/api/photos/bulk-update-source"
    form = dict(photo_ids='["a"]', source="ok")
    assert client.post(path, data=form).status_code == 200 and archives.registry.get_source("a") == "ok"
    archives.save.reset_mock()
    from app import main

    main._photo_cache, main._photo_id_aliases = archives.photos, archives.aliases
    form["source"] = "changed"
    kwargs = {"data": form, "headers": dict(HX)}
    if kind == "json":
        kwargs = {"json": dict(form, photo_ids='["a","b"]')}
    if kind == "nested":
        kwargs = {"json": dict(form, photo_ids=["a", {"photo_id": "b"}])}
    if kind == "cookie":
        kwargs["headers"]["Cookie"] = 'photo_ids=["b"]'
    if kind == "query":
        path += "?photo_ids=%5B%22a%22%5D&ph%6Fto_ids=%5B%22b%22%5D"
    if kind == "encoded-form":
        kwargs = {
            "content": "source=changed&photo_ids=%5B%22a%22%5D&photo%5Fids=%5B%22b%22%5D",
            "headers": {"Content-Type": "application/x-www-form-urlencoded"},
        }
    if kind == "header":
        kwargs["headers"] = [("Photo-Ids", '["a"]'), ("pHoTo-iDs", '["b"]')]
    r = client.post(path, **kwargs)
    assert (
        r.status_code,
        archives.registry.get_source("a"),
        archives.registry.get_source("b"),
        archives.save.call_count,
    ) == (404, "ok", "", 0)


def test_03_one_way_key_collision(world, monkeypatch, tmp_path):
    from app import main, supabase_data, archive_scope
    from core.photo_registry import PhotoRegistry

    reg = PhotoRegistry()
    key = main.generate_photo_id("abroad.jpg")
    for pid, name in [(key, "home.jpg"), ("inbox_foreign", "abroad.jpg"), ("inbox_ok", "ok.jpg")]:
        reg.register_photo(pid, name)
        (tmp_path / name).write_bytes(name.encode())
    monkeypatch.setattr(main, "load_photo_registry", lambda: reg)
    monkeypatch.setattr(main, "load_embeddings_for_photos", dict)
    monkeypatch.setattr(main, "_photo_cache", None)
    monkeypatch.setattr(
        supabase_data,
        "load_photos_for_community",
        lambda cid: [key, "inbox_ok"] if cid == "a-id" else ["inbox_foreign"],
    )
    monkeypatch.setattr(
        archive_scope, "PUBLIC_MEDIA", frozenset({"photos/abroad.jpg", "photos/home.jpg", "photos/ok.jpg"})
    )
    main._build_caches_impl()
    assert world.c.get(A + "/photos/ok.jpg").content == b"ok.jpg"
    assert all(
        world.c.get(A + path).status_code == 404
        for path in ("/api/photo/" + key, "/photos/abroad.jpg", "/api/photo/inbox_foreign", "/photos/home.jpg")
    )


def test_04_face_conflict_from_durable_row(world):
    from app import main

    path = A + "/api/photo/a_only"
    assert "inbox_alpha" in world.c.get(path).text
    main.load_photo_registry()._photos["b_only"]["face_ids"].add("inbox_alpha")
    r = world.c.get(path)
    assert "inbox_joint_a" in r.text and "inbox_alpha" not in r.text and "ident-a" not in r.text


@pytest.mark.parametrize("kind", ["cookie", "json", "form", "header"])
def test_05_back_writer(archives, client, auth_enabled, admin_user, kind):
    path = A + "/api/photo/a/metadata"
    assert client.post(path, data={"back_image": "a2.jpg"}).status_code == 200
    assert archives.registry._photos["a"]["back_image"] == "a2.jpg"
    archives.save.reset_mock()
    args = {"data": {"caption": "also edited"}}
    if kind == "json":
        args = {"json": {"back_image": " b.jpg "}}
    elif kind == "form":
        args["data"]["back_image"] = "dir/b.jpg"
    else:
        args["headers"] = {"Cookie": "back_image=b.jpg"} if kind == "cookie" else {"Back-Image": "b.jpg"}
    r = client.post(path, **args)
    assert r.status_code == 404 and archives.registry._photos["a"]["back_image"] == "a2.jpg"
    archives.save.assert_not_called()


def test_06_back_conflict(archives, client, monkeypatch):
    from app import archive_scope

    name = "separate.jpg"
    (archives.raw / name).write_bytes(b"reverse")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope.PUBLIC_MEDIA | {"photos/" + name})
    group = "/api/photo/a/media-group"
    archives.registry.set_metadata("a", {"back_image": name})
    assert name in client.get(group).text and client.get("/photos/" + name).content == b"reverse"
    archives.registry.set_metadata("b", {"back_image": name})
    assert name not in client.get(group).text and client.get("/photos/" + name).status_code == 404


def test_07_raw_nested_group(world):
    from app import main

    main._photo_cache["a_only"]["media_group_id"] = "b_only"
    r = world.c.get(A + "/api/photo/a_only/media-group")
    assert r.status_code == 200 and "a_only" in r.text and "b_only" not in r.text


def test_08_ambiguous_crop(archives, client, monkeypatch):
    from app import archive_scope

    name = "family_19.00_0.jpg"
    (archives.static / "crops" / name).write_bytes(b"picture")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope.PUBLIC_MEDIA | {"crops/" + name})
    archives.registry.register_face("a", "a.jpg", "family:face0")
    url = "/static/crops/" + name
    assert client.get(url).content == b"picture"
    archives.registry.register_face("b", "b.jpg", "family_19.00_0")
    assert [client.get(p + url).status_code for p in (A, "/c/second")] == [404, 404]


def test_09_local_media(archives, client, monkeypatch):
    from app import main, supabase_data, archive_scope
    from core import storage

    monkeypatch.setattr(main, "_get_community_photo_ids", lambda _: None)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setenv("DATA_SOURCE", "json")
    monkeypatch.setattr(storage, "is_r2_mode", lambda: True)
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", "https://storage.invalid")

    def url(pid):
        return client.get("/api/photo/" + pid).json()["photo_url"]

    assert url("a").startswith("https://storage.invalid/")
    monkeypatch.setenv("RHODESLI_PUBLIC_MEDIA", '["photos/a.jpg",true]')
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope._published())
    assert not archive_scope.PUBLIC_MEDIA
    assert "storage.invalid" not in url("a") and client.get("/photos/a.jpg").status_code == 404
    assert "storage.invalid" not in url("private")


@pytest.mark.parametrize("name", ["js/extra.js", "uploads/memorial.css", "uploads/portrait.png"])
def test_10_chrome(archives, client, name):
    file = archives.static / name
    file.parent.mkdir(exist_ok=True)
    file.write_bytes(b"fixture-private")
    assert client.head("/static/style.css").status_code == 200
    for prefix in ("/static/", "/"):
        r = client.get(A + prefix + name, headers={"Range": "bytes=2-5"})
        assert r.status_code == 404 and not r.content and "etag" not in r.headers


def interleave(monkeypatch, obj, attr, request, middle, *, after=True):
    """Pause the first real request only. The caller can invalidate and issue another request."""
    before, resume = Event(), Event()
    original = getattr(obj, attr)

    def pause(*a, **kw):
        if before.is_set():
            return original(*a, **kw)
        if after:
            out = original(*a, **kw)
        before.set()
        assert resume.wait(8)
        return out if after else original(*a, **kw)

    monkeypatch.setattr(obj, attr, pause)
    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(request)
        try:
            if not before.wait(5):
                pytest.fail("no interleave: " + str(result.result(timeout=1)))
            middle()
        finally:
            resume.set()
        return result.result(timeout=5)


def test_11_membership_in_flight(world, monkeypatch):
    from app import main, supabase_data

    owners = ["a_only"]
    monkeypatch.setattr(
        supabase_data, "load_photos_for_community", lambda cid: list(owners) if cid == "a-id" else ["b_only"]
    )

    def revoke():
        owners.clear()
        maps = main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache
        main._invalidate_all_caches()
        main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache = maps
        assert world.c.get(B + "/api/photo/b_only").status_code == 200
        assert world.c.get(A + "/api/photo/a_only").status_code == 404

    read = lambda: world.c.get(A + "/api/photo/a_only")
    old = interleave(monkeypatch, supabase_data, "load_photos_for_community", read, revoke)
    assert old.status_code in (404, 503) and read().status_code == 404


def test_12_parallel_refresh_no_clear(world, monkeypatch):
    from app import supabase_data

    owners = ["a_only"]
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda _: list(owners))
    read = lambda: world.c.get(A + "/api/photo/a_only")

    def newer():
        owners.clear()
        assert read().status_code == 404

    older = interleave(monkeypatch, supabase_data, "load_photos_for_community", read, newer)
    following = read()
    assert following.status_code == 404, (older.status_code, following.status_code)


def test_13_independent_expiry(world, monkeypatch):
    from app import main, supabase_data

    assert world.c.get(B + "/api/photo/b_only").status_code == 200
    main._community_membership_times["b-id"] -= main._COMMUNITY_IDS_CACHE_TTL + 2
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: ["a_only"] if cid == "a-id" else [])
    assert world.c.get(A + "/api/photo/a_only").status_code == 200
    assert world.c.get(B + "/api/photo/b_only").status_code == 404


@pytest.mark.parametrize("route", ["metadata", "collection", "source", "back-transcription", "bulk"])
def test_14_late_move(archives, client, auth_enabled, admin_user, monkeypatch, route):
    from app import main, archive_scope

    prop = {
        "metadata": "caption",
        "collection": "collection",
        "source": "source",
        "bulk": "source",
        "back-transcription": "back_transcription",
    }[route]
    path = A + "/api/photo/a/" + route if route != "bulk" else A + "/api/photos/bulk-update-source"

    def post(value):
        data = {prop: value}
        if route == "bulk":
            data["photo_ids"] = '["a"]'
        return client.post(path, data=data)

    assert post("before").status_code == 200 and archives.save.call_count == 1
    assert archives.registry._photos["a"][prop] == "before"
    main._photo_cache, main._photo_id_aliases = archives.photos, archives.aliases
    archives.save.reset_mock()

    def move():
        archives.membership["first"].remove("a")
        archives.membership["second"].add("a")
        archive_scope.invalidate()
        assert client.get(A + "/api/photo/a").status_code == 404
        assert client.get(A + "/api/photo/a2").status_code == 200

    r = interleave(monkeypatch, main, "_check_admin", lambda: post("late"), move)
    row = archives.registry._photos["a"]
    assert archives.save.call_count == 0 and "late" not in str(row), (
        r.status_code,
        archives.save.call_count,
        row.get(prop),
    )


@pytest.mark.parametrize("path", ["/tools/search", "/api/photos/more"])
def test_15_read_post_interleave(world, monkeypatch, path):
    from app import archive_scope, nl_query_executor, browse_routes

    obj, field = (
        (nl_query_executor, "execute_scoped_query") if "search" in path else (browse_routes, "_build_photo_cards")
    )

    def read():
        return world.c.post(B + path, data={"q": "Find Fixture"} if "search" in path else {"page": "1"}, headers=HX)

    marker = "Fixture Bravo" if "search" in path else "fixture-b_only"
    assert marker in read().text

    def bump():
        archive_scope.invalidate()
        assert world.c.get(A + "/api/photo/a_only").status_code == 200

    r = interleave(monkeypatch, obj, field, read, bump)
    assert r.status_code == 503 and marker not in r.text


@pytest.mark.parametrize(
    "signal",
    [
        "local",
        "client",
        "conflict",
        "runtime",
        "mixed-case",
        "empty-source",
        "db",
        "fixture",
        "url",
        "empty-url",
        "imported-url",
        "service-key",
        "railway",
    ],
)
def test_16_json_boundary(world, monkeypatch, signal):
    from app import main, auth, supabase_data

    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setenv("DATA_SOURCE", "json")
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: None)
    if signal != "client":
        monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    if signal == "runtime":
        monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    if signal == "imported-url":
        monkeypatch.setattr(auth, "SUPABASE_URL", "https://fixture.invalid")
    fields = {
        "db": ("DATABASE_URL", "offline"),
        "fixture": ("RHODESLI_FIXTURE_DIR", "offline"),
        "url": ("SUPABASE_URL", " "),
        "empty-url": ("SUPABASE_URL", ""),
        "mixed-case": ("DATA_SOURCE", "JSON"),
        "empty-source": ("DATA_SOURCE", ""),
        "conflict": ("DATA_SOURCE", "postgres"),
        "service-key": ("SUPABASE_SERVICE_ROLE_KEY", "placeholder"),
        "railway": ("RAILWAY_ENVIRONMENT", "test"),
    }
    if signal in fields:
        monkeypatch.setenv(*fields[signal])
    result = world.c.get("/api/photo/b_only")
    if signal == "local":
        assert result.status_code == 200 and "Fixture Bravo" in result.text
    else:
        assert result.status_code == 404 and "Fixture Bravo" not in result.text, (signal, result.status_code)


@pytest.mark.parametrize("signal", ["client-only", "database-url", "postgres", "fixture"])
def test_17_draft_preview(monkeypatch, tmp_path, signal):
    from app import main, event_routes, auth

    db = _EventDB()
    db.rows["life_events"] = [_event("draft", "LegacyDraft"), _event("linked", "OpenLinked")]
    db.rows["event_photos"] = [dict(event_id="linked", photo_id="a_only")]
    c = synthetic_archive(monkeypatch, tmp_path, db)
    for m in main, event_routes, auth:
        monkeypatch.setattr(m, "is_auth_enabled", lambda: False)
    if signal == "database-url":
        monkeypatch.setenv("DATABASE_URL", "offline")
    if signal == "postgres":
        monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    if signal == "fixture":
        monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path))
    page = c.get(A + "/events")
    assert "OpenLinked" in page.text
    detail = c.get(A + "/events/draft")
    assert (detail.status_code, "LegacyDraft" in page.text) == (404, False)


@pytest.fixture
def events(monkeypatch, tmp_path):
    from tests.test_archive_contract_events import _Query

    class Writable(_Query):
        operation = None

        def insert(self, row):
            self.operation = "add"
            self.row = dict(row)
            return self

        def delete(self):
            self.operation = "remove"
            return self

        def execute(self):
            if self.operation == "add":
                if self.table == "life_events":
                    self.row["id"] = "fresh"
                self.db.rows[self.table].append(self.row)
                return SimpleNamespace(data=[self.row])
            if self.operation == "remove":
                for row in self.rows:
                    self.db.rows[self.table].remove(row)
                return SimpleNamespace(data=self.rows)
            return super().execute()

    db = _EventDB()
    db.table = lambda table: Writable(db, table)
    db.rows["life_events"] = [
        dict(_event("owned", "Local"), created_by="archive:v1:a-id:owner@example.test"),
        dict(_event("other", "Other"), created_by="archive:v1:b-id:owner@example.test"),
    ]
    db.rows["event_photos"] = [dict(event_id="owned", photo_id="a_only"), dict(event_id="other", photo_id="b_only")]
    return synthetic_archive(monkeypatch, tmp_path, db, admin=True), db.rows


def test_18_lifecycle(events):
    c, rows = events
    root = "/api/events"
    r = c.post(B + root, data=dict(title="Trip", event_type="other", event_year="1941", created_by="wrong"))
    assert "event-created" in r.text and rows["life_events"][-1]["created_by"].startswith("archive:v1:b-id:")
    assert c.get(B + "/events/fresh").status_code == 200 and c.get(A + "/events/fresh").status_code == 404
    for kind, field, own, foreign in [
        ("photos", "photo_id", "b_only", "a_only"),
        ("participants", "identity_id", "ident-b", "ident-a"),
    ]:
        p = root + "/fresh/" + kind
        before = list(rows["event_" + kind])
        assert c.post(A + p, data={field: foreign}).status_code == 404
        assert c.post(B + p, json={field: foreign}).status_code == 404
        assert rows["event_" + kind] == before
        assert c.post(B + p, json={field: own}).status_code == 200
        assert rows["event_" + kind][-1][field] == own
        assert c.delete(A + p + "/" + own).status_code == 404
        assert c.delete(B + p + "/" + foreign).status_code == 404
        assert rows["event_" + kind][-1][field] == own
        assert c.delete(B + p + "/" + own).status_code == 200 and rows["event_" + kind] == before
        assert c.get(B + "/events/fresh").status_code == 200 and c.get(A + "/events/fresh").status_code == 404


@pytest.mark.parametrize("kind", ["cookie", "repeat", "mixed", "json", "nested", "path", "duplicate-json"])
def test_19_link_operands(events, kind):
    c, rows = events
    url = A + "/api/events/owned/participants"
    data = {"identity_id": "ident-a"}
    args = {"headers": dict(HX), "data": data}
    if kind == "cookie":
        args["headers"]["Cookie"] = "identity_id=ident-b"
    if kind == "repeat":
        args["data"] = {"identity_id": ["ident-a", "ident-b"]}
    if kind == "mixed":
        args["headers"]["iDenTIty-ID"] = "ident-b"
    if kind == "json":
        args = {"json": {"identity_id": "ident-b"}}
    if kind == "nested":
        args = {"json": {"identity_id": {"identity_id": "ident-b"}}}
    if kind == "path":
        url = url.replace("/owned/", "/oth%65r/") + "?event_id=owned"
    if kind == "duplicate-json":
        args = {
            "content": '{"identity_id":"ident-a","identity_id":"ident-b"}',
            "headers": {"Content-Type": "application/json"},
        }
    r = c.post(url, **args)
    assert r.status_code == 404 and rows["event_participants"] == []
    assert c.post(A + "/api/events/owned/participants", json=data).status_code == 200
    assert rows["event_participants"] == [dict(identity_id="ident-a", event_id="owned", role="attendee")]


@pytest.mark.parametrize("method", ["link", "unlink"])
def test_20_move_during_event_write(events, monkeypatch, method):
    from app import main, archive_scope

    c, rows = events
    p = A + "/api/events/owned/participants"
    link = dict(event_id="owned", identity_id="ident-a", role="attendee")
    if method == "unlink":
        rows["event_participants"].append(link)
    before = list(rows["event_participants"])

    def request():
        if method == "link":
            return c.post(p, data={"identity_id": "ident-a"})
        return c.delete(p + "/ident-a")

    def revoked():
        rows["event_photos"][0]["photo_id"] = "b_only"
        # Retire A's evidence for both this participant and event.
        monkeypatch.setattr(
            main,
            "_get_community_registry_photo_ids",
            lambda comm: {"b_only", "a_only"} if comm["id"] == "b-id" else set(),
        )
        archive_scope.invalidate()
        assert c.get(A + "/events/owned").status_code == 404
        assert c.get(B + "/events/owned").status_code == 200

    r = interleave(monkeypatch, main, "_check_admin", request, revoked)
    assert rows["event_participants"] == before, (method, r.status_code, r.text)


def test_21_telemetry(world, monkeypatch):
    from app import main, page_routes

    monkeypatch.setattr(main, "SYNC_API_TOKEN", "test-only")
    monkeypatch.setattr(main, "_ping_supabase", lambda: "not_configured")
    monkeypatch.setattr(page_routes, "health", lambda: {"identities": 6, "photos": 7})
    one = [("Authorization", "Bearer test-only")]
    duplicate = one + [("Authorization", "Bearer other")]
    assert world.c.get("/health", headers=one).json()["identities"] == 6
    assert world.c.get("/api/sync/status", headers=one).json()["confirmed"] == 4
    for method, p, h in [("GET", B, one), ("POST", "", one), ("GET", "", duplicate)]:
        r = world.c.request(method, p + "/health", headers=h)
        assert r.json()["identities"] is None and r.json()["photos"] is None
    assert world.c.get("/api/sync/status", headers=duplicate).status_code == 401
    assert world.c.head(B + "/api/sync/status", headers=one).status_code == 404


# Each restored GET includes an independent control. Change only the other archive.
RESTORED = {
    "/activity": ("", 200, "LocalPublished"),
    "/api/estimate/photos": ("?page=0", 200, "fixture-a_only"),
    "/api/notifications/count": ("?target=sidebar", 401, ""),
    "/api/tree/data": ("?people=ident-a%2Cident-joint", 200, '"last name":"Alpha"'),
    "/api/tree/expand": ("?person_id=ident-joint&direction=parents", 200, '"last name":"Alpha"'),
    "/api/tree/search": ("?q=Fixture", 200, "Fixture Alpha"),
    "/compare": ("?person_id=ident-a", 302, "/tools/compare"),
    "/connect": ("?person_a=ident-a&person_b=ident-joint", 200, "Fixture Alpha"),
    "/estimate": ("?photo=a_only", 302, "/tools/estimate"),
    "/facecompare": ("", 301, "/tools/compare"),
    "/map": ("?people=ident-joint", 200, "Town a_only"),
    "/my-contributions": ("", 303, "/login"),
    "/notifications": ("?partial=1", 401, ""),
    "/sitemap.xml": ("", 200, "/c/rhodes/photo/a_only"),
    "/tools/compare": ("?person_id=ident-joint", 200, "fixture-a_only"),
    "/tools/estimate": ("?photo=a_only", 200, "fixture-a_only"),
    "/tree": ("?person=ident-a", 200, "Fixture Alpha"),
}


@pytest.mark.parametrize("path", list(RESTORED))
def test_22_differential(world, path, monkeypatch):
    from app import main

    q, status, marker = RESTORED[path]
    world.rows["a"] = dict(
        target_type="photo", target_id="a_only", status="approved", type="story", value="LocalPublished"
    )
    world.rows["b"] = dict(world.rows["a"], target_id="b_only", value="RemotePublished", community_id="b-id")

    def snapshot():
        r = world.c.get(A + path + q)
        loc = r.headers.get("location", "")
        assert r.status_code == status and marker in (loc or r.text), (path, r.status_code, loc)
        if status == 401:
            assert not r.content
        if loc:
            assert loc.startswith("/") and not loc.startswith("//")
        blocked = (
            *FOREIGN,
            "RemotePublished",
            "b_only",
            "hash_shared",
            "/api/admin/",
            'href="/admin/',
            'hx-post="/api/identity/',
            "Mark all as read",
            "/api/compare/execute",
        )
        assert not [v for v in blocked if v in r.text + loc]
        return loc, r.text

    before = snapshot()
    del world.rows["b"]
    reg = main.load_registry()
    reg._identities.pop("ident-b")
    main._photo_cache.pop("b_only")
    main.load_photo_registry()._photos.pop("b_only")
    after = snapshot()
    if before != after:
        import difflib

        changes = [s[:170] for s in difflib.unified_diff(before[1].splitlines(), after[1].splitlines(), n=0)]
        pytest.fail(str((path, before[0], after[0], changes[:8])))


@pytest.mark.parametrize("path", ["/compare", "/estimate", "/facecompare", "/my-contributions"])
def test_23_redirect_destinations(world, path):
    terminal = (
        "/login" if path == "/my-contributions" else B + "/tools/" + ("estimate" if path == "/estimate" else "compare")
    )
    r = world.c.get(
        B + path,
        params={
            "next": "//outside.invalid/archive",
            "return_url": "https://outside.invalid/",
            "redirect": A + "/people",
        },
        headers={**HX, "X-Forwarded-Host": "outside.invalid"},
    )
    assert r.is_redirect and r.headers["location"] == terminal and "hx-redirect" not in r.headers
    t = world.c.get(terminal)
    assert t.status_code == 200 and (
        "fixture-b_only" in t.text if terminal != "/login" else "password" in t.text.lower()
    )


@pytest.mark.parametrize(
    "path",
    [
        "/compare",
        "/estimate",
        "/facecompare",
        "/tools/compare",
        "/tools/estimate",
        "/tree",
        "/map",
        "/activity",
        "/api/tree/search",
    ],
)
def test_24_trailing_slash(world, path):
    r = world.c.get(B + path + "/", headers=HX)
    assert r.status_code in (200, 301, 302, 307, 308)
    if r.is_redirect:
        u = urlsplit(r.headers["location"])
        assert u.netloc in ("", "testserver")
        terminal = world.c.get(u.path, follow_redirects=True)
        assert u.path.startswith(B + "/"), (
            path,
            r.status_code,
            u.path,
            terminal.status_code,
            "fixture-a_only" in terminal.text,
            "Fixture Alpha" in terminal.text,
        )
        r = terminal
    assert r.status_code == 200 and "fixture-a_only" not in r.text


@pytest.mark.parametrize("path", ["/compare", "/estimate", "/tree"])
def test_25_slash_authority(world, path):
    r = world.c.get(B + path + "/", headers={"Host": "outside.invalid", "HX-Request": "true"})
    assert not any(
        urlsplit(r.headers.get(k, "")).netloc == "outside.invalid" for k in ("location", "hx-redirect", "hx-location")
    ), (r.status_code, r.headers.get("location"))


@pytest.mark.parametrize("endpoint", ["submit", "guest-submit", "stash-and-login"])
def test_26_pending_fields(world, endpoint):
    path = B + "/api/annotations/" + endpoint
    own = story("b_only")
    for fields in (
        {"json": own},
        {"json": dict(own, target_id={"photo_id": "a_only"})},
        {"data": dict(own, community_id="a-id")},
        {"data": dict(own, value=["a", "b"])},
        {"data": dict(own, reason=" face_tag:inbox_alpha ")},
        {"data": own, "headers": {"TaRgEt-ID": "a_only"}},
        {"data": own, "headers": {"Cookie": "value=changed"}},
        {"data": dict(own, annotation_type="name_suggestion")},
        {"data": dict(own, target_id="a_only")},
    ):
        assert world.c.post(path, **fields).status_code == 404, fields
    assert not world.sync and not world.rows
    r = world.c.post(path, files={k: (None, v) for k, v in own.items()}, headers=HX)
    assert r.status_code == 200
    if endpoint == "stash-and-login":
        assert not world.sync and not world.rows and B + "/api/annotations/login-and-submit" in r.text
    else:
        row = next(iter(world.rows.values()))
        assert len(world.sync) == 1 and (row["community_id"], row["status"], row["target_id"]) == (
            "b-id",
            "pending_unverified",
            "b_only",
        )


def test_27_login_replay_shared_person(world):
    storydata = dict(story("ident-joint"), target_type="identity")
    base = "/api/annotations/"
    login = base + "login-and-submit"
    creds = {"email": "user@example.test", "password": "fixture"}
    assert world.c.post(B + login, data=creds).status_code == 404
    assert world.c.post(B + base + "stash-and-login", data=storydata).status_code == 200
    assert world.c.post(A + login, data=creds).status_code == 404
    assert world.c.post(B + login, data=dict(creds, role="admin")).status_code == 404
    assert not world.rows and not world.sync
    r = world.c.post(B + login, data=creds, headers=HX)
    assert r.status_code == 200 and r.headers.get("hx-refresh") == "true"
    assert len(world.sync) == 1 and len(world.rows) == 1
    row = next(iter(world.rows.values()))
    assert (row["target_id"], row["status"], row["community_id"]) == ("ident-joint", "pending", "b-id")
    assert world.c.post(B + login, data=creds).status_code == 404


@pytest.mark.parametrize("endpoint", ["submit", "guest-submit"])
def test_28_move_before_pending_save(world, monkeypatch, endpoint):
    from app import main, archive_scope

    def moved():
        monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: set())
        archive_scope.invalidate()
        assert world.c.get(A + "/api/photo/a_only").status_code == 404

    def submit():
        return world.c.post(A + "/api/annotations/" + endpoint, data=story("a_only"))

    r = interleave(monkeypatch, main, "_load_annotations", submit, moved)
    assert not world.sync and not world.rows, (r.status_code, len(world.sync))


def test_29_cross_archive_save_projection(monkeypatch, tmp_path):
    """Keep real save, projection and upsert. Replace only the final table transport."""
    from app import main

    db = _EmptyDB()
    c = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "log_user_action", Mock())
    tables = {"photos": {"b_only": {"collection": "Newer B"}}, "photo_faces": {}}

    class Table:
        def __init__(self, name):
            self.name = name

        def upsert(self, items):
            self.items = items
            return self

        def execute(self):
            for row in self.items:
                tables[self.name].setdefault(row.get("face_id", row["photo_id"]), {}).update(row)
            return SimpleNamespace(data=self.items)

    monkeypatch.setattr(db, "table", Table)
    r = c.post(A + "/api/photo/a_only/collection", data={"collection": "Edited A"})
    assert r.status_code == 200 and tables["photos"]["a_only"]["collection"] == "Edited A"
    assert tables["photos"]["b_only"]["collection"] == "Newer B" and "inbox_bravo" not in tables["photo_faces"], (
        tables["photos"]["b_only"]["collection"],
        sorted(tables["photos"]),
        sorted(tables["photo_faces"]),
    )


@pytest.mark.parametrize(
    "path",
    [
        "/activity",
        "/api/estimate/photos",
        "/api/tree/data",
        "/api/tree/expand",
        "/api/tree/search",
        "/connect",
        "/map",
        "/sitemap.xml",
        "/tools/compare",
        "/tools/estimate",
        "/tree",
        "/photos/fixture-a_only.jpg",
        "/photo/a_only/download",
        "/api/photo/a_only",
    ],
)
def test_30_private_community(world, path, monkeypatch):
    from tests.test_archive_contract_people import A as community

    world.rows["a"] = dict(
        target_type="photo", target_id="a_only", status="approved", type="story", value="LocalPublished"
    )
    query = RESTORED.get(path, ("",))[0]
    marker = RESTORED.get(path, ("", "", "a_only"))[2]

    def visit():
        return world.c.get(A + path + query)

    monkeypatch.setitem(community, "privacy", "public")
    assert marker in visit().text
    monkeypatch.setitem(community, "privacy", "private")
    monkeypatch.setitem(community, "is_personal", True)
    r = visit()
    assert marker not in r.text and "ident-a" not in r.text and "a_only" not in r.text, (path, r.status_code, marker)


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_31_slash_terminal(world, method):
    if method == "GET":
        r = world.c.get(B + "/tools/compare/", follow_redirects=True)
        assert r.status_code == 200 and "fixture-b_only" in r.text, (r.url.path, "fixture-a_only" in r.text)
    else:
        params = dict(story("ident-joint"), target_type="identity")
        r = world.c.post(B + "/api/annotations/submit/", data=params, headers=HX, follow_redirects=True)
        owners = [row["community_id"] for row in world.rows.values()]
        assert not owners or owners == ["b-id"], (r.status_code, r.url.path, owners)


@pytest.mark.parametrize("path", ["/activity", "/person/ident-joint"])
def test_32_legacy_shared(world, path):
    world.rows["a"] = dict(
        target_type="identity",
        target_id="ident-joint",
        type="story",
        status="approved",
        value="OwnedMarker",
        community_id="a-id",
    )
    world.rows["unknown"] = dict(
        target_type="identity", target_id="ident-joint", type="story", status="approved", value="UnattributedMarker"
    )
    world.rows["b"] = dict(world.rows["a"], value="ExplicitForeign", community_id="b-id")
    a, b = world.c.get(A + path), world.c.get(B + path)
    assert a.status_code == b.status_code == 200
    markers = ["OwnedMarker", "ExplicitForeign", "UnattributedMarker"]
    actual = [[t for t in markers if t in r.text] for r in [a, b]]
    assert actual == [["OwnedMarker"], ["ExplicitForeign"]], actual


def test_33_account_nested(account):
    from tests.test_archive_account import _notice

    account.db.rows["notifications"] = [_notice("local", photo_id="a_only"), _notice("other", photo_id="b_only")]
    base = dict(
        target_type="identity",
        target_id="ident-a",
        status="pending",
        type="merge_suggestion",
        submitted_at="2026-01-01",
        submitted_by="viewer@example.test",
        community_id="a-id",
    )

    def entry(id, src, **extra):
        fields = {"target_id": "ident-a", "source_id": src, **extra}
        return {"annotation_id": id, "data": dict(base, annotation_id=id, value=json.dumps(fields))}

    account.db.rows["annotations"] = [
        entry("positive", "ident-joint"),
        entry("negative", "ident-b"),
        entry("nested", "ident-joint", other={"photo_id": "b_only"}),
    ]
    c = account.client
    n = c.get(A + "/notifications")
    assert "Title local" in n.text and "Title other" not in n.text and "1 unread" in n.text
    assert re.search(r">\s*1\s*</span>", c.get(A + "/api/notifications/count").text)
    r = c.get(A + "/my-contributions")
    assert "ident-joint" in r.text and "ident-b" not in r.text
    assert "b_only" not in r.text


def test_34_rendered_journey(world, monkeypatch, tmp_path):
    """Read the DOM in offline Chromium and follow its own URLs using the same visitor session."""
    from playwright.sync_api import sync_playwright
    from app import main, archive_scope

    mount = next(route.app for route in main.app.routes if route.path == "/static")
    (tmp_path / "crops").mkdir()
    keys = set(archive_scope.PUBLIC_MEDIA)
    for fid in main._face_to_photo_cache:
        key = "crops/" + fid + ".jpg"
        (tmp_path / key).write_bytes(fid.encode())
        keys.add(key)
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset(keys))
    monkeypatch.setattr(mount, "directory", str(tmp_path))
    monkeypatch.setattr(mount, "all_directories", [str(tmp_path)])
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(offline=True)
            page.route("**/*", lambda route: route.abort())
            tabs = {}

            def visit(url):
                assert url.startswith(B + "/"), url
                r = world.c.get(url)
                assert r.status_code == 200 and not any(
                    t in r.text for t in ["ident-a", "fixture-a_only", "Fixture Alpha"]
                )
                page.set_content(r.text, wait_until="domcontentloaded")
                tabs[url] = page.locator(
                    'form[hx-post*="/api/annotations/"],form[action*="/api/annotations/"],form:has([name="annotation_type"])'
                ).count()
                return r.text

            def link(suffix):
                anchor = page.locator('a[href^="' + B + suffix + '"]').first
                assert anchor.count() == 1, suffix
                return anchor.get_attribute("href")

            visit(B + "/")
            assert page.get_by_role("main").count() == page.locator("#main-content").count() == 1
            assert page.locator('a[href="#main-content"]').count() == 1
            assert "Fixture Bravo" in visit(link("/people"))
            assert "Fixture Bravo" in visit(link("/person/ident-b"))
            assert page.locator('a[href$="#annotations"]').count() >= 1
            person_target = page.locator("#annotations").count()
            assert "inbox_bravo" in visit(link("/photo/b_only"))
            image = page.locator('img[src*="fixture-b_only.jpg"]').first.get_attribute("src", timeout=1500)
            assert world.c.get(image).content == b"b_only"
            assert world.c.get(link("/photo/b_only/download")).content == b"b_only"
            # A tool page links onward to the hub.
            assert "Comparison workspace" in visit(link("/tools/compare"))
            visit(link("/tools"))
            destinations = [link("/tools/" + k) for k in ("compare", "estimate", "search")]
            assert "fixture-b_only" in visit(destinations[0])
            visit(destinations[1])
            assert "1908" in visit(link("/tools/estimate?photo="))
            visit(destinations[2])
            submit = page.locator("form:has(input[name=q])").get_attribute("hx-post")
            assert submit == B + "/tools/search"
            result = world.c.post(submit, data={"q": "Find Fixture"}, headers=HX)
            assert result.status_code == 200 and B + "/person/ident-b" in result.text and "ident-a" not in result.text
            assert "fixture-b_only" in visit(link("/timeline"))
            tree = visit(link("/tree"))
            assert "initRhodesliTree" in tree and B in tree
            api = world.c.get(B + "/api/tree/data?depth=2")
            assert {node["id"] for node in api.json()["nodes"]} == {"ident-b", "ident-joint"}
            assert "Town b_only" in visit(link("/map"))
            visit(link("/photos"))
            visit(link("/photo/b_only"))
            visit(link("/help"))
            visit(link("/identify/unknown-b"))
            print("visited", list(tabs), "forms", sum(tabs.values()), "person anchor", person_target)
            assert sum(tabs.values()) > 0, "No contribution form along this path"
        finally:
            browser.close()


def test_35_detached_form(world):
    from bs4 import BeautifulSoup

    r = world.c.get(B + "/photo/b_only/partial", headers=HX)
    form = BeautifulSoup(r.text, "html.parser").select_one('form[hx-post$="/api/annotations/submit"]')
    assert form and form["hx-post"].startswith(B + "/")
    fields = {i["name"]: i.get("value", "") for i in form.select("input[name]")}
    for sel in form.select("select"):
        fields[sel["name"]] = (sel.select_one("option[selected]") or sel.select_one("option"))["value"]
    fields[form.select_one("textarea")["name"]] = "A family memory"
    r = world.c.post(form["hx-post"], data=fields, headers=HX)
    assert r.status_code == 200 and len(world.sync) == 1
    ann = next(iter(world.sync[0].values()))
    assert (ann["target_id"], ann["community_id"], ann["status"]) == ("b_only", "b-id", "pending_unverified")


def test_36_lazy_resources(world):
    from bs4 import BeautifulSoup

    page = world.c.get(B + "/photo/b_only")
    urls = [
        i["hx-get"] for i in BeautifulSoup(page.text, "html.parser").select("[hx-get]") if "ai-sections" in i["hx-get"]
    ]
    assert urls and world.c.get(B + "/api/photo/b_only/ai-sections", headers=HX).status_code == 200
    results = [(url, world.c.get(url, headers=HX).status_code) for url in urls]
    assert all(url.startswith(B + "/") and status == 200 for url, status in results), results


@pytest.mark.parametrize("route", ["compare", "estimate"])
def test_37_legacy_get_body(world, route):
    key = "photo_id" if route == "compare" else "photo"

    def request(pid):
        return world.c.request("GET", B + "/" + route, json={key: pid}, headers=HX)

    good = request("b_only")
    assert good.is_redirect and "fixture-b_only" in world.c.get(good.headers["location"]).text
    other = request("a_only")
    loc = other.headers.get("location", "")
    end = world.c.get(loc).status_code if loc.startswith(B + "/") else None
    assert "a_only" not in loc, (other.status_code, loc, end)


def test_38_ledger():
    from pathlib import Path

    rows = [tuple(r.split("\t")[:2]) for r in Path("tests/acceptance/restored_routes.tsv").read_text().splitlines()]
    # r1 (coordinator): the deba9a0c restorations must remain; further restorations are allowed and are
    # validated row-by-row (POLICY match + test ref + exact restored set) by archive_round2 test_26 (r1).
    known = [("GET", path) for path in RESTORED] + [
        ("POST", "/api/annotations/" + ep)
        for ep in ("submit", "guest-submit", "stash-and-login", "login-and-submit")
    ]
    assert len(rows) == len(set(rows)), "duplicate ledger rows"
    assert set(known) <= set(rows), sorted(set(known) - set(rows))


@pytest.mark.parametrize("endpoint", ["submit", "guest-submit", "stash-and-login", "login-and-submit"])
def test_39_private_proposal(world, monkeypatch, endpoint):
    from tests.test_archive_contract_people import B as community

    base = B + "/api/annotations/"
    fields = story("b_only")
    if endpoint == "login-and-submit":
        assert world.c.post(base + "stash-and-login", data=fields).status_code == 200
        fields = {"email": "user@example.test", "password": "fixture"}
    monkeypatch.setitem(community, "privacy", "private")
    monkeypatch.setitem(community, "is_personal", True)
    r = world.c.post(base + endpoint, data=fields)
    assert not world.sync and not world.rows and r.status_code in (401, 403, 404), (
        endpoint,
        r.status_code,
        len(world.sync),
    )


def test_40_real_personal_slug(world, monkeypatch):
    from app import supabase_data
    from tests.test_archive_contract_people import B as community

    slug = "personal-abcdefgh"
    private = dict(community, slug=slug, privacy="private", is_personal=True, owner_id="elsewhere")
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda k: private if k == slug else None)
    prefix = "/c/" + slug
    assert world.c.get(prefix + "/sitemap.xml").status_code == 404
    assert world.c.get("/c/missing/photos/fixture-b_only.jpg").status_code == 404
    exposed = []
    for path, marker in [
        ("/api/tree/search?q=Fixture", "Fixture Bravo"),
        ("/map", "Town b_only"),
        ("/photos/fixture-b_only.jpg", "b_only"),
        ("/tools/estimate", "fixture-b_only"),
    ]:
        r = world.c.get(prefix + path)
        if marker in r.text:
            exposed.append((path, r.status_code))
    assert not exposed, exposed


def test_41_private_nonpublished(world, monkeypatch):
    from app import archive_scope
    from tests.test_archive_contract_people import B as community

    monkeypatch.setitem(community, "privacy", "private")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset())
    for path in ("/photos/fixture-b_only.jpg", "/photo/b_only/download"):
        r = world.c.get(B + path, headers={"Range": "bytes=0-2"})
        assert r.status_code == 404 and "etag" not in r.headers and "location" not in r.headers


@pytest.mark.parametrize("signal", ["db", "fixture", "anon-key", "stale-auth"])
def test_42_ambiguous_json(world, monkeypatch, signal):
    from app import main, supabase_data, auth

    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setenv("DATA_SOURCE", "json")
    if signal == "stale-auth":
        monkeypatch.setattr(auth, "SUPABASE_URL", "https://fixture.invalid")
        monkeypatch.setattr(auth, "SUPABASE_ANON_KEY", "fixture")
    else:
        monkeypatch.setenv(
            {"db": "DATABASE_URL", "fixture": "RHODESLI_FIXTURE_DIR", "anon-key": "SUPABASE_ANON_KEY"}[signal],
            "fixture" if signal == "anon-key" else "",
        )
    r = world.c.get(A + "/api/photo/b_only")
    assert r.status_code == 404 and "Fixture Bravo" not in r.text, (signal, r.status_code, "Fixture Bravo" in r.text)


def test_43_draft_new_authenticated_owner(events, monkeypatch):
    from app import main, auth, event_routes

    c, rows = events
    create = c.post(A + "/api/events", data={"event_type": "other", "event_year": "1960", "title": "OwnedDraft"})
    assert "event-created" in create.text
    assert c.get(B + "/events/fresh").status_code == 404
    for m in main, auth, event_routes:
        monkeypatch.setattr(m, "get_current_user", lambda _: None)
    assert all(c.get(p + "/events/fresh").status_code == 404 for p in [A, B])
    assert all("OwnedDraft" not in c.get(p + "/events").text for p in [A, B])
    assert c.post(A + "/api/events/fresh/photos", data={"photo_id": "a_only"}).status_code == 401
    assert c.delete(A + "/api/events/owned/photos/a_only").status_code == 401
    assert len(rows["event_photos"]) == 2


def test_44_real_local_default(monkeypatch, tmp_path):
    from app import main, supabase_data, auth, archive_scope

    lookup = supabase_data.get_community_by_slug
    c = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    for key in (
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "RAILWAY_ENVIRONMENT",
        "RHODESLI_FIXTURE_DIR",
        "DATABASE_URL",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lookup)
    monkeypatch.setattr(supabase_data, "_community_cache", {})
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    for m in auth, main:
        monkeypatch.setattr(m, "is_auth_enabled", lambda: False)
    monkeypatch.setenv("DATA_SOURCE", "json")
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(main, "photos_path", tmp_path)
    (tmp_path / "fixture-a_only.jpg").write_bytes(b"single")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset({"photos/fixture-a_only.jpg"}))
    assert c.get("/photos/fixture-a_only.jpg").content == b"single"
    assert "Fixture Alpha" in c.get("/api/photo/a_only").text
    assert c.get("/c/missing/api/photo/a_only").status_code == 404
    monkeypatch.setenv("DATA_SOURCE", "postgres")
    assert c.get("/api/photo/a_only").status_code == 404


@pytest.mark.parametrize("endpoint", ["/api/tree/data", "/tree", "/connect", "/map"])
def test_45_graph_inputs(world, endpoint):
    if endpoint == "/connect":
        own, other = {"person_a": "ident-a", "person_b": "ident-joint"}, {"person_a": "ident-a", "person_b": "ident-b"}
    else:
        own, other = {"people": "ident-a,ident-joint"}, {"people": "ident-a,ident-b"}
    assert world.c.get(A + endpoint, params=own).status_code == 200
    for channel in ["json", "header", "cookie", "query"]:
        kwargs = (
            {"json": other}
            if channel == "json"
            else {"params": other}
            if channel == "query"
            else {
                "headers": {k.replace("_", "-"): v for k, v in other.items()}
                if channel == "header"
                else {"Cookie": "; ".join(f"{k}={v}" for k, v in other.items())}
            }
        )
        r = world.c.request("GET", A + endpoint, **kwargs)
        assert not any(t in r.text for t in FOREIGN), (channel, endpoint, r.status_code)
        assert r.status_code in (200, 400, 404)


@pytest.mark.parametrize("role", ["guest", "account"])
def test_46_restored_account_roles(account, role):
    from tests.test_archive_account import _notice

    account.db.rows["notifications"] = [_notice("local", photo_id="a_only"), _notice("remote", photo_id="b_only")]
    if role == "guest":
        account.user = None
    for path in ["/notifications", "/api/notifications/count", "/my-contributions"]:
        r = account.client.get(A + path, headers=dict(HX, **{"User-Id": "viewer"}))
        if role == "guest":
            assert r.status_code == (303 if path == "/my-contributions" else 401)
            assert not r.content
        else:
            assert r.status_code == 200 and "Title remote" not in r.text
            if path == "/notifications":
                assert "Title local" in r.text and "1 unread" in r.text
            if path.endswith("count"):
                assert re.search(r">\s*1\s*</span>", r.text)
            assert "hx-post=" not in r.text and "/api/admin/" not in r.text
