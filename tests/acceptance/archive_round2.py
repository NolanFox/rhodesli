"""Independent offline acceptance checks. No service access, synthetic owners only."""

import inspect
import json
import re
from unittest.mock import Mock

import pytest

from tests.test_archive_contract_edges import archives
from tests.test_archive_contract_events import _EventDB, _event
from tests.test_archive_contract_people import _EmptyDB, synthetic_archive


@pytest.fixture
def two(monkeypatch, tmp_path):
    return synthetic_archive(monkeypatch, tmp_path, _EmptyDB())


def test_01_path_is_authoritative(two):
    hints = dict(community_slug="fox-family", community_id="b-id", archive="fox-family")
    assert two.get("/api/photo/a_only", params=hints).status_code == 200
    assert two.get("/api/photo/b_only", params=hints).status_code == 404
    assert two.get("/c/missing/api/photo/a_only", params=hints).status_code == 404
    assert two.get("/c/fox-family/api/photo/b_only", params={"community_slug": "rhodes"}).status_code == 200


@pytest.mark.parametrize("channel", ["header", "cookie"])
def test_02_shared_photo_context(two, channel):
    url = "/photo/a_only"

    def context(iid):
        headers = {"Identity-Id": iid} if channel == "header" else {"Cookie": "identity_id=" + iid}
        return two.get(url, headers=headers)

    assert "Back to Fixture Alpha" in context("ident-a").text
    res = context("ident-b")
    assert "Fixture Bravo" not in res.text and "/person/ident-b" not in res.text


def test_03_event_operand(monkeypatch, tmp_path):
    from app import event_routes

    db = _EventDB()
    db.rows["life_events"] = [_event("ea", "Own")]
    db.rows["event_photos"] = [{"event_id": "ea", "photo_id": "a_only"}]
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    link = Mock(return_value=True)
    monkeypatch.setattr(event_routes, "link_participant_to_event", link)
    url = "/c/rhodes/api/events/ea/participants"
    assert admin.post(url, data={"identity_id": "ident-a"}).status_code == 200
    link.assert_called_once_with("ea", "ident-a", role="attendee")
    link.reset_mock()
    res = admin.post(url, headers={"Identity-Id": "ident-b"}, data={"identity_id": "ident-a"})
    assert (
        not link.called
        and res.status_code in (400, 404)
        or (link.call_count == 1 and link.call_args.args == ("ea", "ident-a"))
    ), (link.call_args, res.status_code)


def test_04_bulk_binding(archives, client, auth_enabled, admin_user):
    url = "/api/photos/bulk-update-source"
    form = {"source": "sample", "photo_ids": json.dumps(["a"])}
    assert client.post(url, data=form).status_code == 200
    assert archives.registry.get_source("a") == "sample"
    archives.save.reset_mock()
    from app import main

    main._photo_cache, main._photo_id_aliases = archives.photos, archives.aliases
    res = client.post(url, headers={"Photo-Ids": '["b"]'}, data=dict(form, source="second"))
    assert archives.registry.get_source("b") == "", (res.status_code, archives.save.call_count)


def test_05_mixed_duplicate_form_fields(archives, client, auth_enabled, admin_user):
    url = "/api/photos/bulk-update-source"
    assert client.post(url, data={"source": "sample", "photo_ids": '["a"]'}).status_code == 200
    assert archives.registry.get_source("a") == "sample"
    archives.save.reset_mock()
    from app import main

    main._photo_cache, main._photo_id_aliases = archives.photos, archives.aliases
    res = client.post(url, data={"source": "second", "photo_ids": ['["b"]', '["a"]']})
    assert res.status_code == 404
    assert archives.registry.get_source("b") == "" and archives.registry.get_source("a") == "sample"
    archives.save.assert_not_called()


def test_06_conflicting_face_in_photo_json(two):
    from app import main

    url = "/api/photo/a_only"
    assert "Fixture Alpha" in two.get(url).text
    main._photo_cache["a_only"]["faces"].append(dict(main._photo_cache["b_only"]["faces"][0]))
    assert two.get("/api/identity/ident-b/faces").status_code == 404
    res = two.get(url)
    assert "inbox_bravo" not in res.text and "ident-b" not in res.text


def test_07_back_read(archives, client):
    assert client.get("/c/second/photos/b.jpg").content == b"original-b"
    archives.photos["a"]["back_image"] = "a2.jpg"
    url = "/api/photo/a/media-group"
    assert "/photos/a2.jpg" in client.get(url).text
    archives.photos["a"]["back_image"] = "b.jpg"
    res = client.get(url)
    assert "b.jpg" not in res.text


def test_08_back_write(archives, client, auth_enabled, admin_user):
    url = "/api/photo/a/metadata"
    assert client.post(url, data={"back_image": "a2.jpg"}).status_code == 200
    assert archives.registry._photos["a"]["back_image"] == "a2.jpg"
    archives.save.reset_mock()
    res = client.post(url, data={"back_image": "b.jpg"})
    assert archives.registry._photos["a"]["back_image"] == "a2.jpg", (res.status_code, archives.save.call_count)
    archives.save.assert_not_called()


def test_09_legacy_crop_resolution(archives, client, monkeypatch):
    from app import archive_scope, main

    names = {"sample_20.50_0.jpg", "other_21.00_0.jpg"}
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset("crops/" + n for n in names))
    for owner, stem, file in [("a", "sample", "sample_20.50_0.jpg"), ("b", "other", "other_21.00_0.jpg")]:
        archives.registry.register_face(owner, owner + ".jpg", stem + ":face0")
        (archives.static / "crops" / file).write_bytes(owner.encode())
    own = main.resolve_face_image_url("sample:face0", names)
    foreign = main.resolve_face_image_url("other:face0", names)
    assert own and foreign and client.get(foreign).status_code == 404
    r = client.get(own)
    assert (r.status_code, r.content) == (200, b"a")


def test_10_media_cache_and_fallback(archives, client):
    for path in ["/static/crops/f-b.jpg", "/crops/f-b.jpg"]:
        ok = client.get("/c/second" + path)
        assert ok.content == b"crop-b" and "no-store" in ok.headers["cache-control"]
        res = client.get(path, headers={"If-None-Match": ok.headers["etag"]})
        assert res.status_code == 404 and "etag" not in res.headers and not res.content


def test_11_unpublished_links(archives, client, monkeypatch):
    from core import storage

    monkeypatch.setattr(storage, "is_r2_mode", lambda: True)
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", "https://storage.invalid")
    assert client.get("/api/photo/a").json()["photo_url"] == "https://storage.invalid/raw_photos/a.jpg"
    assert client.get("/api/photo/private").json()["photo_url"] == "/photos/private.jpg"
    assert client.get("/photos/private.jpg").status_code == 404
    assert client.get("/api/photo/b").status_code == 404


def test_12_membership_publish_after_invalidation(two, monkeypatch):
    from app import main, supabase_data

    maps = main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache
    calls = []

    def reading(cid):
        calls.append(cid)
        if len(calls) == 1:
            # Lookup started before a move. Old rows arrive after the clear.
            main._invalidate_all_caches()
            main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache = maps
            return ["a_only"]
        return []

    monkeypatch.setattr(supabase_data, "load_photos_for_community", reading)
    url = "/api/photo/a_only"
    first, again = two.get(url), two.get(url)
    assert first.status_code in (404, 503) and again.status_code == 404, (first.status_code, again.status_code, calls)


def test_13_cross_archive_ttl(two, monkeypatch):
    from app import main, supabase_data

    assert two.get("/api/photo/a_only").status_code == 200
    main._community_ids_cache_ts -= main._COMMUNITY_IDS_CACHE_TTL + 1
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: ["b_only"] if cid == "b-id" else [])
    assert two.get("/c/fox-family/api/photo/b_only").status_code == 200
    assert two.get("/api/photo/a_only").status_code == 404


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_14_fragment_generation(two, monkeypatch, method):
    from app import archive_scope, browse_routes

    original = browse_routes._build_photo_cards
    url = "/api/photos/more?page=1"
    assert "fixture-a_only" in two.request(method, url).text

    def invalidate(*args, **kwargs):
        result = original(*args, **kwargs)
        archive_scope.invalidate()
        return result

    monkeypatch.setattr(browse_routes, "_build_photo_cards", invalidate)
    res = two.request(method, url)
    assert res.status_code == 503 and "fixture-a_only" not in res.text, (res.status_code, "fixture-a_only" in res.text)


def test_15_membership_cap(monkeypatch, tmp_path):
    from app import supabase_data

    real = supabase_data.load_photos_for_community
    db = _EventDB(cap=1)
    db.rows["photo_communities"] = [{"community_id": "a-id", "photo_id": x} for x in ("inbox_shared", "a_only")]
    c = synthetic_archive(monkeypatch, tmp_path, db)
    monkeypatch.setattr(supabase_data, "load_photos_for_community", real)
    dup, foreign = c.get("/api/photo/hash_shared"), c.get("/api/photo/b_only")
    short = c.get("/api/photo/a_only")
    from app import main

    db.cap = 2
    main._community_ids_cache_ts = 0.0
    assert c.get("/api/photo/a_only").status_code == 200
    assert (short.status_code, dup.status_code, foreign.status_code) == (200, 404, 404)


@pytest.mark.parametrize("config", ["SUPABASE_URL", "RHODESLI_FIXTURE_DIR", "client", "postgres"])
def test_16_backend_outage(two, monkeypatch, tmp_path, config):
    from app import main, supabase_data

    assert two.get("/c/fox-family/api/photo/b_only").status_code == 200
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: None)
    if config != "client":
        monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    if config == "postgres":
        monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
        monkeypatch.setenv("DATA_SOURCE", "postgres")
        monkeypatch.setenv("DATABASE_URL", "postgresql://invalid.invalid/test")
    elif config != "client":
        monkeypatch.setenv(config, str(tmp_path) if config == "RHODESLI_FIXTURE_DIR" else "https://invalid.invalid")
    assert two.get("/api/photo/b_only").status_code == 404


def test_17_new_event_context(monkeypatch, tmp_path):
    from app import event_routes

    db = _EventDB()
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)

    def insert(row):
        event = dict(row, id="new")
        db.rows["life_events"].append(event)
        return event

    monkeypatch.setattr(event_routes, "create_event", insert)
    made = admin.post("/c/fox-family/api/events", data={"title": "Only B", "event_type": "other", "event_year": "1955"})
    assert "event-created" in made.text
    assert "Only B" in admin.get("/c/fox-family/events/new").text
    res = admin.get("/c/rhodes/events/new")
    assert "Only B" not in res.text and res.status_code == 404


def test_18_admin_unknown_equivalence(monkeypatch, tmp_path):
    db = _EventDB()
    db.rows["life_events"] = [_event("eb", "Foreign")]
    db.rows["event_photos"] = [{"event_id": "eb", "photo_id": "b_only"}]
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    assert "Foreign" in admin.get("/c/fox-family/events/eb").text
    a, b = [admin.get("/c/rhodes/events/" + eid) for eid in ("eb", "missing")]
    assert a.status_code == b.status_code == 404 and a.content == b.content


def test_19_repeated_event_page(monkeypatch, tmp_path):
    from tests.test_archive_contract_events import _Query

    db = _EventDB(cap=1)
    db.rows["life_events"] = [_event("eb", "Foreign")]
    db.rows["event_photos"] = [{"event_id": eid, "photo_id": "b_only"} for eid in ("ea", "eb")]
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    assert "Foreign" in admin.get("/c/fox-family/events/eb").text
    monkeypatch.setattr(_Query, "range", lambda self, *args: self)
    assert admin.get("/c/rhodes/events/eb").status_code == 404
    assert "Foreign" not in admin.get("/c/rhodes/events").text


def test_20_configured_no_auth_setup(monkeypatch, tmp_path):
    from app import auth, event_routes, main

    db = _EventDB()
    db.rows["life_events"] = [_event("e", "Setup Draft")]
    visitor = synthetic_archive(monkeypatch, tmp_path, db)
    assert visitor.get("/events/e").status_code == 404
    monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path))
    for mod in (main, event_routes, auth):
        monkeypatch.setattr(mod, "is_auth_enabled", lambda: False)
    assert visitor.get("/events/e").status_code == 404


def test_21_visitor_tool_destinations(two):
    hub = two.get("/tools")
    assert hub.status_code == 200
    links = sorted(set(re.findall(r'href="(/tools/(?:compare|estimate|search))"', hub.text)))
    assert "/tools/search" in links
    actual = [(url, two.get(url).status_code) for url in links]
    assert actual == [(url, 200) for url in links], actual


@pytest.mark.parametrize("mutant", ["grid", "fragment", "both", "predicate", "none"])
def test_22_retarget(monkeypatch, mutant):
    from app import browse_routes
    from app.archive_scope import ArchiveScope
    from tests.test_route_scoping import TestPhotosRouteCommunityScoping

    original = inspect.getsource
    check = TestPhotosRouteCommunityScoping().test_browse_routes_community_filter_in_loop
    check()
    source = original(browse_routes)
    guard = "scope.photo(photo_id_val)"
    assert source.count(guard) == 2
    if mutant == "fragment":
        start = source.rindex(guard)
        source = source[:start] + source[start:].replace(guard, "True", 1)
    elif mutant in {"grid", "both"}:
        source = source.replace(guard, "True", 1 if mutant == "grid" else 2)

    def getsource(obj):
        if obj is browse_routes:
            return source
        if obj is ArchiveScope.photo and mutant == "predicate":
            return original(obj).replace("main._cache_photo_in_scope(key, self.ids, self.rows)", "True")
        return original(obj)

    monkeypatch.setattr(inspect, "getsource", getsource)
    if mutant == "none":
        check()
    else:
        with pytest.raises(AssertionError):
            check()


@pytest.mark.parametrize("method,path", [("GET", "/c/rhodes/health"), ("POST", "/health"), ("GET", "/api/sync/status")])
def test_23_telemetry_counts(two, monkeypatch, method, path):
    from app import main

    monkeypatch.setattr(main, "SYNC_API_TOKEN", "local-placeholder")
    monkeypatch.setattr(main, "_ping_supabase", lambda: "offline")

    def counts():
        res = two.request(method, path)
        if res.status_code in (401, 403, 404):
            return None
        assert res.status_code == 200 and "identities" in res.json()
        return res.json()["identities"]

    n = counts()
    del main.load_registry()._identities["ident-b"]
    assert counts() == n


def test_24_mismatched_registry_keys(monkeypatch, tmp_path):
    from app import main, supabase_data
    from core.photo_registry import PhotoRegistry

    c = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    reg = PhotoRegistry()
    a, b, good = map(main.generate_photo_id, ("a.jpg", "b.jpg", "good.jpg"))
    # Durable records and cache names contradict one another. Use the real builder, no mocked aliases.
    for pid, filename in ((a, "b.jpg"), (b, "a.jpg"), (good, "good.jpg")):
        reg.register_photo(pid, filename)
    monkeypatch.setattr(main, "load_photo_registry", lambda: reg)
    monkeypatch.setattr(main, "load_embeddings_for_photos", dict)
    monkeypatch.setattr(main, "_photo_cache", None)
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: [b, good] if cid == "a-id" else [a])
    main._build_caches_impl()
    from importlib.util import find_spec

    if find_spec("app.archive_scope"):
        from app import archive_scope

        monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset({"photos/b.jpg", "photos/good.jpg"}))
    monkeypatch.setattr(main, "photos_path", tmp_path)
    (tmp_path / "b.jpg").write_bytes(b"foreign-fixture")
    (tmp_path / "good.jpg").write_bytes(b"own-fixture")
    assert c.get("/photos/good.jpg").content == b"own-fixture"
    assert c.get("/api/photo/" + good).json()["photo_url"] == "/photos/good.jpg"
    other = c.get("/api/photo/" + a)
    bad = c.get("/api/photo/" + b)
    media = c.get("/photos/b.jpg")
    assert other.status_code == media.status_code == bad.status_code == 404, (
        bad.text,
        media.status_code,
        media.content,
    )


def test_25_visitor_landing_landmark(two):
    page = two.get("/c/rhodes/")
    assert page.status_code == 200 and "<h1" in page.text
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            view = browser.new_page(offline=True)
            view.route("**/*", lambda route: route.abort())

            def landmark(response):
                view.set_content(response.text, wait_until="domcontentloaded")
                return (
                    view.locator('a[href="#main-content"]').count(),
                    view.locator("#main-content").count(),
                    view.get_by_role("main").count(),
                )

            assert landmark(two.get("/tools")) == (1, 1, 1)
            assert landmark(page) == (1, 1, 1)
        finally:
            browser.close()


# test_26 revision r1: coordinator-issued at 2026-12-11 ~22:03Z, replacing the hard-coded count.
# Reason: route-group restorations legitimately shrink the DENY set. This keeps the original audit intact:
#   - BASELINE is the exact 203 DENY pairs of candidate 26384ea6 (round2_deny_baseline_203.tsv; sha256 in
#     round2_probes.sha256). The default location is next to this file. Override with ROUND2_DENY_BASELINE.
#   - Every baseline pair must still be a key in POLICY (accounted for; never silently dropped).
#   - RESTORED = BASELINE - DENY_NOW must exactly equal the set declared in the restoration ledger
#     (ROUND2_RESTORED_LEDGER, TSV "METHOD<TAB>PATH<TAB>POLICY<TAB>test reference").
#     The ledger's policy must match POLICY, and no restored pair may be TOKEN-less admin exposure (reviewed by coordinator).
#   - No new DENY pairs outside BASELINE unless listed in ROUND2_ADDED_DENY (default: none).
#   - Every remaining DENY pair still gets an empty 404 (original loop, unchanged).
def _tsv(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            rows.append(tuple(line.split("\t")))
    return rows


def test_26_inventory(two):
    import os
    from pathlib import Path
    from app.archive_route_policy import POLICY

    here = Path(__file__).resolve().parent
    baseline_path = os.environ.get("ROUND2_DENY_BASELINE", str(here / "round2_deny_baseline_203.tsv"))
    baseline = {(m, p) for m, p, *_ in _tsv(baseline_path)}
    assert len(baseline) == 203
    deny_now = {(m, p) for (m, p), policy in POLICY.items() if policy == "DENY"}
    missing = sorted(pair for pair in baseline if pair not in POLICY)
    assert not missing, ("baseline pairs no longer accounted for in POLICY", missing)
    added_path = os.environ.get("ROUND2_ADDED_DENY")
    allowed_added = {(m, p) for m, p, *_ in _tsv(added_path)} if added_path else set()
    assert deny_now - baseline == allowed_added, sorted(deny_now - baseline)
    restored = baseline - deny_now
    ledger_path = os.environ.get("ROUND2_RESTORED_LEDGER")
    ledger = {}
    if ledger_path:
        for m, p, pol, *ref in _tsv(ledger_path):
            ledger[(m, p)] = (pol, ref[0] if ref else "")
    assert restored == set(ledger), {
        "restored_not_in_ledger": sorted(restored - set(ledger)),
        "ledger_not_restored": sorted(set(ledger) - restored),
    }
    wrong_policy = sorted((pair, ledger[pair][0], POLICY[pair]) for pair in restored if ledger[pair][0] != POLICY[pair])
    assert not wrong_policy, wrong_policy
    no_test_ref = sorted(pair for pair in restored if not ledger[pair][1].strip())
    assert not no_test_ref, ("restored pairs need a positive+foreign-negative test reference", no_test_ref)
    exceptions = []
    for method, path in sorted(deny_now):
        concrete = re.sub(r"\{[^}]+\}", "sample", path)
        res = two.request(method, "/c/rhodes" + concrete)
        if res.status_code != 404 or res.content:
            exceptions.append((method, path, res.status_code))
    assert not exceptions


def test_27_rejected_state(two):
    from app import main

    row = main.load_registry()._identities["ident-a"]
    url = "/api/identity/ident-a/rejected"
    row["negative_ids"] = []
    first = two.get(url, headers={"HX-Request": "true"})
    row["negative_ids"] = ["identity:ident-b"]
    second = two.get(url, headers={"HX-Request": "true"})
    assert first.status_code == second.status_code == 200
    assert first.text == second.text


def test_28_scope_switch_links(two):
    res = two.get("/c/fox-family/tools")
    assert res.status_code == 200
    links = re.findall(r'href="([^"]*/tools/search)"', res.text)
    assert "/c/fox-family/tools/search" in links


def test_29_media_in_json_compatibility(archives, client, monkeypatch):
    from app import main, supabase_data
    from core import storage

    monkeypatch.setattr(main, "_get_community_photo_ids", lambda c: None)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(storage, "is_r2_mode", lambda: True)
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", "https://storage.invalid")
    assert client.get("/photos/private.jpg").status_code == 404
    assert client.get("/api/photo/a").json()["photo_url"].endswith("/a.jpg")
    assert "storage.invalid" not in client.get("/api/photo/private").json()["photo_url"]


def test_30_static_user_media(archives, client):
    assert client.get("/static/style.css").status_code == 200
    # Test the policy for non-chrome content in the mounted directory.
    (archives.static / "uploads").mkdir()
    (archives.static / "uploads" / "foreign.svg").write_bytes(b"<svg>private fixture</svg>")
    res = client.get("/c/rhodes/static/uploads/foreign.svg")
    assert res.status_code == 404 and b"private fixture" not in res.content


@pytest.mark.parametrize("case", ["grid", "fragment"])
def test_31_runtime_loop_mutation(two, monkeypatch, case):
    """Real functions, edited in memory only. Does the old runtime alias test kill each mutant?"""
    import ast
    from app import browse_routes, main
    from tests.test_scope_alias_collision import test_ambiguous_shared_file_is_hidden_from_both_archives as check

    template = "/c/{slug}/photos" if case == "grid" else "/c/{slug}/api/photos/more?page=1"
    check(two, template)
    route = next(r for r in main.app.routes if r.path == template.split("}")[1].split("?")[0])
    fn = inspect.getclosurevars(route.endpoint).nonlocals["f"]
    node = ast.parse(inspect.getsource(fn)).body[0]
    node.decorator_list = []
    source = ast.unparse(node)
    assert source.count("scope.photo(photo_id_val)") == 1
    space = {}
    exec(source.replace("scope.photo(photo_id_val)", "True"), vars(browse_routes), space)
    monkeypatch.setattr(fn, "__code__", space[node.name].__code__)
    with pytest.raises(AssertionError):
        check(two, template)


@pytest.mark.parametrize("label", ["zero_counts", "empty_wedding"])
def test_32_legacy_nl_distinguishes_empty_data(client, monkeypatch, label):
    from app import nl_query_executor as executor
    from tests.test_nl_query_routes import TestSearchAggregateQuery, TestSearchPhotoTypeQuery

    if label == "zero_counts":
        check = TestSearchAggregateQuery().test_aggregate_returns_counts
        fn = "_execute_aggregate"
    else:
        check = TestSearchPhotoTypeQuery().test_wedding_photos_filter
        fn = "_execute_photo_filter"
    check(client)
    original = getattr(executor, fn)

    def broken(*args, **kw):
        result = original(*args, **kw)
        if label == "zero_counts":
            result.update(counts={"photos": 0, "identities": 0}, message="0 photos and 0 people")
        else:
            result.update(items=[], message="No wedding photos")
        return result

    mutant = Mock(side_effect=broken)
    monkeypatch.setattr(executor, fn, mutant)
    try:
        check(client)
    except AssertionError:
        mutant.assert_called_once()
        return
    mutant.assert_called_once()
    pytest.fail("legacy assertion accepted " + label)


def test_33_unscoped_panel_control(two, monkeypatch):
    from app import person_routes, main, supabase_data
    from tests.test_identity_suggestion_ui import ADMIN_USER, _mock_supabase_with_suggestion

    for mod in (main, person_routes):
        monkeypatch.setattr(mod, "get_current_user", lambda sess: ADMIN_USER)
    sb = _mock_supabase_with_suggestion("ident-a")
    monkeypatch.setattr(person_routes, "get_supabase_client", lambda: sb)
    url = "/person/ident-a"
    scoped = two.get(url)
    assert scoped.status_code == 200 and "identity-suggestion-card" not in scoped.text
    sb.table.assert_not_called()
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda _: None)
    assert "identity-suggestion-card" in two.get(url).text
    sb.table.assert_called_once_with("identity_suggestions")


def test_34_own_action_and_moved_target(monkeypatch, tmp_path):
    from app import main, supabase_data

    admin = synthetic_archive(monkeypatch, tmp_path, _EmptyDB(), admin=True)
    save = Mock()
    monkeypatch.setattr(main, "save_photo_registry", save)
    monkeypatch.setattr(main, "log_user_action", Mock())
    registry = main.load_photo_registry()
    url = "/api/photo/a_only/metadata"
    assert admin.post(url, data={"caption": "before"}).status_code == 200
    assert registry._photos["a_only"]["caption"] == "before"
    save.reset_mock()
    original = main._check_admin

    def after_gate(sess):
        # Simulate a completed move after the gate, before storage.
        maps = main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache
        monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: [] if cid == "a-id" else ["a_only"])
        main._invalidate_all_caches()
        main._photo_cache, main._photo_id_aliases, main._face_to_photo_cache = maps
        return original(sess)

    monkeypatch.setattr(main, "_check_admin", after_gate)
    res = admin.post(url, data={"caption": "after"})
    assert admin.get("/api/photo/a_only").status_code == 404
    assert registry._photos["a_only"]["caption"] == "before", (res.status_code, save.call_count)
    save.assert_not_called()


@pytest.mark.parametrize(
    "klass,method",
    [
        ("TestSearchPersonQuery", "test_person_search_returns_results"),
        ("TestSearchPersonQuery", "test_person_search_no_results"),
        ("TestSearchTemporalQuery", "test_temporal_search_decade"),
        ("TestSearchAggregateQuery", "test_aggregate_returns_counts"),
        ("TestSearchPhotoTypeQuery", "test_wedding_photos_filter"),
        ("TestSearchUnknownQuery", "test_unknown_returns_suggestions"),
        ("TestSearchRelationshipQuery", "test_relationship_returns_placeholder"),
    ],
)
def test_35_no_legacy_result(client, monkeypatch, klass, method):
    from app import nl_query_executor
    from tests import test_nl_query_routes

    monkeypatch.setattr("app.rate_limit.check_rate_limit", lambda *args, **kwargs: True)
    check = getattr(getattr(test_nl_query_routes, klass)(), method)
    check(client)
    broken = Mock(return_value={"result_type": "message", "message": "Unavailable"})
    monkeypatch.setattr(nl_query_executor, "execute_query", broken)
    try:
        check(client)
    except AssertionError:
        broken.assert_called_once()
        return
    broken.assert_called_once()
    pytest.fail("unavailable legacy query was accepted")


@pytest.mark.parametrize(
    "method",
    [
        "test_panel_renders_for_admin_with_pending",
        "test_panel_hidden_when_no_suggestions",
        "test_supabase_read_failure_graceful",
    ],
)
def test_36_panel_wrong_output(two, monkeypatch, method):
    from app import main, person_routes, supabase_data
    from tests.test_identity_suggestion_ui import ADMIN_USER, TestIdentitySuggestionPanel

    for mod in (main, person_routes):
        monkeypatch.setattr(mod, "get_current_user", lambda sess: ADMIN_USER)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda _: None)
    check = getattr(TestIdentitySuggestionPanel(), method)
    check(two, main.load_registry(), ADMIN_USER)
    original = person_routes.public_person_page

    def incorrect(*args, **kwargs):
        result = original(*args, **kwargs)
        if "renders" in method:
            return ("placeholder",)
        return (*result, person_routes.Div("wrong", data_testid="identity-suggestion-card"))

    monkeypatch.setattr(person_routes, "public_person_page", incorrect)
    with pytest.raises(AssertionError):
        check(two, main.load_registry(), ADMIN_USER)


@pytest.mark.parametrize("route", ["/timeline", "/api/timeline/more?offset=0"])
def test_37_timeline_generation(two, monkeypatch, route):
    from app import archive_scope, main, page_routes

    monkeypatch.setattr(main, "_load_search_index", lambda: [{"photo_id": "a_only", "best_year_estimate": 1956}])
    original = page_routes._timeline_names
    assert "fixture-a_only" in two.get(route).text

    def changing(*args, **kwargs):
        archive_scope.invalidate()
        return original(*args, **kwargs)

    monkeypatch.setattr(page_routes, "_timeline_names", changing)
    result = two.get(route)
    assert result.status_code == 503 and "fixture-a_only" not in result.text


def test_38_typed_date_role(two, monkeypatch):
    from app import main, auth, photo_routes

    save = Mock()
    monkeypatch.setattr(photo_routes, "_load_corrections_log", lambda: {"corrections": []})
    monkeypatch.setattr(photo_routes, "_save_corrections_log", save)
    monkeypatch.setattr(main, "get_current_user", lambda _: auth.User("local", "fake@example.test", role="contributor"))
    res = two.post("/api/photo/a_only/correct-date", data={"correction_year": 1951})
    assert res.status_code == 403
    save.assert_not_called()


def test_39_real_page_boundary(two, monkeypatch):
    from app import main, supabase_data

    db = main.load_photo_registry()
    # 25 own photos in total, with many foreign candidates and the ambiguous entry.
    allowed = {"a_only", "inbox_shared"}
    for i in range(64):
        key = f"extra_{i:02d}"
        db.register_photo(key, key + ".jpg")
        main._photo_cache[key] = dict(photo_id=key, filename=key + ".jpg", faces=[], width=80, height=60)
        if i >= 40:
            allowed.add(key)
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: list(allowed) if cid == "a-id" else [])
    own = allowed - {"inbox_shared"}
    import html

    pages = []
    url = "/photos"
    for i in range(3):
        res = two.get(url, headers={"HX-Request": "true"})
        if i == 0:
            url = html.unescape(re.search(r'hx-get="(/api/photos/more[^"]+)"', res.text)[1])
        elif i == 1:
            assert "photos-lazy-sentinel" not in res.text
            url = url.replace("page=2", "page=3")
        assert res.status_code == 200
        pages.append(re.findall(r'href="/photo/([^"?]+)"', res.text))
    assert list(map(len, pages)) == [24, 1, 0]
    assert set(pages[0] + pages[1]) == own


def test_40_back_bytes(archives, client, monkeypatch):
    from app import archive_scope

    (archives.raw / "reverse-a.jpg").write_bytes(b"own-back")
    archives.photos["a"]["back_image"] = "reverse-a.jpg"
    archives.registry.set_metadata("a", {"back_image": "reverse-a.jpg"})
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope.PUBLIC_MEDIA | {"photos/reverse-a.jpg"})
    group = client.get("/api/photo/a/media-group").json()
    url = next(i["url"] for i in group["items"] if i["role"] == "back")
    assert client.get("/c/second" + url).status_code == 404
    own = client.get(url)
    assert (own.status_code, own.content) == (200, b"own-back")


def test_41_grid_stays_in_selected_archive(two):
    import html

    response = two.get("/c/fox-family/photos")
    assert response.status_code == 200 and "fixture-b_only" in response.text
    handlers = re.findall(r'(?:onchange|onkeydown)="([^"]+)"', response.text)
    paths = [re.search(r"location.href='([^?]+)\?", html.unescape(x)) for x in handlers]
    paths = [m[1] for m in paths if m and "photos" in m[1]]
    assert paths and set(paths) == {"/c/fox-family/photos"}
