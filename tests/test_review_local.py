"""Small synthetic album. No production imports or external requests."""

import csv
import hashlib
import http.client
import io
import json
import threading
from urllib.parse import urlencode

import pytest
from PIL import Image

from tools.review.app import Review
from tools.review.build_bundle import AI, MIRRORS, PAIRS, SCAN, build
from tools.review.events import Ledger, active


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


@pytest.fixture
def album(tmp_path):
    root = tmp_path / "archive"
    (root / "raw_photos").mkdir(parents=True)
    photos = {}
    for pid, name, color in [("p", "z0001", "red"), ("q", "a0002", "red"), ("r", "b0003", "blue")]:
        path = f"raw_photos/{name}.png"
        Image.new("RGB", (100, 150), color).save(root / path)
        photos[pid] = dict(collection="Test", path=path, face_ids=[pid + "1"], source="Album", source_url="ref")
    photos["p"].update(
        date_taken="2021-10-01",
        face_boxes={"p1": [10, 30, 40, 70]},
        source_url="",
        caption="<sample>",
        notes="Margin 1920",
    )
    photos["x"] = dict(collection="Outside")
    ids = {
        "id1": dict(
            name="Subject A",
            state="CONFIRMED",
            anchor_ids=["p1"],
            merge_history=[dict(merged_by="web", faces_added=dict(anchors=["p1"]))],
        ),
        "id2": dict(name="Unidentified 3", state="INBOX", anchor_ids=["q1"]),
        "id3": dict(name="Subject B", state="PROPOSED", anchor_ids=["r1"]),
        "id4": dict(name="Former", state="CONFIRMED", merged_into="id1", anchor_ids=["p1"]),
    }
    notes = {
        "n": dict(type="year", value="1923", target_id="q", submitted_by="Tester", submitted_at="2020"),
        "m": dict(type="date", value="1926–1928", target_id="q"),
    }
    audit = [dict(target_id="q1", action="rename", actor="human"), dict(target_id="r", action="merge", actor="system")]
    dates = [dict(photo_id="q", best_year_estimate=1927, probable_range=[1925, 1930], source="gemini")]
    mirrors = [
        dict(photos=photos),
        dict(identities=ids),
        dict(annotations=notes),
        dict(entries=audit),
        dict(labels=dates),
    ]

    def freeze(research=None):
        for name, obj in zip(MIRRORS, mirrors):
            write(root / name, obj)
        folder = tmp_path / "bundle"
        m = build(root, "Test", folder, research)
        return m, {k: json.loads((folder / v).read_text()) for k, v in m["records"].items()}

    return freeze, photos, ids, notes, audit, dates


def test_snapshot_and_orders(album, tmp_path):
    m, rows = album[0]()
    assert m["orders"] == {"filename": ["q", "r", "p"], "counter": ["p", "q", "r"]}
    assert "exploratory browse order" in m["order_labels"].values()
    assert "not queried" in m["warning"]
    assert len(m["inputs"]) == 5
    for name in MIRRORS:
        path = tmp_path / "archive" / name
        assert m["inputs"][str(path)]["modified"]
        assert m["inputs"][str(path)]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert not list((tmp_path / "bundle").glob("*.png"))
    assert rows["p"]["width"] == 100 and rows["p"]["height"] == 150
    assert rows["p"]["faces"][0]["box"] == [10, 30, 40, 70]
    assert rows["q"]["faces"][0]["box"] is None
    with pytest.raises(ValueError):
        album[0]()


@pytest.mark.parametrize("path,error", [("../x.png", ValueError), ("raw_photos/missing.png", FileNotFoundError)])
def test_refuse_missing_or_foreign_file(album, tmp_path, path, error):
    album[1]["p"]["path"] = path
    with pytest.raises(error):
        album[0]()
    assert not (tmp_path / "bundle").exists()


def test_state_provenance_and_flags(album):
    m, r = album[0]()
    assert m["counts"]["anchor_states"] == {"CONFIRMED": 1, "INBOX": 1, "PROPOSED": 1}
    for pid, origin in (("p", "human-confirmed"), ("q", "machine-proposed"), ("r", "machine-proposed")):
        face = r[pid]["faces"][0]
        assert len(face["labels"]) == 1 and r[pid]["assertions"][face["labels"][0]]["origin"] == origin
    assert r["p"]["missing"] == ["source_url"] and "provenance" in r["p"]["flags"]
    assert "provenance" not in r["q"]["flags"]
    assert "unknown" in r["q"]["flags"] and "unknown" not in r["p"]["flags"]
    assert "correction" in r["p"]["flags"] and "correction" in r["q"]["flags"]
    assert "correction" not in r["r"]["flags"]


def test_candidate_and_missing_link_are_not_confirmed(album):
    album[2]["id1"]["candidate_ids"] = ["q1"]
    album[1]["r"]["face_ids"] = ["orphan"]
    m, r = album[0]()
    assert m["counts"]["no_links"] == 1
    assert m["counts"]["named_faces"] == 1
    assert "overlap" in r["q"]["flags"]
    assert r["q"]["assertions"]["face-q1-id1-candidate_ids"]["origin"].startswith("machine-proposed")
    assert "unknown" in r["r"]["flags"]


def test_documentary_intervals_and_metadata(album):
    _, r = album[0]()
    assert "date" in r["p"]["flags"] and "date" not in r["q"]["flags"]
    assert "conflict" not in r["p"]["flags"]
    assert "conflict" in r["q"]["flags"]
    assert r["q"]["conflicts"] == [["annotation-n", "annotation-m"], ["annotation-n", "estimate-0"]]
    claim = r["q"]["assertions"]["annotation-n"]
    assert (claim["author"], claim["time"]) == ("Tester", "2020")
    assert r["q"]["assertions"]["estimate-0"]["origin"] == AI
    assert r["p"]["scan"]["label"] == SCAN and "2021" not in str(r["p"]["assertions"])


def test_overlap_and_scan_do_not_create_conflict(album):
    album[3]["n"]["value"] = "1926"
    album[1]["q"]["date_taken"] = "2010"
    album[1]["r"]["source"] = " "
    album[1]["r"]["face_ids"] = []
    _, r = album[0]()
    assert "conflict" not in r["q"]["flags"]
    assert "provenance" in r["r"]["flags"] and "unknown" in r["r"]["flags"]


def test_text_conflict_same_target_only(album):
    for key, value, target in [("a", " <SAMPLE> ", "p"), ("b", "else", "p"), ("c", "unrelated", "p1")]:
        album[3][key] = dict(target_id=target, type="caption", value=value)
    _, r = album[0]()
    assert len(r["p"]["conflicts"]) == 2
    assert all("annotation-b" in pair for pair in r["p"]["conflicts"])


def test_duplicate_sha_and_external_pairs(album, tmp_path):
    research = tmp_path / "inputs"
    pair = dict(a="a0002.png", b="b0003.png")
    write(research / PAIRS[0], [pair, dict(a="z0001.png", b="missing")])
    write(research / PAIRS[1], dict(real=[pair], synthetic=[dict(a="z0001.png", b="b0003.png")]))
    tsv = research / PAIRS[2]
    tsv.write_text("a\tb\na0002.png\tb0003.png\n")
    m, r = album[0](research)
    assert m["counts"]["pairs"] == 2 and m["counts"]["exact_pairs"] == 1
    assert r["p"]["duplicates"][0]["differences"] == ["identity labels", "captions"]
    assert len(r["r"]["duplicates"][0]["sources"]) == 3
    assert all("duplicate" in row["flags"] for row in r.values())


def test_matching_annotations_no_disagreement(album):
    album[2]["id2"].update(name="Subject A", state="CONFIRMED")
    album[1]["q"]["caption"] = " <SAMPLE> "
    m, rows = album[0]()
    assert m["counts"]["flags"]["duplicate"] == 0 and m["counts"]["exact_pairs"] == 1
    assert not rows["r"]["duplicates"]


@pytest.fixture
def ledger(album, tmp_path):
    return Ledger(tmp_path / "feedback"), album[0]()[1]["p"]


def form(**fields):
    return dict(
        {
            "item": "caption",
            "action": "CORRECT",
            "value": "Revised",
            "reason": "Back",
            "author": "Reviewer",
            "source": "Print",
        },
        **fields,
    )


def test_append_undo_and_export(ledger):
    log, row = ledger
    first = log.append(row, form())
    old = log.path.read_bytes()
    second = log.append(row, form(action="UNSURE", revision=first["event_id"]))
    undo = log.append(row, form(action="UNDO", revision=second["event_id"]))
    assert undo["original_value"] == "<sample>" and undo["old_value"] is None
    assert undo["new_value"] == "Revised" and undo["reverts"] == second["event_id"]
    assert log.path.read_bytes().startswith(old) and active(log.events()) == [first]
    assert row["assertions"]["caption"]["value"] == "<sample>"
    assert json.loads(log.export("json")) == [first, second, undo]
    cells = list(csv.DictReader(io.StringIO(log.export("csv").decode())))
    for key in ("old_value", "new_value", "reason", "source", "author", "time", "event_id"):
        assert cells[0][key] == first[key]
    assert cells[2]["reverts"] == second["event_id"]


@pytest.mark.parametrize(
    "fields",
    [
        dict(action="UNDO"),
        dict(action="OTHER"),
        dict(reason="  "),
        dict(value=""),
        dict(item="new-face-p1", action="IDENTIFY"),
        dict(item="not-an-item"),
        dict(action="IDENTIFY"),
    ],
)
def test_invalid_decisions(ledger, fields):
    log, row = ledger
    with pytest.raises(ValueError):
        log.append(row, form(**fields))
    assert not log.events()


def test_stale_revision_and_incomplete_log(ledger):
    log, row = ledger
    log.append(row, form(action="ACCEPT", old_value="spoof"))
    with pytest.raises(ValueError):
        log.append(row, form())
    assert log.events()[0]["new_value"] == "<sample>"
    with log.path.open("ab") as stream:
        stream.write(b"{")
    with pytest.raises(ValueError):
        log.append(row, form(item="source"))
    with pytest.raises(ValueError):
        log.export("json")


def test_human_entry_and_safe_csv(ledger):
    log, row = ledger
    e = log.append(row, form(item="new-photo", action="IDENTIFY", value="=example", author=""))
    assert e["author"] == "owner" and e["original_value"] is None and e["source"] == "Print"
    assert "'=example" in log.export("csv").decode()
    assert json.loads(log.export("json"))[0]["new_value"] == "=example"
    with pytest.raises(ValueError):
        log.export("html")


@pytest.fixture
def server(album, tmp_path):
    album[0]()
    with Review(tmp_path / "bundle", tmp_path / "feedback") as s:
        thread = threading.Thread(target=s.serve_forever, kwargs=dict(poll_interval=0.01))
        thread.start()
        try:
            yield s
        finally:
            s.shutdown()
            thread.join()


def request(s, path="/", cookie=None, data=None, **headers):
    conn = http.client.HTTPConnection(*s.server_address, timeout=4)
    if cookie:
        headers["Cookie"] = cookie
    if data:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conn.request("POST" if data else "GET", path, urlencode(data) if data else None, headers)
    response = conn.getresponse()
    body = response.read()
    conn.close()
    return response, body


def login(s):
    res, _ = request(s, "/?token=" + s.token)
    assert res.status == 303 and res.headers["Location"] == "/"
    cookie = res.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return cookie.split(";")[0]


def test_loopback_and_token_all_routes(server):
    assert server.socket.getsockname()[0] == "127.0.0.1"
    for path in [
        "/",
        "/?token=no",
        "/photo?id=p",
        "/image?id=p",
        "/thumb?id=p",
        "/events.json",
        "/events.csv",
        "/review.css",
    ]:
        assert request(server, path)[0].status == 403
    cookie = login(server)
    assert request(server, cookie=cookie, Host="other")[0].status == 403
    assert request(server, cookie=cookie + "x")[0].status == 403
    assert request(server, "/image?id=unknown", cookie)[0].status == 404
    assert request(server, "/image?id=p", cookie)[1].startswith(b"\x89PNG")
    assert request(server, "/thumb?id=p", cookie)[1].startswith(b"\xff\xd8")
    assert not server.ledger.path.exists()


def test_detail_scan_label_grid_and_order(server):
    cookie = login(server)
    res, body = request(server, "/photo?id=p&order=counter", cookie)
    assert res.status == 200 and "no-store" in res.headers["Cache-Control"]
    assert SCAN.encode() in body and body.count(b"2021-10-01") == 1 and b"date_taken" not in body
    assert b'<span class="box"' in body and b"human-confirmed" in body
    assert b"&lt;sample&gt;" in body and b"<sample>" not in body
    assert b'rel="next" href="/photo?id=q&amp;order=counter' in body
    body = request(server, "/photo?id=q", cookie)[1].decode()
    assert AI in body and "1925–1930" in body and "machine-proposed" in body
    grid = request(server, "/?flag=date", cookie)[1]
    assert b"z0001" in grid and b"a0002" not in grid
    assert request(server, "/?flag=nope", cookie)[0].status == 400


def test_post_and_history(server):
    cookie = login(server)
    data = form(id="q", action="IDENTIFY", item="new-face-q1", csrf=server.csrf)
    assert request(server, "/decision", None, data)[0].status == 403
    assert request(server, "/decision", cookie, data, Origin="http://other")[0].status == 403
    assert request(server, "/decision", cookie, {**data, "csrf": "no"})[0].status == 403
    assert not server.ledger.events()
    assert request(server, "/decision", cookie, data)[0].status == 303
    assert b"History (1)" in request(server, "/photo?id=q", cookie)[1]
    assert json.loads(request(server, "/events.json", cookie)[1])[0]["new_value"] == "Revised"
    assert b"Revised" in request(server, "/events.csv", cookie)[1]


def test_changed_original_refused(server, tmp_path):
    cookie = login(server)
    body = form(id="p", csrf=server.csrf)
    (tmp_path / "archive/raw_photos/z0001.png").write_bytes(b"different")
    for route in ("image", "thumb"):
        assert request(server, f"/{route}?id=p", cookie)[0].status == 409
    assert request(server, "/decision", cookie, body)[0].status == 409
    assert not server.ledger.events()


def test_browser_form_origin_and_pending_navigation(server):
    cookie = login(server)
    res, _ = request(server, "/photo?id=p", cookie)
    assert res.headers["Referrer-Policy"] == "same-origin"
    data = form(id="p", csrf=server.csrf, flag="pending", order="counter")
    res, _ = request(server, "/decision", cookie, data, Origin="http://" + server.authority)
    assert res.status == 303
    assert b'rel="next"' in request(server, res.headers["Location"], cookie)[1]
    assert b"z0001" not in request(server, "/?flag=pending", cookie)[1]


def test_scan_annotation_and_human_history(album):
    album[3]["scan"] = dict(target_id="r", type="date_taken", value="2001")
    album[2]["id3"]["history"] = [dict(action="rename", actor="owner")]
    _, rows = album[0]()
    assert rows["r"]["assertions"]["annotation-scan"]["kind"] == SCAN
    assert "date" in rows["r"]["flags"] and "correction" in rows["r"]["flags"]
