"""Pure display predicates. The caller supplies the request's proven legacy placements."""


def origin_matches(scope, row, *, legacy=False):
    """A slug can corroborate an ID. An invalid claim can never fall back to legacy."""
    if not isinstance(row, dict):
        return False
    if scope is None or scope.mode == "open":
        return True
    if scope.mode != "scoped" or not isinstance(scope.community, dict):
        return False
    cid, slug = scope.community.get("id"), scope.community.get("slug")
    if not all(isinstance(v, str) and v.strip() for v in (cid, slug)):
        return False
    if not legacy and "community_id" not in row:
        return False

    # Embedded evidence (including individual descriptions) must agree too.
    def consistent(value):
        if isinstance(value, dict):
            if "community_id" in value or "community_slug" in value:
                if value.get("community_id") != cid or value.get("community_slug", slug) != slug:
                    return False
            return all(consistent(v) for v in value.values())
        if isinstance(value, (list, tuple)):
            return all(consistent(v) for v in value)
        return True

    try:
        return consistent(row)
    except RecursionError:
        return False


def photo_matches(scope, key, row, legacy_ids):
    """Bind both the lookup key and any supplied source/display IDs to one photo."""
    if not isinstance(row, dict) or not isinstance(key, str) or not scope.photo(key):
        return False
    pid = scope.aliases.get(key, key)
    raw = row.get("photo_id", key)
    if not isinstance(raw, str) or scope.aliases.get(raw, raw) != pid or row.get("cache_photo_id", pid) != pid:
        return False
    if any(k != pid and k not in scope.ids for k in (key, raw)):
        return False
    return origin_matches(scope, row, legacy=pid in legacy_ids)


def photo_records(scope, rows, legacy_ids):
    """Preserve the loader's keys. A stale filename alias invalidates every copy."""
    owners = {}
    rejected = set()
    for key, row in rows.items():
        token = id(row)
        pid = scope.aliases.get(key, key)
        if owners.setdefault(token, pid) != pid or not photo_matches(scope, key, row, legacy_ids):
            rejected.add(token)
    return {key: row for key, row in rows.items() if id(row) not in rejected}
