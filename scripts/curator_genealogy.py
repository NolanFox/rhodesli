"""Read-only, collection-scoped lookup from local GEDCOM snapshots."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit
from tempfile import TemporaryDirectory

from rhodesli_ml.importers.gedcom_parser import parse_gedcom
from scripts.curator_evidence import bounded_text, local_database


MAX_GEDCOM_BYTES = 8 * 1024 * 1024
MAX_RESULTS = 30
_PERSON_REF = re.compile(r"gedcom:[a-f0-9]{16}:[a-f0-9]{24}:[a-f0-9]{32}\Z")
_TOP_RECORD = re.compile(r"^0[ \t]+(@[^@\s]+@)[ \t]+(\w+)\b", re.MULTILINE)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS source (
    id INTEGER PRIMARY KEY, collection_ref TEXT NOT NULL, digest TEXT NOT NULL,
    filename TEXT NOT NULL, header_date TEXT NOT NULL, person_count INTEGER NOT NULL,
    omitted_count INTEGER NOT NULL, UNIQUE (collection_ref, digest)
);
CREATE TABLE IF NOT EXISTS person (
    id TEXT PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id), xref TEXT NOT NULL,
    name TEXT NOT NULL, alternate_names TEXT NOT NULL, name_key TEXT NOT NULL, search_key TEXT NOT NULL,
    birth TEXT NOT NULL, death TEXT NOT NULL, parents TEXT NOT NULL, partners TEXT NOT NULL,
    UNIQUE(source_id, xref)
);
CREATE INDEX IF NOT EXISTS scoped_names ON person(source_id, name_key);
"""


_MIGRATIONS = {
    "source": {"research_indexed": "INTEGER NOT NULL DEFAULT 0"},
    "person": {"citations": "TEXT NOT NULL DEFAULT '[]'", "children": "TEXT NOT NULL DEFAULT '[]'"},
}


def _db(workspace, *, write=False):
    return local_database(workspace, "curator-genealogy.sqlite3", _SCHEMA, _MIGRATIONS, write=write, version=4)


def _name_key(value):
    folded = unicodedata.normalize("NFKD", value.casefold())
    cleaned = "".join(character for character in folded if not unicodedata.combining(character))
    return " ".join(re.findall(r"[^\W_]+", cleaned, flags=re.UNICODE))


def _ref(collection_ref, digest, xref):
    scope = hashlib.sha256(collection_ref.encode()).hexdigest()[:16]
    pointer = hashlib.sha256(xref.encode()).hexdigest()[:32]
    return f"gedcom:{scope}:{digest[:24]}:{pointer}"


def _header_details(content):
    if not 0 < len(content) <= MAX_GEDCOM_BYTES:
        raise ValueError("Choose one GEDCOM file up to 8 MB.")
    try:
        text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError:
        raise ValueError("This file has an unsupported encoding. Export your GEDCOM as UTF-8.") from None
    if not text or text.split("\n", 1)[0].strip() != "0 HEAD" or "\x00" in text:
        raise ValueError("The file must start with a GEDCOM header.")
    header = re.split(r"\n0[ \t]+", text, maxsplit=1)[0]
    char = re.search(r"^1 CHAR (.+?)\s*$", header, re.MULTILINE)
    if char and char.group(1).upper() not in {"UTF-8", "ASCII"}:
        raise ValueError("Export the source again using UTF-8 GEDCOM encoding.")
    if not re.search(r"^0 TRLR[ \t]*$", text.rstrip(), re.MULTILINE) or not text.rstrip().endswith("0 TRLR"):
        raise ValueError("The GEDCOM export is missing its final trailer. Export the complete file again.")
    seen = set()
    for match in _TOP_RECORD.finditer(text):
        pointer = match.group(1)
        if pointer in seen:
            raise ValueError(
                "This GEDCOM uses the same record pointer twice. Resolve duplicate pointers before importing."
            )
        seen.add(pointer)
    header_date = re.search(r"^1 DATE ([^\n]+)", header, re.MULTILINE)
    return text, header_date.group(1).strip()[:80] if header_date else ""


def _date(event):
    return event.raw_date[:200].strip() if event and event.raw_date else ""


def _relations(people):
    by_pointer = {person.xref_id: person.full_name or "Name not recorded" for person in people}
    return json.dumps([{"xref": xref, "name": name} for xref, name in by_pointer.items()], ensure_ascii=False)


def web_citation(value):
    try:
        parsed = urlsplit(value or "")
        if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return ""


def _citations(parsed, person):
    facts = [("Person", person.citations)]
    facts.extend((name.full_name or "Name", name.citations) for name in person.names)
    facts.extend(
        (event.event_type.capitalize(), event.citations)
        for event in [person.birth, person.death, *person.events]
        if event
    )
    rows = {}
    for fact, citations in facts:
        for citation in citations:
            ref = citation.source_xref or ""
            source = parsed.sources.get(ref)
            title = (source.title if source else "") or (citation.raw_node.get("value") if not ref else "") or ""
            candidates = [citation.url, *(source.urls if source else [])]
            url = next((safe for value in candidates if (safe := web_citation(value))), "")
            key = (fact, ref, title, citation.page or "", url)
            if title or ref or citation.page or url:
                rows[key] = {"fact": fact, "xref": ref, "title": title, "page": citation.page or ""}
                if url:
                    rows[key]["url"] = url
    return json.dumps(list(rows.values()), ensure_ascii=False)


def _people(parsed, collection_ref, digest):
    for individual in parsed.individuals.values():
        if not isinstance(individual.xref_id, str) or not re.fullmatch(r"@[^@\s]+@", individual.xref_id):
            raise ValueError("This GEDCOM lacks an unambiguous pointer for an individual record.")
        alternate = list(dict.fromkeys(name.full_name.strip() for name in individual.names if name.full_name.strip()))
        name = individual.full_name.strip() or next(iter(alternate), "")
        if not name or not _name_key(name):
            continue
        alternate = [value for value in alternate if value != name]
        yield (
            _ref(collection_ref, digest, individual.xref_id),
            individual.xref_id,
            name,
            json.dumps(alternate, ensure_ascii=False),
            _name_key(name),
            _name_key(" ".join([name, *alternate])),
            _date(individual.birth),
            _date(individual.death),
            _relations(parsed.get_parents(individual)),
            _relations(parsed.get_spouses(individual)),
            _relations(parsed.get_children(individual)),
            _citations(parsed, individual),
        )


def import_reference(workspace, collection_ref, filename, content):
    """Read a GEDCOM once and retain only the local lookup projection and digest."""
    filename = bounded_text(Path(filename.replace("\\", "/")).name, "GEDCOM filename", maximum=200)
    if Path(filename).suffix.casefold() != ".ged":
        raise ValueError("Choose a .ged export from your genealogy application.")
    digest = hashlib.sha256(content).hexdigest()
    filename_match = lookup_source(workspace, collection_ref, digest)
    if filename_match and filename_match["research_indexed"]:
        return filename_match
    text, header_date = _header_details(content)
    with TemporaryDirectory(prefix=".genealogy-", dir=workspace) as folder:
        path = Path(folder) / "reference.ged"
        path.write_text(text, encoding="utf-8")
        try:
            parsed = parse_gedcom(str(path))
        except ImportError:
            raise ValueError("The local GEDCOM parser is unavailable in this installation.") from None
        except Exception as problem:
            if isinstance(problem, OSError):
                raise
            raise ValueError("This export could not be read. Re-export it as UTF-8 GEDCOM and try again.") from None
    records = list(_people(parsed, collection_ref, digest))
    if not records:
        raise ValueError("This GEDCOM has no named individual records to search.")
    with _db(workspace, write=True) as connection:
        inserted = connection.execute(
            "INSERT OR IGNORE INTO source (collection_ref, digest, filename, header_date, person_count, omitted_count)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (collection_ref, digest, filename, header_date, len(records), len(parsed.individuals) - len(records)),
        )
        if inserted.rowcount:
            connection.executemany(
                "INSERT INTO person (source_id, id, xref, name, alternate_names, name_key, search_key, birth, death, parents, partners, children, citations)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ((inserted.lastrowid, *row) for row in records),
            )
        else:
            # Earlier lookups did not retain citations/child links. Refresh the same scoped
            # record IDs only when the operator provides the identical source bytes again.
            connection.executemany(
                "UPDATE person SET children = ?, citations = ? WHERE id = ?",
                ((row[-2], row[-1], row[0]) for row in records),
            )
        connection.execute(
            "UPDATE source SET research_indexed = 1 WHERE collection_ref = ? AND digest = ?", (collection_ref, digest)
        )
        return dict(
            connection.execute(
                "SELECT * FROM source WHERE collection_ref = ? AND digest = ?",
                (collection_ref, digest),
            ).fetchone()
        )


def list_sources(workspace, collection_ref):
    with _db(workspace) as connection:
        if connection is None:
            return []
        return [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM source WHERE collection_ref = ? ORDER BY id DESC",
                (collection_ref,),
            )
        ]


def lookup_source(workspace, collection_ref, digest):
    with _db(workspace) as connection:
        if connection is None:
            return None
        row = connection.execute(
            "SELECT * FROM source WHERE collection_ref = ? AND digest = ?",
            (collection_ref, digest),
        ).fetchone()
        return dict(row) if row else None


def _display(row):
    return {
        **dict(row),
        **{
            field: json.loads(row[field])
            for field in ("alternate_names", "parents", "partners", "children", "citations")
        },
    }


def search(workspace, collection_ref, digest, query):
    key = _name_key(bounded_text(query, "Person name", maximum=120, required=False))
    terms = tuple(dict.fromkeys(key.split()))
    if len(key) < 2 or not terms:
        raise ValueError("Enter at least two letters of a name.")
    if len(terms) > 12:
        raise ValueError("Search for up to twelve parts of a name.")
    conditions = " AND ".join("instr(p.search_key, ?) > 0" for _ in terms)
    with _db(workspace) as connection:
        if connection is None:
            return [], False
        records = list(
            connection.execute(
                "SELECT p.*, s.filename, s.header_date, s.digest, s.research_indexed FROM person p JOIN source s ON p.source_id = s.id "
                f"WHERE s.collection_ref = ? AND s.digest = ? AND {conditions} "
                "ORDER BY (p.name_key = ?) DESC, p.name_key, p.xref LIMIT ?",
                (collection_ref, digest, *terms, key, MAX_RESULTS + 1),
            )
        )
        return [_display(row) for row in records[:MAX_RESULTS]], len(records) > MAX_RESULTS


def lookup_person(workspace, collection_ref, ref):
    if not isinstance(ref, str) or not _PERSON_REF.fullmatch(ref):
        return None
    with _db(workspace) as connection:
        if connection is None:
            return None
        row = connection.execute(
            "SELECT p.*, s.filename, s.header_date, s.digest, s.research_indexed FROM person p JOIN source s ON p.source_id = s.id "
            "WHERE s.collection_ref = ? AND p.id = ?",
            (collection_ref, ref),
        ).fetchone()
        return _display(row) if row else None


def verify_review_reference(workspace, collection_ref, ref):
    """Keep free-form vault references, validate only the desk's generated format."""
    if _PERSON_REF.fullmatch(ref) and lookup_person(workspace, collection_ref, ref) is None:
        raise ValueError(
            "That GEDCOM record is unavailable in this collection. Find it again or enter a private vault reference."
        )


def related_records(workspace, collection_ref, person):
    """Find named family links inside this exact source. Reverse stored parent/partner links for older trees."""
    groups = {
        label: {r["xref"]: r["name"] for r in person[field]}
        for label, field in (("Parents", "parents"), ("Partners", "partners"), ("Children", "children"))
    }
    with _db(workspace) as connection:
        for label, field in (("Children", "parents"), ("Partners", "partners")):
            rows = connection.execute(
                f"SELECT p.xref, p.name FROM person p JOIN json_each(p.{field}) rel "
                "WHERE p.source_id = ? AND json_extract(rel.value, '$.xref') = ?",
                (person["source_id"], person["xref"]),
            )
            groups[label].update((row["xref"], row["name"]) for row in rows)
        pointers = list({pointer for relatives in groups.values() for pointer in relatives})
        available = {
            r["xref"]
            for r in connection.execute(
                "SELECT xref FROM person WHERE source_id=? AND xref IN (SELECT value FROM json_each(?))",
                (person["source_id"], json.dumps(pointers)),
            )
        }
    return {
        label: [
            {
                "name": name,
                "xref": xref,
                "ref": _ref(collection_ref, person["digest"], xref) if xref in available else None,
            }
            for xref, name in sorted(pairs.items(), key=lambda p: p[1].casefold())
        ]
        for label, pairs in groups.items()
        if pairs
    }


def same_pointer_versions(workspace, collection_ref, person):
    with _db(workspace) as connection:
        rows = connection.execute(
            "SELECT p.id, p.name, p.xref, p.birth, s.filename, s.digest, s.header_date FROM person p "
            "JOIN source s ON s.id = p.source_id WHERE s.collection_ref = ? AND p.xref = ? AND p.id != ? "
            "ORDER BY s.id DESC",
            (collection_ref, person["xref"], person["id"]),
        )
        return [dict(row) for row in rows]
