"""Ownership checks for the signed-in account's read-only archive views."""

import json
from uuid import UUID

from app import archive_scope

_UNKNOWN_RECIPIENT = str(UUID(int=0))


def account_scope():
    scope = archive_scope.current_scope()
    return scope if scope is not None and scope.mode == "scoped" else None


def _present(value):
    return isinstance(value, str) and bool(value.strip())


def has_account(user):
    # Notification writers use the nil UUID when no recipient is known.
    uid = getattr(user, "id", None)
    return _present(uid) and uid != _UNKNOWN_RECIPIENT


def _matches_community(scope, row):
    cid = (scope.community or {}).get("id")
    return _present(cid) and row.get("community_id") == cid


def _target_id(value):
    # Inbox photo IDs include the uploaded filename stem. Preserve punctuation
    # and Unicode, but never let an ID change the path structure.
    if not _present(value) or not value.isprintable():
        return False
    return value not in {".", ".."} and "/" not in value and "\\" not in value


def _owns_identity(scope, iid, *, archive_known):
    if not _target_id(iid) or not scope.identity(iid):
        return False
    if archive_known:
        return True

    # A shared person is visible in multiple archives. Without a community or
    # photo on the row, one local face cannot establish where it belongs.
    from app import main
    from app.browse_routes import visible_face_list

    try:
        person = main.load_registry().get_identity(iid)
        entries = person.get("anchor_ids", []) + person.get("candidate_ids", [])
        if not entries or person.get("merged_into"):
            return False
        return len(visible_face_list(entries, scope)) == len(entries)
    except (KeyError, AttributeError, TypeError, ValueError, OSError, RuntimeError):
        return False


def owns_notification(scope, user, row):
    if not has_account(user) or not isinstance(row, dict) or row.get("user_id") != user.id:
        return False
    explicit = "community_id" in row
    if explicit and not _matches_community(scope, row):
        return False
    pid, iid = row.get("photo_id"), row.get("identity_id")
    if pid is not None and (not _target_id(pid) or not scope.photo(pid)):
        return False
    if iid is not None:
        return _owns_identity(scope, iid, archive_known=explicit or pid is not None)
    return pid is not None or explicit


def _contributor(user, row):
    # The annotation data and pending upload registry store the login email.
    return (
        has_account(user)
        and _present(getattr(user, "email", None))
        and "@" in user.email
        and isinstance(row, dict)
        and row.get("user_id", user.id) == user.id
    )


def _merge_fields(items):
    # History prints the original JSON. Check the field count before duplicate
    # keys can hide earlier values from the ownership checks.
    if len(items) != 2 or {key for key, _ in items} != {"source_id", "target_id"}:
        raise ValueError("Expected exactly one merge source and target")
    return dict(items)


def owns_annotation(scope, user, row):
    if not _contributor(user, row) or row.get("submitted_by") != user.email:
        return False
    explicit = "community_id" in row
    if explicit and not _matches_community(scope, row):
        return False
    kind, target = row.get("target_type"), row.get("target_id")
    if kind == "photo" and row.get("type") != "merge_suggestion":
        return _target_id(target) and scope.photo(target)
    if kind != "identity" or not _owns_identity(scope, target, archive_known=explicit):
        return False
    if row.get("type") == "merge_suggestion":
        value = row.get("value")
        if not isinstance(value, str):
            return False
        try:
            pair = json.loads(value, object_pairs_hook=_merge_fields)
        except (ValueError, RecursionError):
            return False
        return (
            isinstance(pair, dict)
            and pair["target_id"] == target
            and _owns_identity(scope, pair["source_id"], archive_known=explicit)
        )
    return True


def owns_upload(scope, user, row):
    # Staged filenames, collection names and job IDs cannot prove an archive.
    if not _contributor(user, row) or not _matches_community(scope, row):
        return False
    owners = [row[key] for key in ("uploader_email", "uploaded_by", "submitted_by") if key in row]
    return bool(owners) and all(owner == user.email for owner in owners)
