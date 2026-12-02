"""Archive membership and accepted face associations for public detail routes."""

import threading
import time

from app.archive_access import community_is_public, hosted_archive
from core.registry import IdentityRegistry

_scope_lock = threading.Lock()
_cached_public_scope = None


def archive_staff(user):
    from app import main

    if main.is_auth_enabled():
        return bool(user and user.is_admin)
    return not (hosted_archive() or main.DATA_SOURCE == "postgres")


def archive_staff_session(session):
    from app import main

    user = main.get_current_user(session or {}) if main.is_auth_enabled() else None
    return archive_staff(user)


def archive_view(request, *, staff=False):
    """Return the explicit link prefix and photo allowlist for a real request."""
    from app import browse_routes, main
    from app.supabase_data import get_supabase_client, load_communities

    if request is None:
        return None, None
    if main.is_community_explicit(request):
        community = getattr(request.state, "community", None)
        prefix = f"/c/{request.state.community_slug}"
        if community and community_is_public(community):
            return prefix, browse_routes._archive_photo_ids(community)
        return prefix, set()
    if staff or not (hosted_archive() or main.DATA_SOURCE == "postgres"):
        return "", None

    # Bare legacy permalinks are shared across public archives. Reuse cached
    # community memberships and refresh the visibility classification briefly.
    global _cached_public_scope
    provider = get_supabase_client()
    if provider is None:
        return "", set()
    with _scope_lock:
        now = time.monotonic()
        generation = main._community_photo_ids_cache
        if _cached_public_scope:
            cached_provider, cached_generation, expiry, cached_ids = _cached_public_scope
            if cached_provider is provider and cached_generation is generation and now < expiry:
                return "", cached_ids
        archives = load_communities()
        if archives is None:
            return "", set()
        allowed = set()
        complete = True
        for archive in archives:
            if not community_is_public(archive):
                continue
            ids = main._get_community_photo_ids(archive)
            if ids is None:
                complete = False
            else:
                allowed.update(ids)
        if complete:
            _cached_public_scope = (provider, generation, now + 30, frozenset(allowed))
        return "", allowed


def photo_in_scope(photo_id, scope):
    from app import main

    return bool(photo_id and (scope is None or photo_id in scope or main.canonical_photo_id(photo_id) in scope))


def active_confirmed(identity):
    return bool(identity and identity.get("state") == "CONFIRMED" and not identity.get("merged_into"))


def named_confirmed(identity):
    name = (identity.get("name") or "") if identity else ""
    return active_confirmed(identity) and bool(name) and not name.startswith("Unidentified")


def public_face_owners(registry):
    from app.browse_routes import _confirmed_anchor_owners

    return {
        face_id: person
        for face_id, person in _confirmed_anchor_owners(registry).items()
        if named_confirmed(person)
    }


def person_faces(identity, scope, *, staff):
    """Return the accepted anchors, and proposals only for staff review."""
    from app import main

    entries = list(identity.get("anchor_ids", ())) if staff or active_confirmed(identity) else []
    if staff:
        entries.extend(identity.get("candidate_ids", ()))
    if scope is None:
        return entries
    return [
        entry for entry in entries
        if (face_id := IdentityRegistry._face_id_from_entry(entry))
        and photo_in_scope(main.get_photo_id_for_face(face_id), scope)
    ]
