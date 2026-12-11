"""Independent archive acceptance E1–E4. Exercise the real list and detail loaders through a capped database."""

from types import SimpleNamespace

import pytest

from tests.test_archive_contract_people import synthetic_archive


class _Query:
    """A fresh request per page. Count is pre-range and only returned on explicit request."""

    def __init__(self, db, table):
        self.db, self.table = db, table
        self.rows = db.rows.get(table, [])
        self.start, self.stop = 0, len(self.rows)
        self.ordering = []
        self.count = self.columns = None

    def select(self, columns="*", count=None):
        self.columns, self.count = columns, count
        return self

    def eq(self, key, value):
        return self.in_(key, {value})

    def in_(self, key, values):
        self.rows = [row for row in self.rows if row[key] in values]
        return self

    def order(self, key, desc=False):
        self.ordering.append((key, desc))
        return self

    def range(self, first, last):
        self.start, self.stop = first, last + 1
        return self

    def execute(self):
        if self.table in self.db.broken:
            raise RuntimeError("Synthetic link source unavailable")
        rows = self.rows
        for key, desc in reversed(self.ordering):
            rows = sorted(rows, key=lambda row: row[key], reverse=desc)
        count = len(rows) if self.count == "exact" and self.table not in self.db.no_count else None
        page = rows[self.start : min(self.stop, self.start + self.db.cap)]
        if self.columns != "*":
            page = [{key.strip(): row[key.strip()] for key in self.columns.split(",")} for row in page]
        return SimpleNamespace(data=page, count=count)


def _event(eid, title, year=1925):
    return dict(id=eid, event_type="other", event_year=year, title=title)


class _EventDB:
    def __init__(self, cap=1000):
        self.cap = cap
        self.no_count = set()
        self.broken = set()
        self.rows = {"life_events": [], "event_participants": [], "event_photos": []}

    def table(self, table):
        return _Query(self, table)


@pytest.mark.parametrize("cap", [1000, 7])
@pytest.mark.parametrize("page", ["/events", "/events?identity_id=ident-a"])
def test_own_event_beyond_the_first_page(monkeypatch, tmp_path, cap, page):
    db = _EventDB(cap)
    for i in range(cap):
        eid = f"event-{i:04}"
        db.rows["life_events"].append(_event(eid, f"Foreign marker {i}", year=1970))
        db.rows["event_participants"].append(dict(event_id=eid, identity_id="ident-b"))
    db.rows["life_events"].append(_event("local", "Local late marker"))
    db.rows["event_participants"].append(dict(event_id="local", identity_id="ident-a"))
    client = synthetic_archive(monkeypatch, tmp_path, db)
    direct = client.get("/c/rhodes/events/local")
    assert direct.status_code == 200 and "Local late marker" in direct.text
    listing = client.get(f"/c/rhodes{page}")
    assert listing.status_code == 200 and listing.text.count("Local late marker") == 1
    assert "Foreign marker" not in listing.text


def test_identity_filter_pages_its_own_link_query(monkeypatch, tmp_path):
    db = _EventDB(cap=3)
    for i in range(4):
        eid = f"ev-{i}"
        db.rows["life_events"].append(_event(eid, f"Local entry {i}", year=1930 + i))
        db.rows["event_participants"].append(dict(event_id=eid, identity_id="ident-a"))
    db.rows["life_events"].append(_event("other", "Unrelated entry"))
    db.rows["event_participants"].append(dict(event_id="other", identity_id="ident-joint"))
    client = synthetic_archive(monkeypatch, tmp_path, db)
    listing = client.get("/events?identity_id=ident-a")
    assert listing.status_code == 200
    assert all(listing.text.count(f"Local entry {i}") == 1 for i in range(4))
    assert "Unrelated entry" not in listing.text


@pytest.mark.parametrize("cap", [1000, 7])
@pytest.mark.parametrize(
    "source,field,own,marker,foreign",
    [
        ("event_participants", "identity_id", "ident-a", "Fixture Alpha", "ident-b"),
        ("event_photos", "photo_id", "a_only", "fixture-a_only.jpg", "b_only"),
    ],
)
def test_own_link_after_first_page_in_detail(monkeypatch, tmp_path, cap, source, field, own, marker, foreign):
    db = _EventDB(cap)
    db.rows["life_events"] = [_event("mixed", "Mixed gathering")]
    # All distinct links. The first one has real foreign evidence. The rest have no local proof.
    db.rows[source] = [{"event_id": "mixed", field: foreign}]
    db.rows[source].extend({"event_id": "mixed", field: f"000-unproven-{i:04}"} for i in range(cap - 1))
    db.rows[source].append({"event_id": "mixed", field: own})
    client = synthetic_archive(monkeypatch, tmp_path, db)
    listing = client.get("/events")
    assert listing.status_code == 200 and "Mixed gathering" in listing.text
    detail = client.get("/events/mixed")
    assert detail.status_code == 200 and "Mixed gathering" in detail.text and marker in detail.text
    assert foreign not in detail.text and "000-unproven" not in detail.text


@pytest.mark.parametrize("missing", [None, "event_participants", "event_photos"])
@pytest.mark.parametrize("admin", [True, False])
def test_unassigned_event_needs_admin_and_verified_absence(monkeypatch, tmp_path, missing, admin):
    db = _EventDB()
    db.rows["life_events"] = [_event("empty", "Setup marker")]
    if missing:
        db.no_count.add(missing)
    client = synthetic_archive(monkeypatch, tmp_path, db, admin=admin)
    listing = client.get("/c/rhodes/events")
    detail = client.get("/c/rhodes/events/empty")
    allowed = admin and missing is None
    assert listing.status_code == 200
    assert detail.status_code == (200 if allowed else 404)
    assert ("Setup marker" in detail.text) is allowed
    assert ("Setup marker" in listing.text) is allowed


@pytest.mark.parametrize("source", ["event_photos", "event_participants"])
def test_independent_ownership_with_one_failed_link_source(monkeypatch, tmp_path, source):
    db = _EventDB()
    db.broken.add(source)
    db.rows["life_events"] = [_event("owned", "Owned event"), _event("unproven", "Unproven event")]
    db.rows["event_participants"] = [dict(event_id="owned", identity_id="ident-a")]
    db.rows["event_photos"] = [dict(event_id="owned", photo_id="a_only")]
    client = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    listing = client.get("/events")
    assert listing.status_code == 200 and "Owned event" in listing.text and "Unproven event" not in listing.text
    detail = client.get("/events/owned")
    assert detail.status_code == 200 and "Owned event" in detail.text
    assert client.get("/events/unproven").status_code == 404


def test_ambiguous_identity_cannot_confer_event_ownership(monkeypatch, tmp_path):
    db = _EventDB()
    db.rows["life_events"] = [_event("owned", "Owned event"), _event("collision", "Collision marker")]
    db.rows["event_participants"] = [
        dict(event_id="owned", identity_id="ident-joint"),
        dict(event_id="collision", identity_id="ident-dup"),
    ]
    client = synthetic_archive(monkeypatch, tmp_path, db)
    for prefix in ("/c/rhodes", "/c/fox-family"):
        listing = client.get(f"{prefix}/events")
        assert listing.status_code == 200 and "Owned event" in listing.text and "Collision marker" not in listing.text
        assert client.get(f"{prefix}/events/collision").status_code == 404
