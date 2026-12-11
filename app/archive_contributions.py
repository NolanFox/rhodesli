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


def belongs(scope, row):
    if not scope or scope.mode == "open":
        return True
    if scope.mode != "scoped" or not isinstance(row, dict):
        return False
    for key, required in provenance(scope).items():
        if key in row and row[key] != required:
            return False
    target, kind = row.get("target_id"), row.get("target_type")
    if not isinstance(target, str) or not target:
        return False
    if kind == "photo":
        return scope.photo(target)
    return kind == "identity" and target in scope.identity_ids()


def pending_allowed(scope, row):
    return (
        bool(row)
        and belongs(scope, row)
        and all(row.get(k) == v for k, v in provenance(scope).items())
        and row.get("annotation_type") in ALLOWED_TYPES.get(row.get("target_type"), ())
        and not row.get("reason", "").strip().startswith("face_tag:")
        and scope.generation == archive_scope._generation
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
            saved = request.scope.get("session", {}).get("pending_annotation")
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


def visible_rows(data):
    scope = archive_scope.current_scope()
    return [row for row in data.get("annotations", {}).values() if belongs(scope, row)]


def public_activity():
    from app import main

    entries = []
    for row in visible_rows(main._load_annotations()):
        if row.get("status") != "approved" or row.get("type") not in ALLOWED_TYPES.get(row.get("target_type"), ()):
            continue
        entries.append(
            {
                "type": "annotation_approved",
                "description": f"{row['type'].capitalize()} approved — {row.get('value', '')}",
                "timestamp": row.get("reviewed_at") or row.get("submitted_at") or "",
            }
        )
    return sorted(entries, key=lambda item: item["timestamp"], reverse=True)[:50]
