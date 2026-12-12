"""Local review proposal. One immutable set of ownership facts per archive request."""

from contextvars import ContextVar
from functools import cached_property
import json
import os
from pathlib import PurePosixPath
from threading import RLock
from contextlib import contextmanager


_active = ContextVar("archive_scope", default=None)
refreshing_owners = ContextVar("refreshing_archive_owners", default=False)
publication_lock = RLock()
_generation = 0  # sequence for all observed changes, including archive-local changes
_structure_generation = 0
_owner_epochs = {}
_visibility_epochs = {}
_last_visibility = {}  # Keep the last observation when the lookup cache is evicted.
_DATABASE_HINTS = (
    "DATABASE_URL",
    "RHODESLI_FIXTURE_DIR",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
)


def invalidate(community_id=None):
    global _generation, _structure_generation
    with publication_lock:
        _generation += 1
        if community_id is None:
            _structure_generation += 1
        else:
            _owner_epochs[community_id] = _owner_epochs.get(community_id, 0) + 1


def revision(community):
    community = community or {}
    with publication_lock:
        return (_structure_generation, _owner_epochs.get(community.get("id"), 0),
                _visibility_epochs.get(community.get("slug"), 0))


def database_required() -> bool:
    """Allow unscoped reads only for an unambiguous local JSON runtime."""
    from app import auth, main, supabase_data

    # An empty setting still indicates partial configuration. Auth also
    # retains its import-time settings after an environment change.
    if (
        main.DATA_SOURCE != "json"
        or os.environ.get("DATA_SOURCE", main.DATA_SOURCE) != "json"
        or any(key in os.environ for key in _DATABASE_HINTS)
        or any(key.startswith("RAILWAY_") for key in os.environ)
        or auth.SUPABASE_URL != ""
        or auth.SUPABASE_ANON_KEY != ""
    ):
        return True
    try:
        return supabase_data.get_supabase_client() is not None
    except Exception:
        # A failed client lookup cannot establish that the archive is local.
        return True


def current_scope():
    return _active.get()


def _visibility_key(community):
    return tuple((community or {}).get(k) for k in ("id", "slug", "privacy", "owner_id"))


_visibility = {}


def observe_visibility(slug, community):
    """Retire earlier grants even if the original visibility is restored later."""
    global _generation
    if not slug:
        return
    key = _visibility_key(community)
    with publication_lock:
        if slug in _visibility_epochs and _last_visibility.get(slug) != key:
            _generation += 1
            _visibility_epochs[slug] += 1
        elif slug not in _visibility_epochs:
            _visibility_epochs[slug] = 0
        _last_visibility[slug] = _visibility[slug] = key


def _photo_bindings(registry):
    # Immutable copy. The registry can be updated in place by a later handler.
    return {pid: (row.get("path"), tuple(sorted(row.get("face_ids") or ())))
            for pid, row in registry._photos.items()}


def _person_bindings(registry):
    def ids(items):
        return frozenset(item if isinstance(item, str) else item["face_id"] for item in items or ())

    return {p["identity_id"]: (p.get("merged_into"), ids(p.get("anchor_ids")), ids(p.get("candidate_ids")))
            for p in registry.list_identities(include_merged=True)}


def _visible_now(scope, path):
    from app import supabase_data
    from app.archive_visibility import visible

    slug = scope.community["slug"]
    community = supabase_data.get_community_by_slug(slug)
    observe_visibility(slug, community)
    return bool(community and _visibility_key(community) == scope.visibility_key
                and visible(community, getattr(scope, "viewer", None), path) and scope.current())


def still_authorized(scope, path=""):
    """Compare request facts with fresh durable owners and visibility at publication."""
    from app import main

    if scope.mode != "scoped" or not scope.current():
        return False
    token = refreshing_owners.set(True)
    try:
        if not _visible_now(scope, path):
            return False
        ids = main._get_community_registry_photo_ids(scope.community)
        if ids is None or frozenset(ids) != scope.ids:
            retire_membership(scope)
            return False
        if _photo_bindings(main.load_photo_registry()) != scope.photo_bindings:
            main._invalidate_all_caches()
            return False
        if scope.person_bindings is not None and _person_bindings(main.load_registry()) != scope.person_bindings:
            main._registry_cache_key = None
            return False
        # The archive may have closed while we waited for a fresh ownership read.
        return _visible_now(scope, path)
    except Exception:
        return False
    finally:
        refreshing_owners.reset(token)


@contextmanager
def mutation_scope(request=None, *, target_scope=None, photos=(), identities=(), event_id=None):
    """Serialize the final ownership check and synchronous publication in this process.

    Never hold this lock across an await. A fresh link map is decisive for event
    writes because another request can change those links without rebuilding
    the photo registry. Cross-process isolation still requires a store transaction.
    """
    scope = target_scope or current_scope()
    if scope is None and request is not None:
        scope = scope_for(request)
    if scope is None or scope.mode == "open":
        yield True  # Unscoped local JSON or a non-request caller.
        return
    with publication_lock:
        allowed = scope.current()
        if allowed and event_id is not None:
            scope.__dict__.pop("links", None)
            scope.__dict__.pop("other_archive_photos", None)
            from app.event_routes import get_event

            event = get_event(event_id)
            allowed = bool(
                event and event.get("id") == event_id and scope.event(event_id, admin=True, row=event)
            )
        yield (
            allowed
            and all(scope.photo(pid) for pid in photos)
            and all(scope.identity(iid) for iid in identities)
            and still_authorized(scope)
        )


def retire_membership(scope):
    """A failed durable recheck also invalidates the previously cached read."""
    from app import main

    with publication_lock:
        main._community_membership_times.pop(scope.community["id"], None)
        invalidate(scope.community["id"])


def write_access(*photo_ids):
    return mutation_scope(photos=photo_ids)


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
        self.visibility_key = _visibility_key(community)
        self.event_setup = False
        self.generation = _generation
        if community and community.get("slug") and not failed:
            observe_visibility(community["slug"], community)
        self.revision = revision(community)
        self.person_bindings = None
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

            registry = main.load_photo_registry()
            self.photo_bindings = _photo_bindings(registry)
            for pid, rec in registry._photos.items():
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

    def current(self):
        return self.revision == revision(self.community)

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
            self.person_bindings = _person_bindings(registry)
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

    def can_setup_events(self):
        """The gate may also allow a read-only preview in local JSON mode."""
        if self.mode == "open":
            return True
        if self.mode != "scoped" or not self.event_setup:
            return False
        from app import main

        return main.is_auth_enabled() or not database_required()

    def event_creator(self, email):
        """Qualify the actor in life_events.created_by (TEXT) in the draft's own insert.

        Only authenticated admins can create or reopen these drafts.
        """
        from app import main

        cid = (self.community or {}).get("id")
        if self.mode != "scoped" or not isinstance(cid, str) or not cid.strip() or ":" in cid:
            return None
        if not main.is_auth_enabled() or not isinstance(email, str) or not email.strip():
            return None
        return f"archive:v1:{cid}:{email}"

    @cached_property
    def other_archive_photos(self):
        """Include even private archives when ruling out shared legacy evidence."""
        from app import supabase_data
        from app.event_routes import _read_pages

        try:
            current = self.community["id"]
            communities = supabase_data.load_communities()
            if not communities:
                return None
            ids = {c["id"] for c in communities}
            if current not in ids or len(ids) != len(communities):
                return None
            # The convenience loader may stop at the server's page limit. Also
            # include every durable key, without filtering on public visibility.
            client = supabase_data.get_supabase_client()
            keys = _read_pages(
                lambda: client.table("communities").select("id,privacy", count="exact").order("id"), ("id",)
            )
            ids.update(row["id"] for row in keys)
            if not all(isinstance(cid, str) and cid.strip() for cid in ids):
                return None
            other = set()
            for cid in ids - {current}:
                photos = supabase_data.load_photos_for_community(cid)
                if not isinstance(photos, list) or not all(isinstance(pid, str) and pid.strip() for pid in photos):
                    return None
                other.update(self.aliases.get(pid, pid) for pid in photos)
            return frozenset(other)
        except Exception:
            return None

    def _exclusive_event_participant(self, iid, other):
        """Only existing, entirely local registry evidence can distinguish this archive."""
        from app import main

        try:
            person = main.load_registry().get_identity(iid)
            entries = person.get("anchor_ids", []) + person.get("candidate_ids", [])
            if not entries or person.get("merged_into") or person.get("identity_id") != iid:
                return False
            for entry in entries:
                fid = entry if isinstance(entry, str) else entry.get("face_id")
                pid = self.faces.get(fid)
                if not self.face(fid) or self.aliases.get(pid, pid) in other:
                    return False
            return True
        except Exception:
            return False

    def event(self, eid, admin=False, *, row=None):
        access = self.event_access(eid, admin, row=row)
        return access == "allowed"

    def event_access(self, eid, admin=False, *, row=None):
        """Return 'allowed' or None for an inaccessible event."""
        if self.mode == "open":
            return "allowed"
        if self.mode == "deny" or not isinstance(eid, str) or not eid:
            return None
        # The gate starts with an ID. Lists, detail and the final write check
        # already have the stored row. Links alone cannot establish provenance.
        if row is None:
            from app.event_routes import get_event

            row = get_event(eid)
        if not isinstance(row, dict) or row.get("id") != eid:
            return None

        # Older projections may carry explicit provenance. A contradictory or
        # malformed field cannot be repaired by a participant or photo link.
        for field, key in (("community_id", "id"), ("community_slug", "slug")):
            if field in row:
                value = row[field]
                if not isinstance(value, str) or not value.strip() or value != (self.community or {}).get(key):
                    return None

        creator = row.get("created_by")
        if creator is not None and not isinstance(creator, str):
            return None
        actor = None
        if creator and creator.lstrip().casefold().startswith("archive:"):
            parts = creator.split(":", 3)
            if len(parts) != 4 or parts[:2] != ["archive", "v1"]:
                return None
            owner, actor = parts[2:]
            if not owner.strip() or not actor.strip():
                return None
            if owner != (self.community or {}).get("id"):
                # A participant can belong to many archives. Only independent
                # evidence of a photo transfer can justify admin access here.
                from app.event_routes import _event_photos_transferred

                if "community_id" in row or "community_slug" in row:
                    return None
                if admin and self.can_setup_events() and _event_photos_transferred(self, eid, owner):
                    return "allowed"
                return None

        people, photos = self.links
        participants = people.get(eid, set()) if people is not None else set()
        linked = photos.get(eid, set()) if photos is not None else set()
        if participants or linked:
            if actor is not None or "community_id" in row:
                local = participants & self._identities or any(self.photo(pid) for pid in linked)
                return "allowed" if local else None

            # A plain creator supplies no archive. Require a consistent set of
            # links and at least one that distinguishes this archive.
            if people is None or photos is None:
                return None
            if (participants and not participants <= self._identities) or not all(self.photo(pid) for pid in linked):
                return None
            other = self.other_archive_photos
            if other is None:
                return None
            if any(self.aliases.get(pid, pid) not in other for pid in linked):
                return "allowed"
            if any(self._exclusive_event_participant(iid, other) for iid in participants):
                return "allowed"

            # A shared participant alone cannot establish archive origin.
            return None

        # Verified orphans still require authenticated setup for qualified drafts.
        if people is None or photos is None or not admin or not self.can_setup_events():
            return None
        return "allowed" if actor is None or creator == self.event_creator(actor) else None

    def filter_events(self, events, admin=False):
        return [e for e in events if self.event(e.get("id"), admin, row=e)]

    @cached_property
    def _photo_files(self):
        from app import main
        from app.archive_media import PhotoFiles

        try:
            return PhotoFiles(self.files, self.aliases, main.load_photo_registry()._photos, main._photo_cache)
        except Exception:
            return None

    def back_image(self, photo_id, filename, *, write=False) -> str | None:
        """Return an owned attachment name, independently of publication of its bytes."""
        from app.archive_media import valid_filename

        if not self.current() or not self.photo(photo_id):
            return None
        if self.mode == "open":
            return filename if valid_filename(filename) else None
        if self._photo_files is None:
            return None
        parent = self.aliases.get(photo_id, photo_id)
        if not write and not filename:
            # The durable attachment may be newer than the displayed photo.
            names = self._photo_files.back_names.get(parent, ())
            if len(names) != 1:
                return None
            filename = next(iter(names))
        if not valid_filename(filename):
            return None
        owner = self._photo_files.owner(filename, parent=parent, write=write)
        return filename if self.photo(owner) else None

    @cached_property
    def _legacy_crops(self):
        from app.archive_media import legacy_crops

        return legacy_crops(self.faces)

    def _crop_media(self, filename):
        from app.archive_media import legacy_key

        stem = PurePosixPath(filename).stem
        candidates = {stem} if stem in self.faces else set()
        key = legacy_key(filename)
        if key is not None:
            candidates.update(self._legacy_crops.get(key, ()))
        return len(candidates) == 1 and self.face(next(iter(candidates)))

    @cached_property
    def _local_media_scope(self):
        from app import main

        # Single-corpus JSON still requires registration. Build once per request.
        try:
            return ArchiveScope(self.community, set(main.load_photo_registry()._photos))
        except Exception:
            return None

    def media(self, key):
        from app.archive_media import valid_filename

        if self.mode == "deny" or not self.current() or key not in PUBLIC_MEDIA:
            return False
        kind, _, filename = key.partition("/")
        if not valid_filename(filename):
            return False
        if self.mode == "open":
            return self._local_media_scope is not None and self._local_media_scope.media(key)
        if kind == "crops":
            return self._crop_media(filename)
        return kind == "photos" and self._photo_files is not None and self.photo(self._photo_files.owner(filename))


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
            generation = revision(community)
            ids, failed = _resolve_community_photo_scope(request)
            scope = ArchiveScope(community, ids, failed)
            if generation == revision(community):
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
