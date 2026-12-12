"""Tree and map projections for ArchiveScope. Never use the global GEDCOM lookup here."""

from collections import Counter, defaultdict
import re

from starlette.responses import JSONResponse

from app.archive_evidence import origin_matches, photo_matches
from app.archive_gate import denied
from app.browse_routes import visible_face_entries, visible_photos_for_faces
from core.ui_safety import ensure_utf8_display


def archive_people(scope, registry):
    """Use exact IDs for both traversal and URL construction. No redirects or XREFs."""
    allowed = scope.identity_ids()
    return {
        iid: row
        for row in registry.list_identities()
        if (iid := row.get("identity_id")) in allowed
        and re.fullmatch(r"[A-Za-z0-9_-]+", iid)
        and not row.get("merged_into")
    }


def _face_ids(person, scope):
    for entry in visible_face_entries(person, scope):
        yield entry if isinstance(entry, str) else entry["face_id"]


def person_photos(person, scope):
    return set(visible_photos_for_faces(_face_ids(person, scope), scope))


def mapped_photos(locations, scope):
    """Location loaders dual-key inbox records. Group a proven photo only once."""

    # The loaders may have inserted a second key for the same row by filename.
    # An unowned source row poisons every copy, even one under an allowed key.
    def owned(raw):
        return scope.photo(raw) and (raw == scope.aliases.get(raw, raw) or raw in scope.ids)

    rejected = {id(record) for raw, record in locations.items() if not owned(raw)}
    result = {}
    for raw, location in locations.items():
        if id(location) in rejected or not isinstance(location, dict):
            continue
        pid = scope.aliases.get(raw, raw)
        # Only scalar display fields can enter the JS marker object and filter options.
        if not isinstance(location.get("photo_id", raw), str):
            continue
        if any(not isinstance(location.get(k, ""), str) for k in ("region", "location_name", "location_key")):
            continue
        if any(not isinstance(location.get(k, 0), (int, float)) for k in ("lat", "lng")):
            continue
        if not isinstance(location.get("estimated_decade", 0), (int, str)):
            continue
        source = location.get("photo_id", raw)
        if not owned(source) or scope.aliases.get(source, source) != pid:
            continue
        if pid not in result or raw == pid:
            result[pid] = location
    return result


def search_people(scope, query):
    from app import main

    results = []
    for iid, row in archive_people(scope, main.load_registry()).items():
        name = ensure_utf8_display(row.get("name") or "Unknown")
        if row.get("state") == "CONFIRMED" and query.casefold() in name.casefold():
            results.append({"id": iid, "name": name, "has_photo": True})
    results.sort(key=lambda item: (item["name"].casefold(), item["id"]))
    return JSONResponse({"results": results[:20]})


def _manual_adjacency(scope, people, show_theory):
    """Global GEDCOM edges cannot prove archive provenance, even for linked IDs."""
    from app import main
    from app.page_routes import _merge_tree_relationships

    def placed(pid):
        return isinstance(pid, str) and scope.aliases.get(pid, pid) in main._legacy_evidence_ids(scope)

    def local_edge(row):
        if "photo_id" in row:
            return photo_matches(scope, row["photo_id"], row, main._legacy_evidence_ids(scope, [row]))
        if "community_id" in row or "community_slug" in row:
            return origin_matches(scope, row)

        # Without a cited photo, both endpoints of an existing manual edge
        # need local placement and one must be exclusive.
        exclusive = False
        for key in ("person_a", "person_b"):
            person = people[row[key]]
            entries = person.get("anchor_ids", []) + person.get("candidate_ids", [])
            placements = [
                placed(scope.faces.get(e if isinstance(e, str) else e.get("face_id"))) for e in entries
            ]
            if not any(placements):
                return False
            exclusive = exclusive or all(placements)
        return origin_matches(scope, row, legacy=exclusive)

    edges = (
        row
        for row in main._load_relationship_graph().get("relationships", [])
        if isinstance(row, dict)
        and row.get("source") == "manual"
        and all(isinstance(row.get(k), str) and row[k] in people for k in ("person_a", "person_b"))
        and row.get("type") in ("parent_child", "spouse")
        and local_edge(row)
    )
    ptc, ctp, pts = {}, {}, {}
    _merge_tree_relationships(edges, ptc, ctp, pts, lambda pid: pid, show_theory)
    return ptc, ctp, pts


def _selection(person, direction, depth, group, ptc, ctp, pts):
    from app import main

    if direction:
        if direction == "siblings":
            relatives = {c for p in ctp.get(person, ()) for c in ptc.get(p, ()) if c != person}
        else:
            relatives = (ctp if direction == "parents" else ptc).get(person, set())
        return relatives | {s for r in relatives for s in pts.get(r, ())} | {person}
    if len(group) > 1:
        return main.compute_subtree_for_photo(group, ptc, ctp, pts) | {person}
    included = {person}
    frontier = included
    for _ in range(depth):
        frontier = {r for p in frontier for edges in (ptc, ctp, pts) for r in edges.get(p, ())} - included
        if not frontier:
            break
        included.update(frontier)
    return included


def _evidence(people, scope, included):
    """Derive counts and published thumbnails only from the selected people's local faces."""
    from app import main

    crops = main.get_crop_files()
    photos = defaultdict(set)
    faces = defaultdict(list)
    shared = defaultdict(Counter)
    for iid in included:
        fids = list(dict.fromkeys(_face_ids(people[iid], scope)))
        for pid in visible_photos_for_faces(fids, scope):
            photos[pid].add(iid)
        for fid in fids:
            if fid.startswith("inbox_") and scope.media(f"crops/{fid}.jpg"):
                url = main.resolve_face_image_url(fid, crops)
                if url:
                    faces[iid].append({"face_id": fid, "url": url})
    for group in photos.values():
        for iid in group:
            shared[iid].update(group - {iid})
    return faces, shared


def tree_response(scope, person, show_theory, *, direction=None, depth=1, group=()):
    from app import main
    from app.page_routes import _make_tree_node

    people = archive_people(scope, main.load_registry())
    if (person and person not in people) or any(pid not in people for pid in group):
        return denied()
    if direction is not None and (not person or direction not in {"parents", "children", "siblings"}):
        return denied()
    if not people:
        return JSONResponse({"focal_person": "", "nodes": []})
    ptc, ctp, pts = _manual_adjacency(scope, people, show_theory)
    if not person:
        person = (
            group[0]
            if group
            else min(
                people,
                key=lambda pid: (
                    -sum(len(edges.get(pid, ())) for edges in (ptc, ctp, pts)),
                    people[pid].get("state") != "CONFIRMED",
                    pid,
                ),
            )
        )
    included = _selection(person, direction, depth, group, ptc, ctp, pts)
    lookup = {pid: {"name": ensure_utf8_display(people[pid].get("name") or "Unknown")} for pid in included}
    faces, shared = _evidence(people, scope, included)
    prefix = main.community_url_prefix(scope.community["slug"])
    nodes = [
        _make_tree_node(
            pid, lookup, ptc, ctp, pts, included, None, None, shared, nav_prefix=prefix, visible_faces=faces[pid]
        )
        for pid in sorted(included)
    ]
    if direction:
        return JSONResponse({"source_person": person, "direction": direction, "nodes": nodes})
    payload = {"focal_person": person, "nodes": nodes}
    if len(group) > 1:
        payload["photo_people"] = group
    return JSONResponse(payload)
