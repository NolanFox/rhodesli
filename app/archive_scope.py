"""PROPOSAL pending owner. One immutable set of ownership facts per archive request."""

from contextvars import ContextVar
from functools import cached_property
import json
import os
from pathlib import PurePosixPath
from threading import Lock


_active = ContextVar("archive_scope", default=None)
_lock = Lock()
_generation = 0


def invalidate():
    global _generation
    with _lock:
        _generation += 1


def current_scope():
    return _active.get()


def _published():
    """Only operator-enumerated keys. No wildcard or implicit public-by-filename."""
    try:
        keys = json.loads(os.getenv("RHODESLI_PUBLIC_MEDIA", "[]"))
        if isinstance(keys, list) and all(isinstance(k, str) for k in keys):
            return frozenset(keys)
    except ValueError:
        pass
    return frozenset()


PUBLIC_MEDIA = _published()


class ArchiveScope:
    def __init__(self, community, ids, failed=False):
        from app import main

        self.community = community
        self.event_setup = False
        self.generation = _generation
        self.mode = "deny" if failed else "open" if ids is None else "scoped"
        self.ids = frozenset(ids or ())
        self.aliases, self.faces, self.files, self.rows = {}, {}, {}, {}
        if self.mode != "scoped":
            return
        try:
            main._build_caches()
            rows = main._cache_registry_rows()
            if rows is None or main._photo_cache_building or main._photo_alias_build_failed:
                self.mode = "deny"
                return
            self.rows = {k: frozenset(v) for k, v in rows.items()}
            self.aliases = dict(main._photo_id_aliases)
            self.faces = dict(main._face_to_photo_cache or {})
            self.keys = frozenset(main._photo_cache)

            def link(fid, pid):
                if not fid:
                    return
                canonical = self.aliases.get(pid, pid)
                previous = self.faces.setdefault(fid, canonical)
                if self.aliases.get(previous, previous) != canonical:
                    self.faces[fid] = None

            for pid, rec in main.load_photo_registry()._photos.items():
                for fid in rec.get("face_ids", ()):
                    link(fid, pid)
            for pid, rec in main._photo_cache.items():
                filename = rec.get("filename") or rec.get("path")
                if filename:
                    self.files.setdefault(PurePosixPath(filename).name, set()).add(pid)
                for face in rec.get("faces", ()):
                    link(face.get("face_id"), pid)
        except Exception:
            self.mode = "deny"

    def photo(self, pid):
        from app import main

        if self.mode == "open":
            return True
        if self.mode == "deny" or not pid:
            return False
        key = self.aliases.get(pid, pid)
        return key in self.keys and main._cache_photo_in_scope(key, self.ids, self.rows)

    def face(self, fid):
        return self.mode == "open" or (bool(fid) and self.photo(self.faces.get(fid)))

    @cached_property
    def _identities(self):
        from app import main

        if self.mode != "scoped":
            return frozenset()
        try:
            registry = main.load_registry()
            result = set()
            for person in registry.list_identities():
                if person.get("merged_into"):
                    continue
                entries = person.get("anchor_ids", []) + person.get("candidate_ids", [])
                if any(self.face(f if isinstance(f, str) else f.get("face_id")) for f in entries):
                    result.add(person["identity_id"])
            for fid in self.faces:
                if not self.face(fid):
                    continue
                owner = main.get_identity_for_face(registry, fid)
                seen = set()
                while owner and owner.get("merged_into"):
                    target = owner["merged_into"]
                    if target in seen:
                        owner = None
                        break
                    seen.add(target)
                    owner = registry.get_identity(target)
                if owner and owner.get("identity_id"):
                    result.add(owner["identity_id"])
            return frozenset(result)
        except Exception:
            return frozenset()

    def identity_ids(self):
        return None if self.mode == "open" else set(self._identities)

    def identity(self, iid):
        from app import main

        if self.mode == "open":
            return True
        if self.mode == "deny" or not iid:
            return False
        seen = set()
        try:
            while iid and iid not in seen:
                if iid in self._identities:
                    return True
                seen.add(iid)
                iid = main.load_registry().get_identity(iid).get("merged_into")
        except Exception:
            return False
        return False

    @cached_property
    def links(self):
        from app.event_routes import _event_ownership_maps

        return _event_ownership_maps(require_count=True)

    def event(self, eid, admin=False):
        if self.mode == "open":
            return True
        if self.mode == "deny" or not eid:
            return False
        people, photos = self.links
        if people is not None and people.get(eid, set()) & self._identities:
            return True
        if photos is not None and any(self.photo(pid) for pid in photos.get(eid, ())):
            return True
        return bool(
            admin
            and self.event_setup
            and people is not None
            and photos is not None
            and not people.get(eid)
            and not photos.get(eid)
        )

    def filter_events(self, events, admin=False):
        return [e for e in events if self.event(e.get("id"), admin)]

    def media(self, key):
        from app import main

        if key not in PUBLIC_MEDIA or self.mode == "deny":
            return False
        kind, _, filename = key.partition("/")
        if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
            return False
        if self.mode == "open":
            # In local JSON mode the allowlist still does not prove registration.
            try:
                ids = set(main.load_photo_registry()._photos)
            except Exception:
                return False
            return ArchiveScope(self.community, ids).media(key)
        if kind == "crops":
            return self.face(PurePosixPath(filename).stem)
        owners = self.files.get(filename, ())
        return kind == "photos" and len(owners) == 1 and self.photo(next(iter(owners)))


def scope_for(request):
    from app.browse_routes import _resolve_community, _resolve_community_photo_scope

    if request is None:
        return current_scope() or ArchiveScope(None, None)
    cached = getattr(request.state, "archive_scope", None)
    if isinstance(cached, ArchiveScope):
        return cached
    try:
        community = _resolve_community(request)
        request.state.community = community
        # Include the membership lookup in the generation check. One retry covers
        # a cold start. Continuous churn leaves no trustworthy ownership snapshot.
        for _ in range(2):
            generation = _generation
            ids, failed = _resolve_community_photo_scope(request)
            scope = ArchiveScope(community, ids, failed)
            if generation == _generation:
                break
        else:
            scope = ArchiveScope(community, None, True)
    except Exception:
        scope = ArchiveScope(None, None, True)
    request.state.archive_scope = scope
    return scope


def community_identities(community):
    from app import main

    if not community or not community.get("id"):
        return None
    scope = current_scope()
    if scope is None or scope.community != community:
        ids = main._get_community_registry_photo_ids(community)
        scope = ArchiveScope(community, ids, ids is None)
    return scope.identity_ids()
