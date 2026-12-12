"""Pending proposals can never approve, rename, merge or alter an archive record."""

from app import archive_scope

ALLOWED_TYPES = {
    "photo": {"caption", "date", "location", "story", "source"},
    "identity": {"bio", "relationship", "story", "caption"},
}


def prefix():
    from app import main

    scope = archive_scope.current_scope()
    return main.community_url_prefix(scope.community["slug"]) if scope else ""


def provenance(scope=None):
    scope = scope or archive_scope.current_scope()
    if not scope or scope.mode == "open":
        return {}
    return {"community_id": scope.community["id"], "community_slug": scope.community["slug"]}


def story_target(scope, person_id):
    """A public person story needs a named, confirmed profile and an anchor in this archive."""
    from app import main
    from core.registry import IdentityState

    try:
        registry = main.load_registry()
        person = registry.get_identity(person_id)
        name = person.get("name")
        return (
            person.get("identity_id") == person_id
            and not person.get("merged_into")
            and person.get("state") == IdentityState.CONFIRMED.value
            and isinstance(name, str)
            and bool(name.strip())
            and not name.strip().startswith("Unidentified")
            and any(scope.face(fid) for fid in registry.get_anchor_face_ids(person_id))
        )
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, OSError):
        return False


def belongs(scope, row):
    if not isinstance(row, dict):
        return False
    if not scope or scope.mode == "open":
        return True
    if scope.mode != "scoped":
        return False
    for key, required in provenance(scope).items():
        if not isinstance(required, str) or not required.strip() or (key in row and row[key] != required):
            return False
    target, kind = row.get("target_id"), row.get("target_type")
    if not isinstance(target, str) or not target:
        return False
    if kind == "photo":
        return scope.photo(target)
    # An identity may span several archives. A face establishes visibility of
    # the person, never the origin of a contribution about that person.
    if kind != "identity" or "community_id" not in row or target not in scope.identity_ids():
        return False
    if row.get("type") == "story" or row.get("annotation_type") == "story":
        return story_target(scope, target)
    return True


def pending_allowed(scope, row):
    return (
        bool(row)
        and belongs(scope, row)
        and all(row.get(k) == v for k, v in provenance(scope).items())
        and row.get("annotation_type") in ALLOWED_TYPES.get(row.get("target_type"), ())
        and (row.get("annotation_type") != "story" or (
            isinstance(row.get("value"), str) and bool(row["value"].strip()) and len(row["value"]) <= 10000
        ))
        and not row.get("reason", "").strip().startswith("face_tag:")
        and scope.current()
    )


async def valid_submission(request, scope, path):
    """Disallow alternate binding sources or repeated fields before FastHTML binds them."""
    if request.query_params or request.headers.get("content-type", "").split(";")[0] not in {
        "application/x-www-form-urlencoded",
        "multipart/form-data",
    }:
        return False
    try:
        await request.body()
        form = await request.form()
        if len(form) != len(form.multi_items()) or not all(isinstance(v, str) for v in form.values()):
            return False
        if path.endswith("/login-and-submit"):
            from app.annotation_drafts import load

            saved = load(request.scope.get("session", {}))
            return set(form) == {"email", "password"} and pending_allowed(scope, saved)
        required = {"target_type", "target_id", "annotation_type", "value"}
        if not required <= set(form) <= required | {"reason", "confidence"}:
            return False
        return pending_allowed(scope, {**form, **provenance(scope)})
    except (AttributeError, TypeError, ValueError, KeyError):
        return False


def original_scope(request, pending):
    """An OAuth callback is unprefixed. Resolve the signed stash afresh at submission time."""
    from types import SimpleNamespace

    slug = pending.get("community_slug") if isinstance(pending, dict) else None
    if slug:
        request = SimpleNamespace(state=SimpleNamespace(community_slug=slug))
    scope = archive_scope.scope_for(request)
    if scope.mode == "open":
        return None if slug else scope
    return scope if pending_allowed(scope, pending) else None


def _legacy_photo_access(scope, keys):
    """Find exclusive photos and, separately, those held by just one private archive."""
    from app import supabase_data

    exclusive = keys.copy()
    private = keys.copy() if scope.community.get("privacy") == "private" else set()
    try:
        seen = set()
        for community in supabase_data.load_communities() or ():
            cid = community["id"]
            if not isinstance(cid, str) or not cid.strip() or cid in seen:
                return set(), set()
            seen.add(cid)
            if cid == scope.community["id"]:
                if community["slug"] != scope.community["slug"]:
                    return set(), set()
                if community.get("privacy") != "private":
                    private.clear()
                continue
            # Check other archives even if they are hidden from discovery.
            # A failed lookup cannot establish exclusive ownership.
            members = supabase_data.load_photos_for_community(cid)
            if not isinstance(members, list) or not all(isinstance(pid, str) and pid.strip() for pid in members):
                return set(), set()
            shared = keys.intersection(scope.aliases.get(pid, pid) for pid in members)
            exclusive.difference_update(shared)
            if community.get("privacy") != "public":
                private.difference_update(shared)
        if scope.community["id"] in seen:
            return exclusive, private
    except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError):
        pass
    return set(), set()


def filter_photo_origins(scope, rows, *, activity=False):
    """Apply the legacy photo rule only to reads, after target and account checks."""
    from app.archive_account import owns_annotation

    if not scope or scope.mode == "open":
        return rows

    def legacy(row):
        return row.get("target_type") == "photo" and "community_id" not in row

    def key(row):
        target = row["target_id"]
        return scope.aliases.get(target, target)

    keys = {key(row) for row in rows if legacy(row)}
    if not keys:
        return rows
    exclusive, private = _legacy_photo_access(scope, keys)
    viewer = getattr(scope, "viewer", None)

    def visible(row):
        if not legacy(row):
            return True
        if "community_slug" in row:
            return False
        if key(row) in exclusive:
            return True
        # Preserve only the submitting admin's own approved activity in a
        # private archive. This cannot authorize photo or public display.
        return (
            activity
            and key(row) in private
            and row.get("type") == "story"
            and approved(row)
            and getattr(viewer, "is_admin", False) is True
            and owns_annotation(scope, viewer, row)
            and row.get("user_id") == viewer.id
        )

    return [row for row in rows if visible(row)]


def visible_rows(data, *, target_type=None, target_id=None, activity=False):
    scope = archive_scope.current_scope()
    rows = [
        row
        for row in data.get("annotations", {}).values()
        if isinstance(row, dict)
        and (not activity or approved(row))
        and (target_type is None or row.get("target_type") == target_type)
        and (target_id is None or row.get("target_id") == target_id)
        and belongs(scope, row)
    ]
    return filter_photo_origins(scope, rows, activity=activity)


def approved(row):
    """Public notes have a supported type and plain text, never structured review data."""
    return (
        row.get("status") == "approved"
        and isinstance(row.get("target_type"), str)
        and isinstance(row.get("type"), str)
        and row["type"] in ALLOWED_TYPES.get(row["target_type"], ())
        and isinstance(row.get("value"), str)
        and bool(row["value"].strip())
    )


def public_activity():
    from app import main

    entries = []
    for row in visible_rows(main._load_annotations(), activity=True):
        timestamp = row.get("reviewed_at") or row.get("submitted_at")
        entries.append(
            {
                "type": "annotation_approved",
                "description": f"{row['type'].capitalize()} approved — {row.get('value', '')}",
                "timestamp": timestamp if isinstance(timestamp, str) else "",
            }
        )
    return sorted(entries, key=lambda item: item["timestamp"], reverse=True)[:50]
