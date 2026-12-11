"""Public page links for one archive. Media publication is separate from page discovery."""

from itertools import islice
from urllib.parse import quote

from core.registry import IdentityRegistry, IdentityState


def _segment(value):
    # Starlette decodes the path before matching. A slash cannot be part of a page ID.
    if not isinstance(value, str) or value in {"", ".", ".."} or "/" in value or "\\" in value:
        return None
    return quote(value, safe="")


def _paths(scope):
    from app import main

    yield from ("/", "/tools/estimate", "/tools/compare", "/help")

    # Start with durable members. A display key may have registrations in both archives.
    photos = {scope.aliases.get(pid, pid) for pid in scope.ids if scope.photo(pid)}
    if not photos:
        return

    people = scope.identity_ids()
    if people:
        registry = main.load_registry()
        for iid in sorted(people):
            segment = _segment(iid)
            if not segment:
                continue
            try:
                person = registry.get_identity(iid)
            except KeyError:
                continue
            if person.get("identity_id") != iid or person.get("merged_into"):
                continue
            name = person.get("display_name") or person.get("name")
            if person.get("state") == IdentityState.CONFIRMED.value and IdentityRegistry._is_real_name(name):
                yield f"/person/{segment}"

    for pid in sorted(photos):
        segment = _segment(pid)
        if segment and scope.aliases.get(pid, pid) == pid:
            yield f"/photo/{segment}"


def archive_paths(scope, limit: int) -> list[str]:
    return list(islice(_paths(scope), limit))
