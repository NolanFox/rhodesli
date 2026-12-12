"""Resolve profile details from the active archive without changing the stored row."""

from core.registry import IDENTITY_METADATA_FIELDS, PROFILE_FIELDS


def origin(scope):
    if scope is None or scope.mode != "scoped" or not isinstance(scope.community, dict):
        return None
    community = scope.community
    cid, slug = community.get("id"), community.get("slug")
    if not all(isinstance(value, str) and value.strip() for value in (cid, slug)):
        return None
    return {"community_id": cid, "community_slug": slug}


def _fields(source):
    if not isinstance(source, dict):
        return {}
    fields = {}
    for key in PROFILE_FIELDS.intersection(source):
        value = source[key]
        if key in ("birth_year", "death_year"):
            if isinstance(value, str) and value.strip().isdecimal() and len(value.strip()) <= 4:
                value = int(value)
            if type(value) is int:
                fields[key] = value
        elif isinstance(value, str):
            fields[key] = value
    return fields


def for_display(identity, scope):
    """A shared face grants access to the person, never to an unmarked biography."""
    if scope.mode == "open":
        return identity.copy()
    # Discard both legacy projections, including the nested birth-year fallback.
    result = {k: v for k, v in identity.items() if k != "metadata" and k not in IDENTITY_METADATA_FIELDS}
    required = origin(scope)
    if not required:
        return result
    metadata = identity.get("metadata") or {}
    if not isinstance(metadata, dict):
        return result

    def matches(row):
        return isinstance(row, dict) and all(row.get(k) == v for k, v in required.items())

    # Legacy flat and JSON fields must carry their own complete, consistent origin.
    # A top-level value may be a projection of JSON, so never reattribute a duplicate.
    if all(row.get(k, v) == v for row in (identity, metadata) for k, v in required.items()):
        if matches(identity):
            result.update({k: v for k, v in _fields(identity).items() if k not in metadata})
        if matches(metadata):
            result.update(_fields(metadata))

    profiles = metadata.get("archive_profiles")
    if isinstance(profiles, dict):
        profile = profiles.get(required["community_id"])
        if matches(profile):
            result.update(_fields(profile.get("fields")))
    return result
