"""Synthetic album with dates in the distant future. No private records."""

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
        date_taken="3021-10-01",
        face_boxes={"p1": [10, 30, 40, 70]},
        source_url="",
        caption="<sample>",
        notes="Margin 2920",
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
        "n": dict(type="year", value="2923", target_id="q", submitted_by="Tester", submitted_at="3020"),
        "m": dict(type="date", value="2926–2928", target_id="q"),
    }
    audit = [dict(target_id="q1", action="rename", actor="human"), dict(target_id="r", action="merge", actor="system")]
    dates = [dict(photo_id="q", best_year_estimate=2927, probable_range=[2925, 2930], source="gemini")]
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
    estimate = next(k for k in r["q"]["assertions"] if k.startswith("estimate-"))
    assert r["q"]["conflicts"] == [["annotation-n", "annotation-m"], ["annotation-n", estimate]]
    claim = r["q"]["assertions"]["annotation-n"]
    assert (claim["author"], claim["time"]) == ("Tester", "3020")
    assert r["q"]["assertions"][estimate]["origin"] == AI
    assert r["p"]["scan"]["label"] == SCAN and "3021" not in str(r["p"]["assertions"])


def test_overlap_and_scan_do_not_create_conflict(album):
    album[3]["n"]["value"] = "2926"
    album[1]["q"]["date_taken"] = "3010"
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
    row = album[0]()[1]["p"]
    digest = hashlib.sha256((tmp_path / "bundle/manifest.json").read_bytes()).hexdigest()
    return Ledger(tmp_path / "feedback", digest), row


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
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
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
    assert SCAN.encode() in body and body.count(b"3021-10-01") == 1 and b"date_taken" not in body
    assert b'<span class="box"' in body and b"human-confirmed" in body
    assert b"&lt;sample&gt;" in body and b"<sample>" not in body
    assert b'rel="next" href="/photo?id=q&amp;order=counter' in body
    body = request(server, "/photo?id=q", cookie)[1].decode()
    assert AI in body and "2925–2930" in body and "machine-proposed" in body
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
    album[3]["scan"] = dict(target_id="r", type="date_taken", value="3001")
    album[2]["id3"]["state"] = "CONFIRMED"
    album[2]["id3"]["history"] = [dict(action="rename", actor="owner")]
    _, rows = album[0]()
    assert rows["r"]["assertions"]["annotation-scan"]["kind"] == SCAN
    assert "date" in rows["r"]["flags"] and "correction" in rows["r"]["flags"]


def add_crops(tmp_path, album):
    root = tmp_path / "archive"
    crops = root / "app/static/crops"
    crops.mkdir(parents=True)
    for name in ("inbox_one.jpg", "z0001_2.5_1.jpg"):
        Image.new("RGB", (14, 13), "cyan").save(crops / name)
    album[1]["p"].update(face_ids=["inbox_one", "z0001:face1"], face_boxes={})
    album[2]["id1"]["anchor_ids"] = ["inbox_one", "z0001:face1"]
    return crops


def geometry_fixture(tmp_path, *entries):
    import numpy as np

    path = tmp_path / "archive/data/embeddings.npy"
    path.parent.mkdir(exist_ok=True)
    np.save(path, np.array(entries, dtype=object))
    return path


def test_project_positions_and_no_vector_fields(tmp_path, album):
    crops = add_crops(tmp_path, album)
    # Sentinel strings stand in for out-of-scope fields. No biometric data.
    path = geometry_fixture(
        tmp_path,
        dict(
            filename="z0001.png",
            face_id="inbox_one",
            bbox=[-2, 1, 15, 200],
            mu="NEVER_COPY",
            sigma_sq="NEVER_COPY",
            embedding="NEVER_COPY",
            vector="NEVER_COPY",
        ),
        dict(filename="z0001.png", bbox="[13,20,23,30]", embeddings="NEVER_COPY"),
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    m, rows = album[0]()
    assert m["geometry"]["sha256"] == digest == hashlib.sha256(path.read_bytes()).hexdigest()
    assert m["geometry"]["clipped"] == 1
    assert m["counts"]["boxes"] == m["counts"]["crops"] == 2
    faces = rows["p"]["faces"]
    assert [f["box"] for f in faces] == [[0, 1, 15, 150], [13, 20, 23, 30]]
    assert faces[1]["crop"]["path"] == str(crops / "z0001_2.5_1.jpg")

    def check(value):
        if isinstance(value, dict):
            for key, item in value.items():
                assert key.casefold() not in {"mu", "sigma_sq", "descriptor", "features"}
                assert "embed" not in key.casefold() and "vector" not in key.casefold()
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)
        else:
            assert value != "NEVER_COPY"

    for file in (tmp_path / "bundle").iterdir():
        assert file.suffix == ".json"
        check(json.loads(file.read_text()))
    assert all(set(f) == {"id", "box", "crop", "labels", "named"} for f in faces)


@pytest.mark.parametrize("status", ["missing", "unreadable"])
def test_crops_survive_unavailable_geometry(tmp_path, album, status):
    add_crops(tmp_path, album)
    if status == "unreadable":
        geometry_fixture(tmp_path).write_bytes(b"bad file")
    m, rows = album[0]()
    assert m["geometry"]["status"] == status and m["counts"]["boxes"] == 0
    assert all(f["crop"] and f["box"] is None for f in rows["p"]["faces"])


@pytest.mark.parametrize("box", [[1, 2, 3], ["x", 1, 2, 3], [0, 0, float("nan"), 3], [10, 8, 2, 3], [150, 1, 170, 15]])
def test_invalid_positions_omitted(album, tmp_path, box):
    add_crops(tmp_path, album)
    geometry_fixture(
        tmp_path,
        dict(filename="z0001.png", face_id="inbox_one", bbox=box),
        dict(filename="wrong.png", face_id="z0001:face1", bbox=[2, 2, 10, 10]),
    )
    assert album[0]()[0]["counts"]["boxes"] == 0


def test_ambiguous_sources_do_not_assign_a_crop_or_box(album, tmp_path):
    crops = add_crops(tmp_path, album)
    (crops / "inbox_one.jpg").unlink()
    (crops / "inbox_one.jpg").symlink_to(crops / "z0001_2.5_1.jpg")
    Image.new("RGB", (4, 5)).save(crops / "z0001_4.0_1.jpg")
    entry = dict(filename="z0001.png", face_id="inbox_one", bbox=[5, 5, 25, 25])
    geometry_fixture(tmp_path, entry, entry)
    m, rows = album[0]()
    assert m["counts"]["crops"] == m["counts"]["boxes"] == 0


@pytest.fixture
def located(album, tmp_path):
    crops = add_crops(tmp_path, album)
    geometry_fixture(
        tmp_path,
        dict(filename="z0001.png", face_id="inbox_one", bbox=[5, 5, 25, 25]),
        dict(filename="z0001.png", bbox=[30, 33, 65, 75]),
    )
    album[2]["id1"]["candidate_ids"] = ["r1"]
    album[2]["id2"]["name"] = "Inbox name"
    album[3]["approval"] = dict(type="name_suggestion", value="Approved text", target_id="id1", status="approved")
    album[3]["pending"] = dict(type="name_suggestion", value="Pending text", target_id="r1", status="pending")
    album[3]["manual"] = dict(type="note", value="RÜCKSEITE", target_id="q", submitted_by="admin")
    album[3]["machine"] = dict(type="caption", value="machine text", target_id="q", provenance="model")
    album[3]["extra"] = dict(type="caption", value="Subject A longer", target_id="q")
    album[0]()
    with Review(tmp_path / "bundle", tmp_path / "feedback") as s:
        thread = threading.Thread(target=s.serve_forever, kwargs=dict(poll_interval=0.01))
        thread.start()
        try:
            yield s, crops
        finally:
            s.shutdown()
            thread.join()


def test_scoped_crop_route_and_stale_or_missing_crop(located):
    server, crops = located
    cookie = login(server)
    url = "/crop?id=p&face=inbox_one"
    assert request(server, url)[0].status == 403
    assert request(server, "/crop?id=q&face=inbox_one", cookie)[0].status == 404
    assert request(server, "/crop?id=p&face=../other", cookie)[0].status == 404
    res, data = request(server, url, cookie)
    crop = crops / "inbox_one.jpg"
    assert res.headers["Content-Type"] == "image/jpeg" and data == crop.read_bytes()
    assert "no-store" in res.headers["Cache-Control"]
    crop.write_bytes(b"changed")
    assert request(server, url, cookie)[0].status == 409
    crop.unlink()
    assert request(server, url, cookie)[0].status == 404


def test_search_confirmed_names_and_literal_human_text(located):
    s, _ = located
    cookie = login(s)

    def results(term, **options):
        return request(s, "/?" + urlencode(dict(q=term, **options)), cookie)[1].decode()

    assert request(s, "/names")[0].status == 403
    page = request(s, "/names", cookie)[1].decode()
    assert "Subject A</b><span>1 photo</span>" in page
    assert "Subject B" not in page and "Inbox name" not in page
    assert "/?name=Subject+A" in page
    assert results("", name="Subject A").count('class="card"') == 1
    assert results("bJeCt a").count('class="card"') == 2
    assert results("bJeCt a", flag="provenance").count('class="card"') == 1
    assert "z0001.png" in results("AMPLE")
    assert results("Approved text").count('class="card"') == 1
    assert "z0001.png" in results("approved text")
    assert b"Approved text" not in request(s, "/photo?id=r", cookie)[1]
    assert 'class="card"' not in results("pending text")
    assert "z0001.png" in results("mARGin")
    assert "a0002.png" in results("rück")
    for text in ("subject b", "Inbox name", "machine text", "3021-10", "Tester", "gemini", "<script>"):
        html = results(text)
        assert 'class="card"' not in html and "<script>" not in html
    detail = request(s, "/photo?id=p&q=subject&order=counter", cookie)[1]
    assert b'rel="next" href="/photo?id=q&amp;order=counter&amp;flag=&amp;q=subject' in detail
    assert b"INBOX" in request(s, "/photo?id=q", cookie)[1]
    assert b"PROPOSED" in request(s, "/photo?id=r", cookie)[1]


def test_face_action_scope_and_history(located):
    s, _ = located
    cookie = login(s)
    detail = request(s, "/photo?id=p", cookie)[1].decode()
    assert detail.count('class="box"') == detail.count("data-locate=") == 2
    assert "CONFIRMED · human-confirmed" in detail
    assert "/crop?id=p&amp;face=inbox_one" in detail
    first, second = s.rows["p"]["faces"]
    revision = ""
    for action in ("ACCEPT", "CORRECT", "UNSURE", "UNDO"):
        payload = form(
            id="p", item=first["labels"][0], action=action, csrf=s.csrf, revision=revision, name="Subject A", q="ubJ"
        )
        res, _ = request(s, "/decision", cookie, payload)
        assert res.status == 303 and "name=Subject+A" in res.headers["Location"] and "q=ubJ" in res.headers["Location"]
        event = s.ledger.events()[-1]
        assert event["original_value"] == "Subject A" and event["item"] == first["labels"][0]
        revision = event["event_id"]
    assert event["new_value"] == "Revised"
    first_html, second_html = request(s, "/photo?id=p", cookie)[1].decode().split('id="record-2"')
    assert "History (4)" in first_html and "Revised" in first_html
    assert "History (" not in second_html and second["labels"][0] in second_html
    assert b'class="card"' not in request(s, "/?q=revised", cookie)[1]


def test_same_confirmed_person_on_two_faces_is_flagged(album):
    album[1]["p"]["face_ids"] = ["p1", "p2"]
    album[2]["id1"]["anchor_ids"] = ["p1", "p2"]
    _, r = album[0]()
    assert "repeat" in r["p"]["flags"]
    assert "repeat" not in r["q"]["flags"] and "repeat" not in r["r"]["flags"]


def test_repeat_ignores_candidates_placeholders_and_merged(album):
    album[1]["q"]["face_ids"] = ["q1", "q2"]
    album[2]["id2"]["anchor_ids"] = ["q1", "q2"]  # INBOX placeholder: not a human label
    album[1]["r"]["face_ids"] = ["r1", "r2"]
    album[2]["id1"]["candidate_ids"] = ["r1", "r2"]  # machine-proposed candidates
    _, r = album[0]()
    assert "repeat" not in r["q"]["flags"] and "repeat" not in r["r"]["flags"]
    assert "repeat" not in r["p"]["flags"]


@pytest.mark.parametrize("case", ["candidate", "PROPOSED", "INBOX", "placeholder", "merged", "CONFIRMED"])
def test_identity_context_requires_a_confirmed_anchor(album, case):
    from tools.review.browse import matches_text
    from tools.review.pages import detail

    identity = album[2]["id3"]
    identity.update(
        state="CONFIRMED",
        history=[dict(action="rename", actor="admin")],
        merge_history=[dict(merged_by="web", faces_added=dict(anchors=["r1"]))],
    )
    if case == "candidate":
        identity.update(anchor_ids=[], candidate_ids=["r1"])
    elif case == "placeholder":
        identity["name"] = "Unidentified 1"
    elif case == "merged":
        identity["merged_into"] = "id1"
    else:
        identity["state"] = case
    album[3]["private"] = dict(target_id="id3", type="note", value="Restricted context")
    album[4].append(dict(action="edit", actor="owner", identity_id="id3", face_id="r1"))
    m, rows = album[0]()
    row = rows["r"]
    html = detail(m, rows, [], row, "filename", "", list(rows), "csrf")
    eligible = case == "CONFIRMED"
    assert ("Restricted context" in html) == eligible
    assert ("correction" in row["flags"]) == eligible
    assert matches_text(row, "restricted", "") == eligible
    assert matches_text(row, "subject b", "") == eligible
    assert ("confirmed identity anchor" in html) == eligible
    if case == "candidate":
        assert "Target · r1 · Link · candidate" in html


def test_non_photo_dates_and_estimates_do_not_supply_documentary_evidence(album):
    from tools.review.pages import detail

    for target, kind in (("id1", "year"), ("p1", "date")):
        album[3][target] = dict(type=kind, value="2900", target_id=target, created_at="Yesterday")
    album[5].append(dict(photo_id="p", best_year_estimate=2954, probable_range=[2952, 2956]))
    m, rows = album[0]()
    row = rows["p"]
    assert "date" in row["flags"] and "conflict" not in row["flags"]
    assert "date" not in rows["q"]["flags"]
    html = detail(m, rows, [], row, "filename", "", list(rows), "csrf")
    assert html.count("person/face date, not photo date") == 2
    assert "No photo date evidence" in html and AI in html
    assert "Record time, not a photo date · Yesterday" in html
    assert "Target · id1 · Link · confirmed identity anchor" in html
    assert "Target · p1 · Link · direct face" in html and "Target · p · Link · photo" in html


def test_rejected_print_excluded_across_lists(album, tmp_path):
    research = tmp_path / "pairs"
    write(research / PAIRS[0], [dict(a="a0002.png", b="b0003.png")])
    tsv = research / PAIRS[2]
    tsv.parent.mkdir(parents=True)
    tsv.write_text("a\tb\treview_status\nb0003.png\ta0002.png\tREJECTED\n")
    m, rows = album[0](research)
    assert m["counts"]["pairs"] == m["counts"]["exact_pairs"] == 1
    assert not rows["r"]["duplicates"] and "duplicate" not in rows["r"]["flags"]


@pytest.mark.parametrize("orientation", range(1, 9))
def test_raw_boxes_follow_display_orientation(album, tmp_path, orientation):
    from PIL import ImageDraw, ImageOps
    from tools.review.pages import viewer

    # Raw x coordinates extend beyond the display width for the rotated cases.
    path = tmp_path / "archive/raw_photos/turn.jpg"
    exif = Image.Exif()
    exif[274] = orientation
    image = Image.new("L", (150, 100))
    ImageDraw.Draw(image).rectangle((110, 20, 144, 49), fill=255)
    image.save(path, exif=exif)
    image.getexif()[274] = orientation
    expected = ImageOps.exif_transpose(image)
    album[1]["p"].update(path="raw_photos/turn.jpg", face_boxes={})
    geometry_fixture(tmp_path, dict(filename="turn.jpg", face_id="p1", bbox=[110, 20, 145, 50]))
    manifest, rows = album[0]()
    row = rows["p"]
    assert (row["width"], row["height"]) == expected.size
    assert row["faces"][0]["box"] == list(expected.getbbox())
    assert manifest["geometry"]["clipped"] == 0 and manifest["counts"]["boxes"] == 1
    if orientation == 6:
        assert row["faces"][0]["box"] == [50, 110, 80, 145]
        assert "left:50.0%;top:73.333" in viewer(row)
        assert "width:30.0%;height:23.333" in viewer(row)
        with Review(tmp_path / "bundle", tmp_path / "feedback") as s:
            thread = threading.Thread(target=s.serve_forever, kwargs=dict(poll_interval=0.01))
            thread.start()
            try:
                res, raw = request(s, "/image?id=p", login(s))
                assert res.status == 200 and raw == path.read_bytes()
                assert hashlib.sha256(raw).hexdigest() == row["sha256"]
            finally:
                s.shutdown()
                thread.join()


def test_estimate_keys_survive_reordering_and_change_with_content(album):
    from tools.review.build_bundle import documentary

    estimates = [dict(best_year_estimate=y) for y in [2901, 2902]]

    def project(labels):
        row = dict(
            id="test",
            faces=[],
            assertions={},
            missing=[],
            flags=[],
            conflicts=[],
            source="",
            collection="",
            source_url="",
        )
        documentary(row, [], labels)
        return {k: a["value"] for k, a in row["assertions"].items() if a["origin"] == AI}

    original = project(estimates)
    assert original == project(reversed(estimates))
    estimates[1]["best_year_estimate"] = 2903
    assert len(set(original) & set(project(estimates))) == 1


@pytest.mark.parametrize("change", ["sha256", "value", "removed", "absent"])
def test_stale_receipts_do_not_count_or_prepopulate(server, change):
    cookie = login(server)
    row = server.rows["p"]
    event = server.ledger.append(row, form())
    if change == "sha256":
        row["sha256"] = "0" * 64
    elif change == "value":
        row["assertions"]["caption"]["value"] = "Updated"
    elif change == "removed":
        del row["assertions"]["caption"]
    else:
        del server.rows["p"]
        for ids in server.manifest["orders"].values():
            ids.remove("p")
    if change in ("sha256", "value"):
        with pytest.raises(ValueError, match="Evidence changed"):
            server.ledger.append(row, form(action="ACCEPT", revision=event["event_id"]))
    html = request(server, "/", cookie)[1]
    assert b"Decisions on <b>0 of" in html and b"0 current corrections" in html
    assert b'class="card"' not in request(server, "/?flag=reviewed", cookie)[1]
    if change != "absent":
        assert b"z0001.png" in request(server, "/?flag=pending", cookie)[1]
        html = request(server, "/photo?id=p", cookie)[1]
        assert b"Decided on earlier evidence" in html and b'class="human"' not in html
        assert event["event_id"].encode() in html


def test_legacy_ledger_reads_and_new_manifest_hash(server, tmp_path):
    log = server.ledger
    row = server.rows["p"]
    entry = log.append(row, form(action="ACCEPT"))
    assert entry["manifest_sha256"] == hashlib.sha256((tmp_path / "bundle/manifest.json").read_bytes()).hexdigest()
    assert entry["version"] == 2
    entry.pop("manifest_sha256")
    entry["version"] = 1
    log.path.write_text(json.dumps(entry) + "\n")
    assert log.events() == [entry]
    assert b"Decisions on <b>1 of 3" in request(server, "/", login(server))[1]
    undo = log.append(row, form(action="UNDO", revision=entry["event_id"]))
    assert undo["version"] == 2 and undo["reverts"] == entry["event_id"]
    assert json.loads(log.export("json")) == [entry, undo]
    old, new = csv.DictReader(io.StringIO(log.export("csv").decode()))
    assert old["manifest_sha256"] == "" and new["manifest_sha256"] == undo["manifest_sha256"]


@pytest.mark.parametrize(
    "field,bad",
    [
        ("version", True),
        ("version", 3),
        ("event_id", "<b>"),
        ("sha256", "bad"),
        ("time", 42),
        ("photo_id", []),
        ("author", {}),
        ("reason", None),
        ("source", 9),
        ("reverts", 0),
        ("action", "UNKNOWN"),
        ("item", False),
        ("new_value", []),
        ("manifest_sha256", None),
    ],
)
def test_invalid_event_rejected(ledger, field, bad):
    log, row = ledger
    event = log.append(row, form())
    event[field] = bad
    with pytest.raises(ValueError, match="Invalid ledger record"):
        log.read(io.BytesIO((json.dumps(event) + "\n").encode()))


@pytest.mark.parametrize("tail", [b"[]\n", b"null\n", b"bad\n", b'{"version":'])
def test_invalid_ledger_page_blocks_read_export_and_write(server, tail):
    log = server.ledger
    cookie = login(server)
    log.append(server.rows["p"], form())
    with log.path.open("ab") as stream:
        stream.write(tail)
    before = log.path.read_bytes()
    for path in ("/", "/photo?id=p", "/events.csv", "/events.json", "/decision"):
        data = form(id="p", item="source", csrf=server.csrf) if path == "/decision" else None
        res, body = request(server, path, cookie, data)
        assert res.status == 500 and b"Review paused" in body and b"line 2" in body
        assert b"back up events.jsonl" in body and b"Revised" not in body
    assert log.path.read_bytes() == before


def test_concurrent_append_and_parent_fsync(ledger, monkeypatch):
    import os
    import stat
    from concurrent.futures import ThreadPoolExecutor

    log, row = ledger
    calls = []
    sync = os.fsync

    def record(fd):
        calls.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        sync(fd)

    monkeypatch.setattr(os, "fsync", record)
    barrier = threading.Barrier(2)

    def save(item):
        barrier.wait(timeout=5)
        return log.append(row, form(item=item))

    # Main thread plus one worker, both contend on first creation and append.
    with ThreadPoolExecutor(max_workers=1) as pool:
        left = pool.submit(save, "source")
        right = save("caption")
        ids = {left.result()["event_id"], right["event_id"]}
    assert len(ids) == 2 and {e["event_id"] for e in log.events()} == ids
    assert calls.count(True) == 1 and calls.count(False) == 2


@pytest.mark.parametrize("prefix", ["+", "-", "@", "\t="])
def test_csv_prefixes_untrusted_fields(ledger, prefix):
    log, row = ledger
    payload = prefix + "formula"
    row["assertions"]["caption"]["value"] = payload
    event = log.append(row, form(value=payload + "2", author=payload, reason=payload, source=payload))
    (csv_row,) = csv.DictReader(io.StringIO(log.export("csv").decode()))
    for key in ("old_value", "original_value", "new_value", "author", "source", "reason"):
        assert csv_row[key] == "'" + event[key]
    assert json.loads(log.export("json")) == [event]


def test_html_round_trip_escapes_all_human_inputs(server):
    cookie = login(server)
    payload = '<script>alert("test")</script>'
    data = form(id="p", csrf=server.csrf, reason=payload, source=payload, author=payload, value=payload)
    assert request(server, "/decision", cookie, data)[0].status == 303
    body = request(server, "/photo?id=p", cookie)[1].decode()
    assert payload not in body and body.count("&lt;script&gt;") >= 7
    (event,) = json.loads(request(server, "/events.json", cookie)[1])
    assert all(event[field] == payload for field in ("source", "author", "reason", "new_value"))


def test_local_headers_cookie_and_host(server):
    cookie = login(server)
    assert request(server, cookie=cookie, Host=f"localhost:{server.server_port}")[0].status == 403
    assert request(server, cookie="bad foreign cookie; " + cookie + "; malformed")[0].status == 200
    assert request(server, cookie=cookie + "; " + cookie)[0].status == 403
    for path in ("/", "/thumb?id=p", "/image?id=p", "/events.json"):
        res, _ = request(server, path, cookie)
        assert res.headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]
    assert request(server, "/names?token=" + server.token)[0].status == 403
    assert request(server, "/?token=" + server.token, cookie, dict(x="a"))[0].status == 403


def test_post_limits_fail_closed(server):
    cookie = login(server)
    data = form(id="p", csrf=server.csrf)
    for extra, headers in [
        ({"value": "x" * 65537}, {}),
        ({str(i): "x" for i in range(16)}, {}),
        ({}, {"Content-Type": "application/json"}),
    ]:
        res, _ = request(server, "/decision", cookie, {**data, **extra}, **headers)
        assert res.status == 400
    assert not server.ledger.path.exists()
