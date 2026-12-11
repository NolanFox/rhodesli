"""
Browse routes extracted from app/main.py.

All /photos, /people, /collections, /collection/* routes plus browse-exclusive helpers.
Shared helpers (caches, registries, UI components) remain in app.main.
"""

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import quote

from fasthtml.common import *

from core.registry import IdentityRegistry, IdentityState
from core.ui_safety import ensure_utf8_display
from core import storage

# Import route decorator only (bound once, never reassigned)
from app.components.nav import _archive_brand, _archive_name
from app.components.photo_analysis import _indexed_photo_date
from app.main import rt
from app.utils import make_css_id, photo_url

# All other main.py functions accessed via module reference
# so that test patches on app.main.X work correctly
import app.main as _main_mod

logger = logging.getLogger(__name__)


# =============================================================================
# HELPERS — Browse-exclusive
# =============================================================================


def visible_face_list(entries, scope):
    """Return eligible entries in the registry's order with their original provenance."""
    if scope.mode == "open":
        return entries
    return [e for e in entries if scope.face(e if isinstance(e, str) else e.get("face_id"))]


def visible_face_entries(identity, scope):
    """Restrict the evidence before choosing an avatar, sorting, counting or paging."""
    return visible_face_list(identity.get("anchor_ids", []) + identity.get("candidate_ids", []), scope)


def visible_photo_for_face(fid, scope):
    """Resolve the displayed photo against the same snapshot that authorized the face."""
    if scope.mode == "open":
        return _main_mod.get_photo_id_for_face(fid)
    pid = scope.faces.get(fid)
    return scope.aliases.get(pid, pid) if scope.photo(pid) else None


def visible_photos_for_faces(face_ids, scope):
    """Count a displayed photo once across multiple faces or durable ID spellings."""
    if scope.mode == "open":
        return _main_mod.load_photo_registry().get_photos_for_faces(face_ids)
    photos = (visible_photo_for_face(fid, scope) for fid in face_ids)
    return list(dict.fromkeys(pid for pid in photos if pid))


def _visible_search(docs, scope):
    """Search index rows can carry both a durable ID and the ID of the displayed photo."""
    if scope.mode == "open":
        return docs
    visible = []
    for doc in docs:
        pid = doc.get("photo_id")
        key = scope.aliases.get(pid, pid)
        if scope.photo(pid) and (doc.get("cache_photo_id") or key) == key:
            visible.append(doc if doc.get("cache_photo_id") else {**doc, "cache_photo_id": key})
    return visible


def _archive_facets(scope, photos, decade):
    """Tags cover the archive. Decades count visible cards after the other filters."""
    if scope.mode == "deny":
        return [], {}, {}

    docs = _visible_search(_main_mod._load_search_index(), scope)
    filtered, decades = _apply_photo_dates(photos, decade, docs)
    if scope.mode == "open":
        return filtered, decades, _main_mod._get_tag_counts()

    from collections import Counter

    tags = Counter()
    seen = set()
    for doc in docs:
        pid = scope.aliases.get(doc["photo_id"], doc["photo_id"])
        if pid in seen:
            continue
        seen.add(pid)
        tags.update(doc.get("controlled_tags") or [])
    return filtered, decades, dict(tags.most_common())


def _community_scope_failed(community, community_photo_ids) -> bool:
    """Fail-closed guard for community photo scoping (Lesson 151).

    Returns True only when a specific community is set, its photo scope could NOT
    be computed, AND Supabase is reachable — i.e. a transient error where rendering
    the unscoped corpus would leak other communities' photos. Returns False when
    community is None (root, no filter) or Supabase is absent (local dev / tests,
    where scope is legitimately None), preserving existing no-filter behavior there.
    """
    if community is None or community_photo_ids is not None:
        return False
    from app.supabase_data import get_supabase_client

    return get_supabase_client() is not None


def _apply_photo_dates(photos, decade, docs):
    """Resolve dates on already-visible results, after all non-date filters.

    Count only those results, once per photo. Literal ranges sort and group by
    the resolver's representative year. Unplaced prints remain under All.
    """
    if not photos:
        return photos, {}
    labels = _main_mod._load_date_labels()
    indexed = {doc.get("cache_photo_id", doc.get("photo_id")): doc for doc in docs}
    counts, filtered = {}, []
    for card in photos:
        pid = card["photo_id"]
        date, label = _indexed_photo_date(
            indexed.get(pid, {"photo_id": pid}), (_main_mod._photo_cache or {}).get(pid, {}), labels
        )
        card["capture_date"] = date
        card["date_confidence"] = label.get("confidence") if date.is_estimate else None
        group = date.year // 10 * 10 if date.year else None
        if group is not None:
            counts[group] = counts.get(group, 0) + 1
        if not decade or group == decade:
            filtered.append(card)
    return filtered, dict(sorted(counts.items()))


def _build_photo_cards(photos: list, masonry: bool = False, nav_prefix: str = "", is_admin: bool = False) -> list:
    """Build photo card elements for a list of photo dicts.

    Args:
        photos: List of photo dicts with photo_id, filename, face_count, etc.
        masonry: If True, render cards at natural aspect ratio for masonry layout.
        is_admin: If True, show upload provenance (uploader, import dates).
    """
    cards = []
    for photo in photos:
        provenance = _main_mod._get_upload_provenance_display(photo, is_admin=is_admin)
        badge_cls = (
            "bg-emerald-600/80"
            if photo["confirmed_count"] == photo["face_count"] and photo["face_count"] > 0
            else "bg-black/70"
        )
        date = photo.get("capture_date")
        if date is None:
            date_text, date_conf, date_tooltip = _main_mod._get_date_badge(photo["photo_id"])
        else:
            date_text = date.label if date.year is not None else None
            if date.is_estimate:
                date_text = "Estimated · " + date.label.partition(" (")[0]
            date_conf = photo.get("date_confidence")
            date_tooltip = date.label if date.is_estimate else "Archive date"
        date_badge = None
        if date_text:
            if date_conf in ("high", "medium"):
                date_cls = "bg-amber-950/95 text-amber-100"
            else:
                date_cls = "bg-slate-950/90 text-amber-100"
            date_badge = Span(
                date_text,
                cls=f"absolute bottom-2 left-2 max-w-[90%] break-words text-sm font-serif px-2 py-1 rounded backdrop-blur-sm {date_cls}",
                title=date_tooltip,
                data_testid="date-badge",
                data_confidence=date_conf,
            )
        match_label = None
        if photo.get("match_reason"):
            match_label = Div(
                Span(f"Matched: {photo['match_reason']}", cls="text-xs text-indigo-300 italic"),
                cls="px-2 pb-1",
                data_testid="match-reason",
            )

        # Flip icon badge for photos with back images
        has_back = bool(photo.get("back_image"))
        flip_badge = (
            Div(
                NotStr(
                    '<svg xmlns="http://www.w3.org/2000/svg" class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4"/></svg>'
                ),
                cls="absolute bottom-2 right-2 w-6 h-6 rounded-full bg-amber-600/80 "
                "text-white flex items-center justify-center backdrop-blur-sm",
                title="Has back image",
            )
            if has_back
            else None
        )

        # For masonry layout, use natural aspect ratio; otherwise force 4:3
        w = photo.get("width", 0)
        h = photo.get("height", 0)
        if masonry and w > 0 and h > 0:
            img_container_cls = "overflow-hidden relative"
            # Use aspect-ratio CSS for natural dimensions
            aspect_style = f"aspect-ratio: {w}/{h};"
        else:
            img_container_cls = "aspect-[4/3] overflow-hidden relative"
            aspect_style = ""

        # Masonry cards need break-inside: avoid
        card_cls = "bg-slate-800 rounded-lg border border-slate-700 overflow-hidden hover:border-slate-500 transition-colors group block"
        if masonry:
            card_cls += " mb-4"
            card_style = "break-inside: avoid;"
        else:
            card_style = ""

        cards.append(
            A(
                Div(
                    Img(
                        src=photo_url(photo["filename"]),
                        cls="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300",
                        loading="lazy",
                        alt=f"Archive photo {photo['filename']}",
                    ),
                    Div(
                        f"{photo['confirmed_count']}/{photo['face_count']}"
                        if photo["confirmed_count"] > 0
                        else f"{photo['face_count']} face{'s' if photo['face_count'] != 1 else ''}",
                        cls=f"absolute top-2 right-2 text-white text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 rounded-full backdrop-blur-sm {badge_cls}",
                    )
                    if photo["face_count"] > 0
                    else None,
                    date_badge,
                    flip_badge,
                    cls=img_container_cls,
                    style=aspect_style if aspect_style else None,
                ),
                Div(
                    P(photo["collection"] or "", cls="text-sm text-slate-300 leading-snug")
                    if photo["collection"]
                    else None,
                    P(provenance["headline"], cls="text-[11px] text-slate-400 leading-tight") if provenance else None,
                    P(provenance["subline"], cls="text-[10px] text-slate-500 leading-tight")
                    if provenance and provenance.get("subline")
                    else None,
                    cls="p-2 space-y-0.5",
                )
                if photo["collection"] or provenance
                else None,
                match_label,
                href=f"{nav_prefix}/photo/{photo['photo_id']}",
                cls=card_cls,
                style=card_style if card_style else None,
            )
        )
    return cards


def _collection_slug(name: str) -> str:
    """Convert collection name to URL slug."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _collection_from_slug(slug: str, collections: dict) -> str:
    """Find collection name from slug."""
    for name in collections:
        if _collection_slug(name) == slug:
            return name
    return ""


def _scope_is_configured() -> bool:
    """True when a real or fixture database is configured, so community scoping must work."""
    return bool(os.environ.get("SUPABASE_URL") or os.environ.get("RHODESLI_FIXTURE_DIR"))


def _resolve_community(request) -> dict | None:
    """The request's community, resolving the default archive for root and bare /api/ requests."""
    from app.supabase_data import get_community_by_slug

    community = getattr(request.state, "community", None) if request is not None else None
    slug = getattr(request.state, "community_slug", "rhodes") if request is not None else "rhodes"
    if community is None and request is not None:
        community = get_community_by_slug(slug or "rhodes")
    return community


def _resolve_community_photo_scope(request) -> tuple[set | None, bool]:
    """Community photo scope for a request: (registry photo IDs or None = unscoped, failed).

    Root pages and bare /api/ requests (which the community middleware skips) resolve the
    default community from the slug, so a lazy-load fragment can never be wider than its page.
    Scope is expressed in durable registry/photo_index IDs only; callers authorize a photo by its
    registry ID, never through a filename-hash alias. Fails closed (failed=True) whenever a
    configured database cannot produce the scope: missing community row, client init failure or
    a query failure. Local dev and tests without any database stay unscoped.
    """
    from app.supabase_data import get_supabase_client

    community = _resolve_community(request)
    database_expected = _scope_is_configured() or get_supabase_client() is not None
    if community is None:
        return None, database_expected
    ids = _main_mod._get_community_registry_photo_ids(community)
    if ids is None:
        return None, database_expected
    return set(ids), False


def _get_collections_data(scope=None):
    """Project collection labels, previews and counts from the same rows as the photo grid."""
    from app.archive_scope import scope_for

    scope = scope or scope_for(None)
    if scope.mode == "deny":
        # Offline index readers can have durable membership but no display cache.
        # In that case only the collection label on the authorized raw row is known.
        # Never expose a filename, preview, face or link derived from an ambiguous row.
        from app.supabase_data import get_supabase_client

        if (
            not scope.ids
            or _scope_is_configured()
            or get_supabase_client() is not None
            or _main_mod._photo_cache
            or _main_mod._photo_cache_building
            or _main_mod._photo_alias_build_failed
        ):
            return {}
        try:
            index = json.loads((_main_mod.data_path / "photo_index.json").read_text(encoding="utf-8"))
            photos = [
                {"collection": row.get("collection") or row.get("source", "")}
                for rid, row in index["photos"].items()
                if rid in scope.ids
            ]
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            return {}
    try:
        photo_reg = _main_mod.load_photo_registry()
        registry = _main_mod.load_registry()
    except Exception:
        logger.warning("Collection registry unavailable", exc_info=True)
        return {}

    if scope.mode == "scoped":
        # A stale local index must never replace the configured registry. Make new
        # dictionaries so rendering cannot write cache IDs back into durable records.
        rows = getattr(photo_reg, "_photos", None)
        if not isinstance(rows, dict):
            return {}
        photos, seen = [], set()
        for rid, record in rows.items():
            if rid not in scope.ids or not scope.photo(rid):
                continue
            key = scope.aliases.get(rid, rid)
            if key in seen:
                continue
            seen.add(key)
            photos.append(
                dict(
                    record,
                    registry_id=rid,
                    photo_id=key,
                    face_ids=[fid for fid in record.get("face_ids", ()) if scope.face(fid)],
                )
            )
    elif scope.mode == "open":
        photos = photo_reg.list_photos() if hasattr(photo_reg, "list_photos") else []
        if not photos:
            pi_path = _main_mod.data_path / "photo_index.json"
            if pi_path.exists():
                pi = json.loads(pi_path.read_text(encoding="utf-8"))
                for rid, record in pi.get("photos", {}).items():
                    photo = dict(record, registry_id=rid)
                    if "photo_id" not in photo and photo.get("path"):
                        photo["photo_id"] = hashlib.sha256(Path(photo["path"]).name.encode()).hexdigest()[:16]
                    photos.append(photo)

    collections = {}
    for photo in photos:
        col_name = photo.get("collection", "") or photo.get("source", "")
        if not col_name:
            continue
        if col_name not in collections:
            collections[col_name] = {
                "name": col_name,
                "slug": _collection_slug(col_name),
                "photos": [],
                "identified_count": 0,
                "unidentified_count": 0,
            }
        collections[col_name]["photos"].append(photo)

    # Count identified vs unidentified faces per collection
    for col_name, col_data in collections.items():
        identified = set()
        unidentified = 0
        for photo in col_data["photos"]:
            for fid in photo.get("face_ids", []):
                ident = _main_mod.get_identity_for_face(registry, fid)
                if ident and ident.get("state") == "CONFIRMED" and not ident.get("name", "").startswith("Unidentified"):
                    identified.add(ident.get("identity_id"))
                elif ident:
                    unidentified += 1
        col_data["identified_count"] = len(identified)
        col_data["unidentified_count"] = unidentified

    return collections


# =============================================================================
# ROUTES — Photos Browsing
# =============================================================================


@rt("/photos")
def get(
    filter_collection: str = "",
    sort_by: str = "newest",
    decade: int = None,
    search_q: str = "",
    tag: str = "",
    media_filter: str = "all",
    sess=None,
    request=None,
):
    """
    Public photos browsing page — grid of all archive photos.

    No authentication required. Each photo links to /photo/{id}.
    Supports decade filtering, keyword search, and tag filtering via query params.
    Community-aware: filters photos by community context from middleware.
    """
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None

    # Community context from middleware (PRD-035)
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    # Registry-ID membership for the resolved community (the default archive at the root), failing
    # closed on transient scope loss or a missing community row (Lesson 151, QW-1; photo-intel
    # phase-2 audit). Suppress ALL cross-community output: grid, collections, filter pills, search.
    from app.archive_scope import scope_for

    scope = scope_for(request)
    _scope_failed = scope.mode == "deny"
    nav_prefix = _main_mod.community_url_prefix(community_slug)
    archive_name = _archive_name(request, community_slug)

    _main_mod._build_caches()
    registry = _main_mod.load_registry()

    # A documented date may supersede the indexed estimate. Filter decades later.
    search_photo_ids = None
    if (search_q or tag) and not _scope_failed:
        search_results = _main_mod._search_photos(query=search_q, decade=None, tag=tag)
        search_photo_ids = {
            r.get("cache_photo_id") or scope.aliases.get(r["photo_id"], r["photo_id"]): r.get("match_reason")
            for r in _visible_search(search_results, scope)
        }

    # Gather photos with metadata
    photos = []
    collections_set = set()

    # Community membership uses registry IDs, while _photo_cache keys are filename-hash cache IDs:
    # authorize each displayed entry through ALL registry rows behind it (fails closed on an
    # ambiguous duplicate registration; photo-intel phase-2 audit P1-3).

    # Build face_id -> is_confirmed lookup ONCE to avoid N+1 get_identity_for_face calls (~2900 per page load)
    _face_id_confirmed = set()
    for identity in registry.list_identities():
        if identity.get("state") == "CONFIRMED":
            for fid_entry in identity.get("anchor_ids", []):
                fid = fid_entry if isinstance(fid_entry, str) else fid_entry.get("face_id")
                if fid:
                    _face_id_confirmed.add(fid)
            for fid_entry in identity.get("candidate_ids", []):
                fid = fid_entry if isinstance(fid_entry, str) else fid_entry.get("face_id")
                if fid:
                    _face_id_confirmed.add(fid)

    for photo_id_val, photo_data in (_main_mod._photo_cache or {}).items():
        if _scope_failed:
            break  # fail closed — render empty grid, never leak cross-community photos
        # Apply community filter (PRD-035)
        if not scope.photo(photo_id_val):
            continue
        collection = photo_data.get("collection", "")
        if collection:
            collections_set.add(collection)
        # Apply collection filter
        if filter_collection and collection != filter_collection:
            continue
        # Apply text and tag filters
        if search_photo_ids is not None and photo_id_val not in search_photo_ids:
            continue

        faces = visible_face_list(photo_data.get("faces", []), scope)
        face_count = len(faces)
        confirmed_count = sum(1 for face in faces if face.get("face_id", "") in _face_id_confirmed)

        photos.append(
            {
                "photo_id": photo_id_val,
                "filename": photo_data.get("filename", "unknown"),
                "collection": collection,
                "face_count": face_count,
                "confirmed_count": confirmed_count,
                "match_reason": search_photo_ids.get(photo_id_val) if search_photo_ids else None,
                "width": photo_data.get("width", 0),
                "height": photo_data.get("height", 0),
                "uploaded_by": photo_data.get("uploaded_by", ""),
                "upload_date": photo_data.get("upload_date", ""),
                "created_at": photo_data.get("created_at", ""),
                "updated_at": photo_data.get("updated_at", ""),
                "photo_index_order": photo_data.get("photo_index_order"),
                "back_image": photo_data.get("back_image", ""),
                "media_role": photo_data.get("media_role", "front"),
            }
        )

    collections = sorted(collections_set)

    # Apply media filter
    if media_filter == "front_only":
        photos = [p for p in photos if p["media_role"] != "back"]
    elif media_filter == "has_back":
        photos = [p for p in photos if p.get("back_image")]

    photos, decade_counts, tag_counts = _archive_facets(scope, photos, decade)
    photos = _main_mod._sort_photos(photos, sort_by)

    # Build photo cards (paginated — 24 per page for lazy loading)
    PHOTOS_PER_PAGE = 24
    _is_admin = user and user.is_admin if user else not _main_mod.is_auth_enabled()
    photo_cards = _build_photo_cards(photos[:PHOTOS_PER_PAGE], masonry=True, nav_prefix=nav_prefix, is_admin=_is_admin)

    # Lazy loading sentinel: loads next page when scrolled into view
    total_pages = (len(photos) + PHOTOS_PER_PAGE - 1) // PHOTOS_PER_PAGE
    if total_pages > 1:
        from urllib.parse import urlencode as _ue

        _lazy_params = {
            "page": 2,
            "filter_collection": filter_collection,
            "sort_by": sort_by,
            "search_q": search_q,
            "tag": tag,
            "media_filter": media_filter,
        }
        if decade:
            _lazy_params["decade"] = decade
        _lazy_params = {k: v for k, v in _lazy_params.items() if v and v != "all"}
        photo_cards.append(
            Div(
                Div(cls="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin mx-auto"),
                P("Loading more photos...", cls="text-slate-500 text-sm sm:text-xs mt-2"),
                id="photos-lazy-sentinel",
                cls="flex flex-col items-center py-8",
                style="break-inside: avoid; column-span: all; grid-column: 1/-1;",
                hx_get=f"{nav_prefix}/api/photos/more?{_ue(_lazy_params)}",
                hx_trigger="revealed",
                hx_swap="outerHTML",
            )
        )

    # Build filter URL helper
    from urllib.parse import urlencode as _url_encode

    def _filter_url(**overrides):
        """Build /photos URL preserving current filters with overrides."""
        params = {
            "filter_collection": filter_collection,
            "sort_by": sort_by,
            "search_q": search_q,
            "tag": tag,
            "media_filter": media_filter,
        }
        if decade:
            params["decade"] = str(decade)
        params.update(overrides)  # Empty overrides clear the selected decade or tag.
        # Remove empty/None params
        params = {k: v for k, v in params.items() if v}
        qs = _url_encode(params)
        photos_path = f"{nav_prefix}/photos" if nav_prefix else "/photos"
        return f"{photos_path}?{qs}" if qs else photos_path

    # Collection + sort dropdowns
    collection_options = [Option("All Collections", value="")]
    for c in collections:
        collection_options.append(Option(c, value=c, selected=(filter_collection == c)))

    sort_options = [
        Option("Upload Date (Newest)", value="upload_newest", selected=(sort_by == "upload_newest")),
        Option("Upload Date (Oldest)", value="upload_oldest", selected=(sort_by == "upload_oldest")),
        Option("Photo Date (Newest)", value="newest", selected=(sort_by == "newest")),
        Option("Photo Date (Oldest)", value="oldest", selected=(sort_by == "oldest")),
        Option("Filename (A-Z)", value="filename_az", selected=(sort_by == "filename_az")),
        Option("Most Faces", value="most_faces", selected=(sort_by == "most_faces")),
        Option("By Source", value="by_source", selected=(sort_by == "by_source")),
    ]

    media_options = [
        Option("All Photos", value="all", selected=(media_filter == "all")),
        Option("Front Only", value="front_only", selected=(media_filter == "front_only")),
        Option("Has Back Image", value="has_back", selected=(media_filter == "has_back")),
    ]

    # Decade pills
    decade_pills = [
        A(
            "All",
            href=_filter_url(decade=""),
            cls="inline-flex items-center min-h-11 sm:min-h-8 px-3 py-1 text-sm sm:text-xs rounded-full transition-colors font-serif "
            + (
                "bg-amber-700 text-white"
                if not decade
                else "bg-slate-800 text-slate-400 hover:text-white border border-slate-700"
            ),
        )
    ]
    for dec, count in decade_counts.items():
        is_active = decade == dec
        decade_pills.append(
            A(
                f"{dec}s ({count})",
                href=_filter_url(decade=str(dec)),
                cls="inline-flex items-center min-h-11 sm:min-h-8 px-3 py-1 text-sm sm:text-xs rounded-full transition-colors font-serif "
                + (
                    "bg-amber-700 text-white"
                    if is_active
                    else "bg-slate-800 text-slate-400 hover:text-white border border-slate-700"
                ),
                data_testid="decade-pill",
            )
        )

    # Tag pills (top 8)
    top_tags = list(tag_counts.items())[:8]
    tag_pills = []
    for tag_name, tag_count in top_tags:
        display_name = tag_name.replace("_", " ")
        is_active = tag == tag_name
        tag_pills.append(
            A(
                f"{display_name} ({tag_count})",
                href=_filter_url(tag=tag_name if not is_active else ""),
                cls="px-4 py-3 sm:px-2.5 sm:py-1 text-[11px] rounded-full transition-colors "
                + (
                    "bg-indigo-600 text-white"
                    if is_active
                    else "bg-slate-800/60 text-slate-400 hover:text-white border border-slate-700/50"
                ),
                data_testid="tag-pill",
            )
        )

    nav_links = _main_mod._public_nav_links(active="photos", user=user, community_slug=community_slug)

    # Active filter summary
    active_filters = []
    if decade:
        active_filters.append(f"{decade}s")
    if tag:
        active_filters.append(tag.replace("_", " "))
    if search_q:
        active_filters.append(f'"{search_q}"')
    subtitle = f"Showing {len(photos)} photo{'s' if len(photos) != 1 else ''}"
    if active_filters:
        subtitle += f" matching {' + '.join(active_filters)}"

    page_style = Style("""
        html, body { margin: 0; } body { background-color: #0f172a; }
        .masonry-grid { column-count: 1; column-gap: 1rem; }
        .chronological-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr)); column-gap: 1rem; }
        .chronological-grid > a { max-width: 25rem; }
        @media (min-width: 640px) { .masonry-grid { column-count: 2; } }
        @media (min-width: 1024px) { .masonry-grid { column-count: 3; } }
        @media (min-width: 1280px) { .masonry-grid { column-count: 4; } }
    """)

    return (
        Title(f"Photos — {archive_name or 'Rhodesli Heritage Archive'}"),
        *_main_mod.og_tags(
            f"Photos — {archive_name or 'Rhodesli Heritage Archive'}",
            f"{len(photos)} historical photographs from {archive_name or 'the Jewish community of Rhodes'}.",
            canonical_url=f"{nav_prefix}/photos" if nav_prefix else "/photos",
        ),
        page_style,
        Main(
            Nav(
                Div(
                    A(
                        _archive_brand(archive_name),
                        href=f"{nav_prefix}/" if nav_prefix else "/",
                        cls="hover:opacity-90",
                    ),
                    Div(*nav_links, cls="hidden sm:flex items-center gap-6"),
                    cls="max-w-6xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800 sticky top-0 z-50",
            ),
            Section(
                Div(
                    Div(
                        H1("Photos", cls="text-3xl font-serif font-bold text-white mb-2"),
                        _main_mod.share_button(
                            url=f"{nav_prefix}/photos" if nav_prefix else "/photos",
                            style="link",
                            label="Share",
                            title="Photos — Rhodesli",
                            text=f"Browse historical photos from {archive_name or 'the Jewish community of Rhodes'}",
                        ),
                        cls="flex items-center justify-between",
                    ),
                    P(subtitle, cls="text-slate-400 text-sm"),
                    cls="max-w-6xl mx-auto px-6 pt-10 pb-4",
                ),
            ),
            Section(
                Div(
                    # Decade timeline pills
                    Div(*decade_pills, cls="flex flex-wrap gap-2 mb-3") if decade_pills else None,
                    # One GET form for typing, touch, and linked selectors. Browser encoding keeps
                    # filter values out of JavaScript, including apostrophes in collection names.
                    Div(
                        Form(
                            Input(type="hidden", name="decade", value=decade) if decade else None,
                            Input(type="hidden", name="tag", value=tag) if tag else None,
                            Input(
                                type="search",
                                aria_label="Search photos",
                                name="search_q",
                                value=search_q,
                                placeholder="Search scenes, text, people...",
                                cls="min-w-0 flex-1 sm:w-64 sm:flex-none bg-slate-800 border border-slate-600 text-slate-200 rounded-lg px-3 min-h-11 sm:text-sm placeholder-slate-400",
                                data_testid="photo-search",
                            ),
                            Button(
                                "Search",
                                type="submit",
                                cls="px-4 min-h-11 text-sm font-medium bg-indigo-600 text-white hover:bg-indigo-500 rounded-lg",
                            ),
                            id="photo-filters",
                            method="get",
                            action=f"{nav_prefix}/photos",
                            role="search",
                            cls="flex w-full sm:w-auto gap-2",
                        ),
                        # Tag pills
                        Div(
                            *tag_pills,
                            cls="flex flex-col sm:flex-row flex-wrap gap-3 sm:gap-1.5 w-full sm:w-auto text-center",
                        )
                        if tag_pills
                        else None,
                        cls="flex flex-wrap items-center gap-3 mb-3",
                    ),
                    # Collection/sort/media dropdowns
                    Div(
                        Select(
                            *collection_options,
                            cls="max-w-full min-h-11 bg-slate-700 border border-slate-600 text-slate-200 text-sm rounded-lg px-3 py-2",
                            name="filter_collection",
                            aria_label="Collection",
                            form="photo-filters",
                            onchange="this.form.requestSubmit()",
                        ),
                        Select(
                            *sort_options,
                            cls="max-w-full min-h-11 bg-slate-700 border border-slate-600 text-slate-200 text-sm rounded-lg px-3 py-2",
                            name="sort_by",
                            aria_label="Sort photos",
                            form="photo-filters",
                            onchange="this.form.requestSubmit()",
                        ),
                        Div(
                            Span("Media:", cls="text-sm text-slate-400 mr-1"),
                            Select(
                                *media_options,
                                cls="max-w-full min-h-11 bg-slate-700 border border-slate-600 text-slate-200 text-sm rounded-lg px-3 py-2",
                                name="media_filter",
                                aria_label="Media",
                                form="photo-filters",
                                onchange="this.form.requestSubmit()",
                            ),
                            cls="flex items-center",
                        ),
                        Span(
                            f"{len(photos)} result{'s' if len(photos) != 1 else ''}",
                            cls="text-sm sm:text-xs text-slate-500 ml-auto",
                        ),
                        cls="flex flex-wrap items-center gap-3 mb-6",
                    ),
                    # Date order should read across rows, including after an append.
                    Div(
                        *photo_cards,
                        id="photo-grid",
                        cls="chronological-grid" if sort_by in {"newest", "oldest", "upload_newest", "upload_oldest"} else "masonry-grid",
                    )
                    if photo_cards
                    # Empty state for non-Rhodes community
                    else (
                        Div(
                            Div(
                                H3("No photos yet", cls="text-xl font-serif text-amber-200 mb-2"),
                                P(
                                    "Upload your first photos to start building this archive.",
                                    cls="text-slate-400 mb-4",
                                ),
                                A(
                                    "Upload Photos",
                                    href=f"{_main_mod.community_url_prefix(community_slug)}/upload",
                                    cls="inline-block px-6 py-3 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg font-medium transition-colors",
                                ),
                                cls="text-center py-16",
                            ),
                            cls="bg-slate-800/50 rounded-xl border border-slate-700/50 p-8 mt-8",
                        )
                        if community_slug != "rhodes"
                        and not (active_filters or filter_collection or media_filter != "all")
                        else Div(
                            P("No photos match your filters.", cls="text-slate-300 text-center pt-8 pb-2"),
                            A(
                                "Clear filters",
                                href=f"{_main_mod.community_url_prefix(community_slug)}/photos",
                                cls="text-indigo-300 hover:text-white text-sm block text-center mx-auto w-fit px-4 py-3 min-h-11 underline underline-offset-4",
                            ),
                        )
                    ),
                    cls="max-w-6xl mx-auto px-6 pb-10",
                ),
            ),
            # Footer
            Div(
                Div(
                    P(archive_name or "Rhodesli Heritage Archive", cls="text-sm text-slate-300 mb-1 font-serif"),
                    P(
                        "A photo archive on Rhodesli" if archive_name else "Preserving the memory of the Jewish community of Rhodes",
                        cls="text-xs text-slate-400 italic",
                    ),
                    cls="max-w-6xl mx-auto px-6 flex flex-col items-center",
                ),
                cls="py-8 border-t border-slate-800",
            ),
            cls="min-h-screen bg-slate-900",
        ),
    )


@rt("/api/photos/more")
def photos_more(
    page: int = 2,
    filter_collection: str = "",
    sort_by: str = "upload_newest",
    decade: int = None,
    search_q: str = "",
    tag: str = "",
    media_filter: str = "all",
    sess=None,
    request=None,
):
    """HTMX endpoint for infinite scroll — returns next batch of photo cards."""
    from urllib.parse import urlencode as _ue

    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    _is_admin = user and user.is_admin if user else not _main_mod.is_auth_enabled()

    PHOTOS_PER_PAGE = 24

    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    # Bare /api/ requests skip the community middleware: resolve the default archive, never unscoped.
    from app.archive_scope import scope_for

    scope = scope_for(request)
    _scope_failed_api = scope.mode == "deny"
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    _main_mod._build_caches()
    registry = _main_mod.load_registry()

    # Replicate same filtering/sorting as /photos
    search_photo_ids = None
    if (search_q or tag) and not _scope_failed_api:
        search_results = _main_mod._search_photos(query=search_q, decade=None, tag=tag)
        search_photo_ids = {
            r.get("cache_photo_id") or scope.aliases.get(r["photo_id"], r["photo_id"]): r.get("match_reason")
            for r in _visible_search(search_results, scope)
        }

    photos = []
    # Build face_id -> is_confirmed lookup ONCE (same pattern as /photos route)
    _face_id_confirmed = set()
    for identity in registry.list_identities():
        if identity.get("state") == "CONFIRMED":
            for fid_entry in identity.get("anchor_ids", []):
                fid = fid_entry if isinstance(fid_entry, str) else fid_entry.get("face_id")
                if fid:
                    _face_id_confirmed.add(fid)
            for fid_entry in identity.get("candidate_ids", []):
                fid = fid_entry if isinstance(fid_entry, str) else fid_entry.get("face_id")
                if fid:
                    _face_id_confirmed.add(fid)

    _scope_failed = _scope_failed_api
    for photo_id_val, photo_data in (_main_mod._photo_cache or {}).items():
        if _scope_failed:
            break  # fail closed — render empty grid, never leak cross-community photos
        if not scope.photo(photo_id_val):
            continue
        collection = photo_data.get("collection", "")
        if filter_collection and collection != filter_collection:
            continue
        if search_photo_ids is not None and photo_id_val not in search_photo_ids:
            continue
        filename = photo_data.get("filename", "unknown")
        faces = visible_face_list(photo_data.get("faces", []), scope)
        face_count = len(faces)
        confirmed_count = sum(1 for face in faces if face.get("face_id", "") in _face_id_confirmed)
        photos.append(
            {
                "photo_id": photo_id_val,
                "filename": filename,
                "collection": collection,
                "face_count": face_count,
                "confirmed_count": confirmed_count,
                "match_reason": search_photo_ids.get(photo_id_val) if search_photo_ids else None,
                "width": photo_data.get("width", 0),
                "height": photo_data.get("height", 0),
                "uploaded_by": photo_data.get("uploaded_by", ""),
                "upload_date": photo_data.get("upload_date", ""),
                "created_at": photo_data.get("created_at", ""),
                "updated_at": photo_data.get("updated_at", ""),
                "photo_index_order": photo_data.get("photo_index_order"),
                "back_image": photo_data.get("back_image", ""),
                "media_role": photo_data.get("media_role", "front"),
            }
        )

    # Apply media filter
    if media_filter == "front_only":
        photos = [p for p in photos if p["media_role"] != "back"]
    elif media_filter == "has_back":
        photos = [p for p in photos if p.get("back_image")]

    docs = [] if _scope_failed_api else _visible_search(_main_mod._load_search_index(), scope)
    photos, _ = _apply_photo_dates(photos, decade, docs)
    photos = _main_mod._sort_photos(photos, sort_by)

    # Paginate
    start = (page - 1) * PHOTOS_PER_PAGE
    end = start + PHOTOS_PER_PAGE
    page_photos = photos[start:end]

    if not page_photos:
        return ""  # No more photos

    cards = _build_photo_cards(page_photos, masonry=True, nav_prefix=nav_prefix, is_admin=_is_admin)

    # Add sentinel for next page if there are more
    total_pages = (len(photos) + PHOTOS_PER_PAGE - 1) // PHOTOS_PER_PAGE
    if page < total_pages:
        _lazy_params = {
            "page": page + 1,
            "filter_collection": filter_collection,
            "sort_by": sort_by,
            "search_q": search_q,
            "tag": tag,
            "media_filter": media_filter,
        }
        if decade:
            _lazy_params["decade"] = decade
        _lazy_params = {k: v for k, v in _lazy_params.items() if v and v != "all"}
        cards.append(
            Div(
                Div(cls="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin mx-auto"),
                P("Loading more photos...", cls="text-slate-500 text-sm sm:text-xs mt-2"),
                id="photos-lazy-sentinel",
                cls="flex flex-col items-center py-8",
                style="break-inside: avoid; column-span: all; grid-column: 1/-1;",
                hx_get=f"{nav_prefix}/api/photos/more?{_ue(_lazy_params)}",
                hx_trigger="revealed",
                hx_swap="outerHTML",
            )
        )

    return tuple(cards)


# =============================================================================
# ROUTES — People Browsing
# =============================================================================


@rt("/people")
def get(sort_by: str = "name", name_filter: str = "all", q: str = "", sess=None, request=None):
    """
    Public people browsing page — grid of identified people.

    No authentication required. Each person links to /person/{id}.
    No admin actions visible.

    Supports name_filter parameter:
    - "all" (default): all CONFIRMED identities
    - "named": only CONFIRMED with real names
    - "needs_name": only CONFIRMED with placeholder names
    """
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    # Validate name_filter
    if name_filter not in ("all", "named", "needs_name"):
        name_filter = "all"
    q = (q or "").strip()

    registry = _main_mod.load_registry()
    crop_files = _main_mod.get_crop_files()

    # Get ALL confirmed identities (not merged)
    all_confirmed = [i for i in registry.list_identities(state=IdentityState.CONFIRMED) if not i.get("merged_into")]

    # Count awaiting identification (non-confirmed, non-merged)
    all_identities = registry.list_identities()
    awaiting_count = len([i for i in all_identities if i.get("state") != "CONFIRMED" and not i.get("merged_into")])

    from app.archive_scope import scope_for

    scope = scope_for(request)
    community_ids = scope.identity_ids()
    if community_ids is not None:
        all_confirmed = [i for i in all_confirmed if i["identity_id"] in community_ids]
        awaiting_count = sum(
            i.get("state") != "CONFIRMED" and not i.get("merged_into") and i["identity_id"] in community_ids
            for i in all_identities
        )

    # Apply case-insensitive display-name search before tab filtering/sorting. Surname
    # spelling variants count (Capelluto finds Capeluto/Capelouto), every word must match.
    if q:
        from core.registry import name_matches_term_sets, query_term_sets

        term_sets = query_term_sets(q)
        all_confirmed = [
            i
            for i in all_confirmed
            if name_matches_term_sets(ensure_utf8_display(i.get("display_name") or i.get("name") or ""), term_sets)
        ]

    # Compute named/unidentified counts (before name_filter, for tab badges)
    named_count = len([i for i in all_confirmed if IdentityRegistry._is_real_name(i.get("name"))])
    unidentified_count = len(all_confirmed) - named_count

    # Apply name_filter
    if name_filter == "named":
        confirmed = [i for i in all_confirmed if IdentityRegistry._is_real_name(i.get("name"))]
    elif name_filter == "needs_name":
        confirmed = [i for i in all_confirmed if not IdentityRegistry._is_real_name(i.get("name"))]
    else:
        confirmed = all_confirmed

    # Sort
    if sort_by == "photos":
        photo_reg = _main_mod.load_photo_registry()

        def photo_count(identity):
            face_ids = [
                f if isinstance(f, str) else f.get("face_id", "")
                for f in visible_face_entries(identity, scope)
            ]
            if scope.mode == "open":
                return len(photo_reg.get_photos_for_faces(face_ids))
            return len(visible_photos_for_faces(face_ids, scope))

        confirmed.sort(key=photo_count, reverse=True)
    elif sort_by == "newest":
        confirmed.sort(key=lambda x: x.get("updated_at", x.get("created_at", "")), reverse=True)
    else:  # name
        confirmed.sort(key=lambda x: (x.get("name") or "").lower())

    # Build person cards
    person_cards = []
    for identity in confirmed:
        identity_id = identity["identity_id"]
        name = ensure_utf8_display(identity.get("name", ""))
        all_faces = visible_face_entries(identity, scope)
        best_face = _main_mod.get_best_face_id(all_faces)
        crop_url = _main_mod.resolve_face_image_url(best_face, crop_files) if best_face and crop_files else None
        photo_count_label = len(all_faces)
        if scope.mode != "open":
            face_ids = [f if isinstance(f, str) else f.get("face_id") for f in all_faces]
            photo_count_label = len(visible_photos_for_faces(face_ids, scope))

        avatar = (
            Img(
                src=crop_url,
                alt=name,
                cls="w-24 h-24 aspect-square rounded-lg object-cover border-3 border-emerald-500/30",
                onerror="this.style.display='none'",
            )
            if crop_url
            else Div(
                Span(name[0].upper() if name else "?", cls="text-2xl font-serif text-slate-400"),
                cls="w-24 h-24 aspect-square rounded-lg bg-slate-800 border-3 border-slate-700 flex items-center justify-center",
            )
        )

        person_cards.append(
            A(
                avatar,
                P(name, cls="text-sm font-medium text-white mt-3 text-center"),
                P(
                    f"{photo_count_label} {'photo' if photo_count_label == 1 else 'photos'}",
                    cls="text-[10px] text-slate-500 mt-1",
                ),
                href=f"{nav_prefix}/person/{identity_id}",
                cls="block flex flex-col items-center p-4 bg-slate-800/50 rounded-xl border border-slate-700 hover:border-emerald-500/30 transition-colors group",
            )
        )

    sort_options = [
        Option("A-Z", value="name", selected=(sort_by == "name")),
        Option("Most Photos", value="photos", selected=(sort_by == "photos")),
        Option("Newest", value="newest", selected=(sort_by == "newest")),
    ]

    from urllib.parse import urlencode as _url_encode

    def _people_url(**overrides):
        params = {"name_filter": name_filter, "sort_by": sort_by, "q": q}
        params.update({k: v for k, v in overrides.items() if v is not None})
        params = {k: v for k, v in params.items() if v}
        qs = _url_encode(params)
        return f"{nav_prefix}/people?{qs}" if qs else f"{nav_prefix}/people"

    # Build filter tabs
    def _filter_tab(label, value, count, active):
        base_cls = "px-4 py-2 text-sm font-medium rounded-lg transition-colors"
        if active:
            cls = f"{base_cls} bg-indigo-600 text-white"
        else:
            cls = f"{base_cls} bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-slate-200"
        return A(
            label,
            Span(f" ({count})", cls="text-xs opacity-70") if count is not None else "",
            href=_people_url(name_filter=value),
            cls=cls,
        )

    search_form = Form(
        Input(type="hidden", name="name_filter", value=name_filter),
        Input(type="hidden", name="sort_by", value=sort_by),
        Input(
            type="search",
            name="q",
            value=q,
            placeholder="Search people by name",
            cls="w-full bg-slate-800 border border-slate-700 text-slate-100 text-sm rounded-lg px-4 py-3 focus:ring-1 focus:ring-indigo-500/60 focus:border-indigo-500/60 placeholder-slate-500",
            data_testid="people-search",
        ),
        Button(
            "Search",
            type="submit",
            cls="px-4 py-3 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium rounded-lg transition-colors",
        ),
        action=f"{nav_prefix}/people",
        method="get",
        cls="flex flex-col sm:flex-row gap-3 mb-4",
    )

    filter_tabs = Div(
        _filter_tab("All", "all", len(all_confirmed), name_filter == "all"),
        _filter_tab("Named", "named", named_count, name_filter == "named"),
        _filter_tab("Needs Name", "needs_name", unidentified_count, name_filter == "needs_name"),
        cls="flex items-center gap-2 mb-4",
    )

    # Subtitle with named/unidentified breakdown
    subtitle_parts = [f"{len(all_confirmed)} {'person' if len(all_confirmed) == 1 else 'people'} in the archive"]
    if named_count > 0 and unidentified_count > 0:
        subtitle_parts.append(f"{named_count} named, {unidentified_count} unidentified")

    nav_links = _main_mod._public_nav_links(active="people", user=user, community_slug=community_slug)

    page_style = Style("html, body { margin: 0; } body { background-color: #0f172a; }")

    return (
        Title("People — Rhodesli Heritage Archive"),
        *_main_mod.og_tags(
            "People — Rhodesli Heritage Archive",
            f"{len(confirmed)} identified people in the Rhodes heritage archive.",
            canonical_url=f"{nav_prefix}/people",
        ),
        page_style,
        Main(
            Nav(
                Div(
                    A(
                        Span("Rhodesli", cls="text-xl font-bold text-white"),
                        href=f"{nav_prefix}/",
                        cls="hover:opacity-90",
                    ),
                    Div(*nav_links, cls="hidden sm:flex items-center gap-6"),
                    cls="max-w-6xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800 sticky top-0 z-50",
            ),
            Section(
                Div(
                    Div(
                        H1("People", cls="text-3xl font-serif font-bold text-white mb-2"),
                        _main_mod.share_button(
                            url=f"{nav_prefix}/people",
                            style="button",
                            label="Share",
                            title="People — Rhodesli",
                            text="Browse identified people in the Rhodes heritage archive",
                        ),
                        cls="flex items-center justify-between",
                    ),
                    P(
                        " · ".join(subtitle_parts),
                        Span(
                            f" · {awaiting_count} awaiting identification",
                            cls="text-slate-500",
                        )
                        if awaiting_count > 0
                        else "",
                        cls="text-slate-400 text-sm",
                    ),
                    cls="max-w-6xl mx-auto px-6 pt-10 pb-6",
                ),
            ),
            Section(
                Div(
                    search_form,
                    # Filter tabs
                    filter_tabs,
                    Div(
                        Span("Sort:", cls="text-sm text-slate-400 mr-2"),
                        Select(
                            *sort_options,
                            cls="bg-slate-700 border border-slate-600 text-slate-200 text-sm rounded-lg px-3 py-2.5",
                            onchange=f"window.location.href='{nav_prefix}/people?name_filter={name_filter}&q={quote(q)}&sort_by=' + this.value",
                        ),
                        cls="flex items-center gap-2 mb-6",
                    ),
                    Div(
                        *person_cards,
                        cls="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-4",
                    )
                    if person_cards
                    else Div(
                        P(
                            "No identified people yet. Help us identify faces in the archive!",
                            cls="text-slate-500 text-center py-12",
                        ),
                    ),
                    cls="max-w-6xl mx-auto px-6 pb-10",
                ),
            ),
            # CTA
            Section(
                Div(
                    H3("Can you help identify someone?", cls="text-xl sm:text-lg font-serif text-white mb-2"),
                    P("Browse the photos and let us know if you recognize anyone.", cls="text-slate-400 text-sm mb-4"),
                    A(
                        "Browse Photos",
                        href=f"{nav_prefix}/photos",
                        cls="inline-block px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium rounded-lg transition-colors",
                    ),
                    cls="text-center",
                ),
                cls="py-12 border-t border-slate-800",
            ),
            # Footer
            Div(
                Div(
                    P("Rhodesli Heritage Archive", cls="text-sm sm:text-xs text-slate-500 mb-1 font-serif"),
                    P(
                        "Preserving the memory of the Jewish community of Rhodes",
                        cls="text-[10px] text-slate-600 italic",
                    ),
                    cls="max-w-6xl mx-auto px-6 flex flex-col items-center",
                ),
                cls="py-8 border-t border-slate-800",
            ),
            cls="min-h-screen bg-slate-900",
        ),
    )


@rt("/people/{identity_id}/similar")
def get(identity_id: str, sess=None, request=None):
    """Find Similar — full-page hero + grid layout (AD-186)."""
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    is_admin = user and user.is_admin if user else not _main_mod.is_auth_enabled()
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    current_community = getattr(request.state, "community", None) if request else None
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    registry = _main_mod.load_registry()
    try:
        identity = registry.get_identity(identity_id)
    except KeyError:
        return Response("Identity not found", status_code=404)

    name = ensure_utf8_display(identity.get("name", ""))
    state = identity.get("state", "INBOX")
    all_face_ids = identity.get("anchor_ids", []) + identity.get("candidate_ids", [])
    total_faces = len(all_face_ids)
    target_proposals = _main_mod._get_proposal_targets_for_identity(identity_id) if is_admin else []

    # Get best face for hero
    crop_files = _main_mod.get_crop_files()
    best_face = _main_mod.get_best_face_id(all_face_ids) if all_face_ids else (all_face_ids[0] if all_face_ids else "")
    face_id = best_face if isinstance(best_face, str) else best_face.get("face_id", "") if best_face else ""
    hero_url = _main_mod.resolve_face_image_url(face_id, crop_files) if face_id else ""

    # Find similar faces
    face_data = _main_mod.get_face_data()
    photo_registry = _main_mod.load_photo_registry()
    neighbors = []
    try:
        from core.neighbors import find_nearest_neighbors

        neighbors = find_nearest_neighbors(identity_id, registry, photo_registry, face_data, limit=20)
    except Exception as e:
        logging.warning(f"Find similar failed: {e}")

    # Enhance with crop URLs and state
    for n in neighbors:
        nid = n["identity_id"]
        try:
            n_ident = registry.get_identity(nid)
            n_faces = n_ident.get("anchor_ids", []) + n_ident.get("candidate_ids", [])
            n_best = _main_mod.get_best_face_id(n_faces) if n_faces else (n_faces[0] if n_faces else "")
            n_fid = n_best if isinstance(n_best, str) else n_best.get("face_id", "") if n_best else ""
            n["crop_url"] = _main_mod.resolve_face_image_url(n_fid, crop_files)
            n["name"] = ensure_utf8_display(n_ident.get("name", ""))
            n["state"] = n_ident.get("state", "INBOX")
            n["face_count"] = len(n_faces)
        except KeyError:
            n["crop_url"] = ""
            n["name"] = "Unknown"
            n["state"] = "INBOX"
            n["face_count"] = 0

    # FB-159/160: Re-sort to boost CONFIRMED identities above unnamed fragments
    # Sort key: CONFIRMED first (0), then by distance. Preserves distance order within tiers.
    _state_boost = {"CONFIRMED": 0, "PROPOSED": 1, "INBOX": 1, "SKIPPED": 2, "REJECTED": 2}
    neighbors.sort(key=lambda n: (_state_boost.get(n.get("state", "INBOX"), 1), n.get("distance", 99)))

    # Confidence tier for distance — color-coded labels
    from core.confidence import confidence_tier_from_distance

    mergeable_count = sum(1 for n in neighbors if n.get("can_merge"))
    blocked_count = sum(1 for n in neighbors if not n.get("can_merge"))
    dismissed_count = sum(1 for n in neighbors if n.get("state") in {"SKIPPED", "REJECTED", "CONTESTED"})

    # Build result grid cards
    result_cards = []
    for n in neighbors:
        if not n.get("crop_url"):
            continue
        nid = n["identity_id"]
        tier_label, tier_cls = confidence_tier_from_distance(n.get("distance", 99))
        neighbor_section = _main_mod._section_for_state(n.get("state", "INBOX"))
        state_label = {
            "CONFIRMED": "Identified",
            "SKIPPED": "Dismissed",
            "REJECTED": "Rejected",
            "CONTESTED": "Contested",
            "PROPOSED": "Proposed",
        }.get(n.get("state"), "In Queue")
        state_cls = {
            "CONFIRMED": "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30",
            "SKIPPED": "bg-amber-500/10 text-amber-300 border border-amber-500/20",
            "REJECTED": "bg-rose-500/10 text-rose-300 border border-rose-500/20",
            "CONTESTED": "bg-rose-500/10 text-rose-300 border border-rose-500/20",
            "PROPOSED": "bg-sky-500/10 text-sky-300 border border-sky-500/20",
        }.get(n.get("state"), "bg-slate-700 text-slate-300 border border-slate-600")
        blocked_reason = n.get("merge_blocked_reason_display") or n.get("merge_blocked_reason")
        admin_actions = []
        if is_admin:
            admin_actions.append(
                Button(
                    "Merge",
                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 bg-indigo-600 text-white rounded hover:bg-indigo-500 transition-colors",
                    hx_post=(
                        f"{nav_prefix}/api/identity/{identity_id}/merge/{nid}"
                        f"?source=similar_page&return_to={nav_prefix}/people/{identity_id}/similar"
                    ),
                    hx_target=f"#search-result-{nid}",
                    hx_swap="outerHTML",
                    hx_confirm=f"Merge {n.get('name', 'this identity')} into {name or 'this identity'}?",
                    type="button",
                )
            )
            admin_actions.append(
                Button(
                    "Not Same",
                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 border border-slate-500 text-slate-300 rounded hover:bg-red-500/20 hover:text-red-300 hover:border-red-500/50 transition-colors",
                    hx_post=f"{nav_prefix}/api/identity/{identity_id}/reject-match/{nid}",
                    hx_target=f"#search-result-{nid}",
                    hx_swap="outerHTML",
                    type="button",
                )
            )
            admin_actions.append(
                A(
                    "View Person",
                    href=f"{nav_prefix}/person/{nid}",
                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 border border-slate-600 text-slate-300 rounded hover:border-slate-500 hover:text-white transition-colors",
                    data_testid="similar-review-queue-link",
                )
            )
        card = Div(
            A(
                Img(src=n["crop_url"], alt=n.get("name", ""), cls="w-full h-full object-cover", loading="lazy"),
                href=f"{nav_prefix}/person/{nid}",
                cls="block aspect-[3/4] overflow-hidden bg-slate-800",
            ),
            Div(
                Span(n.get("name", "Unknown"), cls="text-sm text-white font-medium truncate block"),
                Div(
                    Span(
                        state_label,
                        cls=f"text-[10px] px-2 py-0.5 rounded-full {state_cls}",
                        data_testid="similar-result-state",
                    ),
                    _main_mod._cross_community_badge(nid, current_community),
                    cls="flex items-center gap-1 flex-wrap mt-1",
                ),
                Div(
                    Span(tier_label, cls=f"text-sm sm:text-xs px-2 py-0.5 rounded-full text-white {tier_cls}"),
                    Span(f"{n.get('distance', 0):.2f}", cls="text-sm sm:text-xs text-slate-500 ml-2")
                    if is_admin
                    else None,
                    cls="flex items-center gap-1 mt-1",
                ),
                P(
                    "This match is blocked because the faces already appear in the same photo."
                    if blocked_reason == "co_occurrence"
                    else f"Merge blocked: {blocked_reason}"
                    if blocked_reason
                    else "",
                    cls="text-[11px] text-amber-300/80 mt-2 leading-snug",
                )
                if blocked_reason and is_admin
                else None,
                P(
                    "Previously dismissed or contested matches stay visible here so they can be reviewed deliberately.",
                    cls="text-[11px] text-slate-400 mt-2 leading-snug",
                )
                if n.get("state") in {"SKIPPED", "REJECTED", "CONTESTED"}
                else None,
                Span(
                    f"{n.get('face_count', 0)} face{'s' if n.get('face_count', 0) != 1 else ''}",
                    cls="text-sm sm:text-xs text-slate-400 mt-0.5 block",
                )
                if n.get("face_count", 0) > 1
                else None,
                Div(*admin_actions, cls="flex flex-wrap gap-2 mt-3") if admin_actions else None,
                cls="p-2.5",
            ),
            cls="rounded-lg overflow-hidden bg-slate-800 border border-slate-700"
            " hover:border-slate-500 hover:shadow-lg hover:shadow-slate-900/50"
            " hover:-translate-y-1 transition-all duration-300",
            id=f"search-result-{nid}",
        )
        result_cards.append(card)

    nav_links = _main_mod._public_nav_links(active="people", user=user, community_slug=community_slug)

    # Share button for similar page hero
    similar_share_btn = (
        _main_mod.share_button(
            url=f"{nav_prefix}/person/{identity_id}",
            style="button",
            label="Share",
            title=f"{name} — Jews of Rhodes Heritage Archive",
            text=f"Do you recognize {name}? Help us identify people in our heritage photo archive.",
        )
        if name and not name.startswith("Unidentified") and not name.startswith("Identity ")
        else None
    )

    return (
        Title(f"Similar to {name} — Rhodesli"),
        _main_mod._share_script(),
        Style("""
            .similar-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 1rem; }
            @media (max-width: 640px) { .similar-grid { grid-template-columns: repeat(2, 1fr); } }
        """),
        Main(
            Nav(
                Div(
                    A(
                        Span("Rhodesli", cls="text-xl font-bold text-white"),
                        href=f"{nav_prefix}/",
                        cls="hover:opacity-90",
                    ),
                    Div(*nav_links, cls="hidden sm:flex items-center gap-6"),
                    cls="max-w-6xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800 sticky top-0 z-50",
            ),
            _main_mod._admin_bar(user, community_slug=community_slug),
            # Hero section
            Section(
                Div(
                    Div(
                        A(
                            NotStr("&larr; "),
                            "Back to Profile",
                            href=f"{nav_prefix}/person/{identity_id}",
                            cls="text-sm text-indigo-400 hover:text-indigo-300 inline-flex items-center gap-1",
                        ),
                        Span(" | ", cls="text-slate-600 mx-2"),
                        A(
                            "All People",
                            href=f"{nav_prefix}/people",
                            cls="text-sm text-slate-400 hover:text-slate-300",
                        ),
                        cls="mb-4 flex items-center",
                    ),
                    Div(
                        # Large hero face
                        Div(
                            Img(src=hero_url, alt=name, cls="w-full h-full object-cover rounded-xl")
                            if hero_url
                            else Div("No photo", cls="w-full h-full flex items-center justify-center text-slate-500"),
                            cls="w-64 h-80 sm:w-80 sm:h-96 flex-shrink-0 overflow-hidden rounded-xl bg-slate-800",
                        ),
                        # Info beside hero
                        Div(
                            H1(name, cls="text-3xl font-serif font-bold text-white mb-2"),
                            P(f"{total_faces} photo{'s' if total_faces != 1 else ''}", cls="text-slate-400 mb-4"),
                            Div(
                                Span(
                                    f"{mergeable_count} mergeable",
                                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2.5 sm:py-1 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/20",
                                ),
                                Span(
                                    f"{blocked_count} blocked",
                                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2.5 sm:py-1 rounded-full bg-amber-500/10 text-amber-300 border border-amber-500/20",
                                ),
                                Span(
                                    f"{dismissed_count} dismissed/contested",
                                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2.5 sm:py-1 rounded-full bg-slate-700 text-slate-300 border border-slate-600",
                                ),
                                cls="flex flex-wrap gap-2 mb-4",
                                data_testid="similar-admin-summary",
                            )
                            if is_admin and neighbors
                            else None,
                            P(
                                "Use this page to review candidates, then jump straight back into the queue when you need more surrounding context."
                                if is_admin
                                else "",
                                cls="text-sm sm:text-xs text-slate-500 mb-4 max-w-xl",
                            )
                            if is_admin
                            else None,
                            Div(
                                A(
                                    "View Profile",
                                    href=f"{nav_prefix}/person/{identity_id}",
                                    cls="inline-block px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-lg transition-colors",
                                ),
                                A(
                                    f"Review Proposals ({len(target_proposals)})",
                                    href=f"{nav_prefix}/admin/upload-review#identity-group-{identity_id}",
                                    cls="inline-block px-4 py-2 bg-amber-600/90 hover:bg-amber-500 text-white text-sm rounded-lg transition-colors",
                                    data_testid="similar-review-proposals-link",
                                )
                                if target_proposals
                                else None,
                                A(
                                    "Edit in Admin",
                                    href=f"{nav_prefix}/?section={_main_mod._section_for_state(state)}&view=focus&current={identity_id}",
                                    cls="inline-block px-4 py-2 bg-slate-700 hover:bg-slate-600 text-slate-200 text-sm rounded-lg transition-colors",
                                )
                                if is_admin
                                else None,
                                similar_share_btn,
                                cls="flex flex-wrap gap-3 items-center",
                            ),
                            cls="flex flex-col justify-center",
                        ),
                        cls="flex flex-col sm:flex-row gap-6 items-start",
                    ),
                    cls="max-w-6xl mx-auto px-6 pt-10 pb-8",
                ),
            ),
            # Results grid
            Section(
                Div(
                    H2(
                        f"{len(result_cards)} Similar Face{'s' if len(result_cards) != 1 else ''}",
                        cls="text-xl font-bold text-white mb-4",
                    ),
                    Div(*result_cards, cls="similar-grid")
                    if result_cards
                    else P("No similar faces found in the archive.", cls="text-slate-400"),
                    cls="max-w-6xl mx-auto px-6 pb-16",
                ),
            ),
            cls="min-h-screen bg-slate-900",
        ),
    )


@rt("/api/find-similar/{identity_id}")
def get(identity_id: str, sess=None, request=None):
    """Inline Find Similar — returns HTML fragment for expansion panel (AD-194).

    Admin-only HTMX endpoint. Returns hero face + scrollable similar faces
    with Compare/Merge/Not Same actions. Designed to be swapped into an
    expansion-panel div below the identity card.
    """
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    is_admin = user and user.is_admin if user else not _main_mod.is_auth_enabled()
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    registry = _main_mod.load_registry()
    try:
        identity = registry.get_identity(identity_id)
    except KeyError:
        return Response("Identity not found", status_code=404)

    name = ensure_utf8_display(identity.get("name", ""))
    all_face_ids = identity.get("anchor_ids", []) + identity.get("candidate_ids", [])
    crop_files = _main_mod.get_crop_files()

    # Best face for hero
    best_face = _main_mod.get_best_face_id(all_face_ids) if all_face_ids else (all_face_ids[0] if all_face_ids else "")
    face_id = best_face if isinstance(best_face, str) else best_face.get("face_id", "") if best_face else ""
    hero_url = _main_mod.resolve_face_image_url(face_id, crop_files) if face_id else ""

    # Find similar
    face_data = _main_mod.get_face_data()
    photo_registry = _main_mod.load_photo_registry()
    neighbors = []
    try:
        from core.neighbors import find_nearest_neighbors

        neighbors = find_nearest_neighbors(identity_id, registry, photo_registry, face_data, limit=20)
    except Exception as e:
        logging.warning(f"Find similar failed: {e}")

    # Community-scope results: same-community first (FB-147, PERF-007)
    if neighbors and community_slug:
        current_community = getattr(request.state, "community", None) if request else None
        comm_ids = _main_mod._get_community_identity_ids(current_community) if current_community else None
        if comm_ids is not None:
            same_comm = [n for n in neighbors if n["identity_id"] in comm_ids]
            cross_comm = [n for n in neighbors if n["identity_id"] not in comm_ids]
            # Show same-community results first; add cross-community only if < 5 same-community
            if len(same_comm) >= 5:
                neighbors = same_comm[:12]
            else:
                neighbors = (same_comm + cross_comm)[:12]

    # Enhance neighbors with crop URLs
    for n in neighbors:
        nid = n["identity_id"]
        try:
            n_ident = registry.get_identity(nid)
            n_faces = n_ident.get("anchor_ids", []) + n_ident.get("candidate_ids", [])
            n_best = _main_mod.get_best_face_id(n_faces) if n_faces else (n_faces[0] if n_faces else "")
            n_fid = n_best if isinstance(n_best, str) else n_best.get("face_id", "") if n_best else ""
            n["crop_url"] = _main_mod.resolve_face_image_url(n_fid, crop_files)
            n["name"] = ensure_utf8_display(n_ident.get("name", ""))
            n["state"] = n_ident.get("state", "INBOX")
        except KeyError:
            n["crop_url"] = ""
            n["name"] = "Unknown"
            n["state"] = "INBOX"

    # FB-159/160: Re-sort to boost CONFIRMED identities above unnamed fragments
    _state_boost = {"CONFIRMED": 0, "PROPOSED": 1, "INBOX": 1, "SKIPPED": 2, "REJECTED": 2}
    neighbors.sort(key=lambda n: (_state_boost.get(n.get("state", "INBOX"), 1), n.get("distance", 99)))

    # FB-008: Compute reciprocal rank for each neighbor
    if neighbors:
        try:
            from core.neighbors import find_nearest_neighbors as _fnn

            for idx, n in enumerate(neighbors):
                nid = n["identity_id"]
                try:
                    reverse_neighbors = _fnn(nid, registry, photo_registry, face_data, limit=12)
                    reciprocal_rank = None
                    reciprocal_best_name = ""
                    if reverse_neighbors:
                        reciprocal_best_name = reverse_neighbors[0].get("identity_id", "")
                        try:
                            rn_ident = registry.get_identity(reciprocal_best_name)
                            reciprocal_best_name = ensure_utf8_display(rn_ident.get("name", "Unknown"))
                        except KeyError:
                            reciprocal_best_name = "Unknown"
                        for ri, rn in enumerate(reverse_neighbors):
                            if rn["identity_id"] == identity_id:
                                reciprocal_rank = ri + 1
                                break
                    n["reciprocal_rank"] = reciprocal_rank
                    n["reciprocal_best_name"] = reciprocal_best_name
                    n["is_mutual_top"] = idx == 0 and reciprocal_rank == 1
                except Exception:
                    n["reciprocal_rank"] = None
                    n["reciprocal_best_name"] = ""
                    n["is_mutual_top"] = False
        except ImportError:
            pass

    # Confidence tier helper
    def _tier(dist):
        if dist < 0.80:
            return ("Very High", "bg-emerald-600 text-white")
        elif dist < 1.05:
            return ("High", "bg-indigo-600 text-white")
        elif dist < 1.15:
            return ("Moderate", "bg-amber-500 text-white")
        elif dist < 1.30:
            return ("Low", "bg-slate-500 text-white")
        return ("Very Low", "bg-slate-600 text-slate-300")

    # Build similar face tiles
    css_id = make_css_id(identity_id)
    tiles = []
    for n in neighbors:
        if not n.get("crop_url"):
            continue
        nid = n["identity_id"]
        dist = n.get("distance", 99)
        tier_label, tier_cls = _tier(dist)

        # Action buttons
        tile_actions = []
        if is_admin:
            # Compare
            tile_actions.append(
                Button(
                    "Compare",
                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 border border-amber-400/50 text-amber-400 rounded hover:bg-amber-500/20 transition-colors",
                    hx_get=f"{nav_prefix}/api/identity/{identity_id}/compare/{nid}",
                    hx_target="#compare-modal-content",
                    hx_swap="innerHTML",
                    **{"_": "on click remove .hidden from #compare-modal"},
                    type="button",
                )
            )
            # Merge
            if n.get("can_merge", True):
                _n_name = n.get("name", "")
                _merge_confirm = (
                    f"Merge {_n_name} into {name}? All faces will be combined."
                    if name and not name.startswith("Unidentified")
                    else "Merge these identities? This can be undone."
                )
                tile_actions.append(
                    Button(
                        "Merge",
                        cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 bg-indigo-600 text-white rounded hover:bg-indigo-500 transition-colors",
                        hx_post=f"{nav_prefix}/api/identity/{identity_id}/merge/{nid}",
                        hx_target=f"#expand-{css_id}",
                        hx_swap="innerHTML",
                        hx_confirm=_merge_confirm,
                        type="button",
                    )
                )
            # Not Same
            tile_actions.append(
                Button(
                    "Not Same",
                    cls="text-sm sm:text-xs px-4 py-3 sm:px-2 sm:py-1 border border-slate-500 text-slate-400 rounded hover:bg-red-500/20 hover:text-red-300 hover:border-red-500/50 transition-colors",
                    hx_post=f"{nav_prefix}/api/identity/{identity_id}/reject-match/{nid}",
                    hx_target=f"#similar-tile-{make_css_id(nid)}",
                    hx_swap="outerHTML",
                    type="button",
                )
            )

        # FB-008: Reciprocal rank indicator
        recip_el = None
        recip_rank = n.get("reciprocal_rank")
        recip_best = n.get("reciprocal_best_name", "")
        is_mutual = n.get("is_mutual_top", False)
        if is_mutual:
            recip_el = Span(
                "Mutual #1",
                cls="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-600 text-white",
                data_testid="reciprocal-rank",
            )
        elif recip_rank is not None:
            recip_el = Span(
                f"You're their #{recip_rank}",
                cls="text-[10px] text-slate-400",
                data_testid="reciprocal-rank",
            )
        elif recip_best:
            recip_el = Span(
                f"Not in top · #1 is {recip_best}",
                cls="text-[10px] text-amber-500",
                data_testid="reciprocal-rank",
            )

        tile = Div(
            A(
                Img(
                    src=n["crop_url"],
                    alt=n.get("name", ""),
                    cls="w-full aspect-[3/4] object-cover rounded-lg",
                    loading="lazy",
                ),
                href=f"{nav_prefix}/person/{nid}",
                cls="block overflow-hidden",
            ),
            Div(
                Span(n.get("name", "Unknown"), cls="text-sm text-white font-medium truncate block"),
                Div(
                    Span(tier_label, cls=f"text-[10px] px-1.5 py-0.5 rounded-full {tier_cls}"),
                    Span(f"{dist:.2f}", cls="text-[10px] text-slate-500 ml-1") if is_admin else None,
                    cls="flex items-center gap-1 mt-1",
                ),
                Div(recip_el, cls="mt-1") if recip_el else None,
                Div(*tile_actions, cls="flex flex-wrap gap-1 mt-2") if tile_actions else None,
                cls="mt-2",
            ),
            cls="similar-face-tile",
            id=f"similar-tile-{make_css_id(nid)}",
        )
        tiles.append(tile)

    # Close button
    close_btn = Button(
        NotStr("&times;"),
        cls="panel-close text-slate-400 hover:text-white text-xl font-bold bg-transparent border-0 p-1 leading-none",
        **{"_": f"on click set innerHTML of #expand-{css_id} to ''"},
        type="button",
        title="Close",
        aria_label="Close",
    )

    # Build the fragment
    hero_section = Div(
        Img(src=hero_url, alt=name, cls="w-20 h-20 rounded-lg object-cover flex-shrink-0") if hero_url else None,
        Div(
            Span(name or "Unidentified", cls="text-xl sm:text-lg font-semibold text-white block"),
            Span(f"{len(all_face_ids)} face{'s' if len(all_face_ids) != 1 else ''}", cls="text-sm text-slate-400"),
            A(
                "View Profile",
                href=f"{nav_prefix}/person/{identity_id}",
                cls="text-sm sm:text-xs text-indigo-400 hover:text-indigo-300 block mt-1",
            ),
            cls="min-w-0",
        ),
        Div(cls="flex-1"),
        close_btn,
        cls="flex items-start gap-4 mb-4",
    )

    results_section = Div(
        H4(f"{len(tiles)} Similar Face{'s' if len(tiles) != 1 else ''}", cls="text-sm font-medium text-slate-300 mb-3"),
        Div(*tiles, cls="similar-faces") if tiles else P("No similar faces found.", cls="text-sm text-slate-500"),
    )

    return Div(hero_section, results_section, data_testid="find-similar-panel")


# =============================================================================
# ROUTES — Collections
# =============================================================================


@rt("/collections")
def get(sess=None, request=None):
    """Collection directory — list all collections with preview thumbnails."""
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)
    archive_name = _archive_name(request, community_slug)

    from app.archive_scope import scope_for

    collections = _get_collections_data(scope_for(request))

    # Build collection cards
    cards = []
    for col_name in sorted(collections.keys(), key=lambda n: -len(collections[n]["photos"])):
        col = collections[col_name]
        photo_count = len(col["photos"])
        slug = col["slug"]

        # Preview thumbnails (first 4 photos)
        previews = []
        for photo in col["photos"][:4]:
            photo_path = photo.get("path", "")
            if photo_path:
                url = storage.get_photo_url(photo_path)
                previews.append(
                    Img(
                        src=url,
                        alt="",
                        cls="w-full h-24 object-cover rounded",
                        loading="lazy",
                        onerror="this.style.display='none'",
                    )
                )

        preview_grid = Div(*previews, cls="grid grid-cols-2 gap-1 mb-3") if previews else ""

        # Face counts
        face_line = f"{col['identified_count']} identified"
        if col["unidentified_count"] > 0:
            face_line += f", {col['unidentified_count']} unknown"

        cards.append(
            A(
                preview_grid,
                H3(col_name, cls="text-white font-semibold text-sm mb-1 line-clamp-2"),
                P(f"{photo_count} photo{'s' if photo_count != 1 else ''}", cls="text-sm sm:text-xs text-slate-400"),
                P(face_line, cls="text-sm text-slate-400 mt-0.5"),
                href=f"{nav_prefix}/collection/{slug}",
                cls="block bg-slate-800/50 rounded-xl p-4 border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                data_testid="collection-card",
            )
        )

    nav_links = _main_mod._public_nav_links(active="collections", user=user, community_slug=community_slug)

    page_style = Style("html, body { margin: 0; } body { background-color: #0f172a; }")

    return (
        Title("Collections — Rhodesli"),
        *_main_mod.og_tags(
            "Collections — Rhodesli Heritage Archive",
            f"Browse photo collections from {archive_name or 'the Rhodes heritage archive'}.",
            canonical_url=f"{nav_prefix}/collections",
        ),
        page_style,
        Div(
            Nav(
                Div(
                    A(
                        _archive_brand(archive_name),
                        href=f"{nav_prefix}/",
                        cls="hover:opacity-90",
                    ),
                    Div(*nav_links, cls="hidden sm:flex items-center gap-6"),
                    cls="max-w-6xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="fixed top-0 left-0 right-0 h-16 bg-slate-900/80 backdrop-blur-md border-b border-slate-800 z-50",
            ),
            Div(
                Div(
                    H1("Collections", cls="text-2xl md:text-3xl font-bold text-white mb-2"),
                    _main_mod.share_button(
                        url=f"{nav_prefix}/collections",
                        style="link",
                        label="Share",
                        title="Collections — Rhodesli",
                        text=f"Browse photo collections from {archive_name or 'the Rhodes heritage archive'}",
                    ),
                    cls="flex items-center justify-between",
                ),
                P(
                    f"{len(collections)} collection{'s' if len(collections) != 1 else ''} in the archive",
                    cls="text-slate-400 mb-8",
                ),
                Div(*cards, cls="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4"),
                cls="max-w-6xl mx-auto px-6 pt-24 pb-16",
            ),
            cls="min-h-screen bg-slate-900",
        ),
    )


COLLECTION_PAGE_SIZE = 48  # divisible by the 1/2/3/4-column grid


def _collection_more_button(nav_prefix: str, slug: str, shown: int, total: int):
    """'Show more photos' control: htmx appends the next batch in place; without JS the
    plain link reloads the page showing one more batch (no content is ever unreachable)."""
    if shown >= total:
        return None
    next_page = shown // COLLECTION_PAGE_SIZE + 1
    remaining = min(COLLECTION_PAGE_SIZE, total - shown)
    noun = "photo" if remaining == 1 else "photos"
    return A(
        f"Show {remaining} more {noun} ({shown} of {total} shown)",
        href=f"{nav_prefix}/collection/{slug}?page={next_page}",
        hx_get=f"{nav_prefix}/collection/{slug}?page={next_page}&partial=1",
        hx_target="this",
        hx_swap="outerHTML",
        hx_push_url="false",
        cls="col-span-full block text-center px-5 py-4 min-h-[48px] bg-slate-800/70 hover:bg-slate-700 text-slate-200 text-sm rounded-lg border border-slate-700/60 transition-colors",
        data_testid="collection-show-more",
    )


@rt("/collection/{slug}")
def get(slug: str, sess=None, request=None, page: int = 1, partial: int = 0):
    """Collection detail page — shareable view of all photos in a collection.

    Photos render in batches of COLLECTION_PAGE_SIZE (a 636-photo collection used to put
    every image and tap target on one mobile page). ``page=N`` shows the first N batches;
    ``partial=1`` (htmx) returns only batch N plus the next "show more" control.
    """
    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)
    archive_name = _archive_name(request, community_slug)

    # Scoped: another archive's collection is "not found" here rather than shown.
    from app.archive_scope import scope_for

    collections = _get_collections_data(scope_for(request))
    col_name = _collection_from_slug(slug, collections)

    if not col_name or col_name not in collections:
        page_style = Style("html, body { margin: 0; } body { background-color: #0f172a; }")
        return (
            Title("Collection Not Found — Rhodesli"),
            page_style,
            Div(
                Div(
                    H1("Collection Not Found", cls="text-2xl font-bold text-white mb-4"),
                    P("This collection doesn't exist.", cls="text-slate-400"),
                    A(
                        "Browse all collections \u2192",
                        href=f"{nav_prefix}/collections",
                        cls="text-indigo-400 hover:text-indigo-300 mt-4 inline-block",
                    ),
                    cls="max-w-4xl mx-auto px-6 pt-24",
                ),
                cls="min-h-screen bg-slate-900",
            ),
        )

    col = collections[col_name]
    photos = col["photos"]
    registry = _main_mod.load_registry()

    # Only renderable rows count toward batches, in a stable order; a fragment is served only to
    # htmx requests (a direct ?partial= link gets the full page); pages past the end clamp.
    renderable = [p for p in photos if p.get("path")]
    is_htmx = request is not None and request.headers.get("HX-Request", "").lower() == "true"
    partial = bool(partial) and is_htmx
    total_photos = len(renderable)
    last_page = max(1, -(-total_photos // COLLECTION_PAGE_SIZE))
    page = min(max(1, int(page or 1)), last_page)
    batch_start = (page - 1) * COLLECTION_PAGE_SIZE if partial else 0
    shown = min(page * COLLECTION_PAGE_SIZE, total_photos)
    page_photos = renderable[batch_start:shown]

    # Build photo grid (only the photos being shown)
    photo_cards = []
    for position, photo in enumerate(page_photos, start=batch_start + 1):
        photo_path = photo.get("path", "")
        photo_id = photo.get("photo_id", "")
        if not photo_path:
            continue
        url = storage.get_photo_url(photo_path)

        # Count faces
        face_ids = photo.get("face_ids", [])
        identified = 0
        unknown = 0
        for fid in face_ids:
            ident = _main_mod.get_identity_for_face(registry, fid)
            if ident and ident.get("state") == "CONFIRMED" and not ident.get("name", "").startswith("Unidentified"):
                identified += 1
            elif ident:
                unknown += 1

        face_badge = ""
        if identified + unknown > 0:
            badge_text = f"{identified} named"
            if unknown > 0:
                badge_text += f", {unknown} unknown"
            face_badge = Div(
                badge_text,
                cls="absolute bottom-1 left-1 text-[10px] px-1.5 py-0.5 rounded bg-black/70 text-slate-300",
            )

        photo_cards.append(
            A(
                Div(
                    Img(
                        src=url,
                        alt="",
                        cls="w-full h-40 md:h-48 object-cover",
                        loading="lazy",
                        onerror="this.style.display='none'",
                    ),
                    face_badge if face_badge else None,
                    cls="relative rounded-lg overflow-hidden",
                ),
                href=f"{nav_prefix}/photo/{photo_id}" if photo_id else "#",
                cls="block hover:opacity-90 transition-opacity",
                data_testid="collection-photo",
                aria_label=f"Photo {position} of {total_photos} · {col_name}",
                data_position=str(position),
            )
        )

    more_button = _collection_more_button(nav_prefix, slug, shown, total_photos)
    if partial:
        # htmx fragment: the next batch of cards plus the next control, swapped in place
        return (*photo_cards, more_button) if more_button else tuple(photo_cards)

    # People in this collection
    people_in_collection = set()
    for photo in photos:
        for fid in photo.get("face_ids", []):
            ident = _main_mod.get_identity_for_face(registry, fid)
            if ident and ident.get("state") == "CONFIRMED" and not ident.get("name", "").startswith("Unidentified"):
                people_in_collection.add(ident.get("identity_id"))

    people_section = ""
    if people_in_collection:
        people_items = []
        for pid in sorted(
            people_in_collection,
            key=lambda x: _main_mod._safe_get_identity(registry, x).get("name", "").lower(),
        ):
            p_ident = _main_mod._safe_get_identity(registry, pid)
            p_name = ensure_utf8_display(p_ident.get("name", "Unknown"))
            people_items.append(
                A(
                    p_name,
                    href=f"{nav_prefix}/person/{pid}",
                    cls="inline-block px-4 py-3 sm:px-2.5 sm:py-1 text-sm sm:text-xs rounded-full bg-slate-800/60 text-slate-300 hover:text-white border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                )
            )
        people_section = Div(
            H3(
                f"People in this Collection ({len(people_in_collection)})",
                cls="text-sm font-semibold text-slate-300 mb-3",
            ),
            Div(*people_items, cls="flex flex-wrap gap-2"),
            cls="mt-8",
        )

    nav_links = _main_mod._public_nav_links(active="collections", user=user, community_slug=community_slug)

    share_url = f"{nav_prefix}/collection/{slug}"
    og_image_url = ""
    for photo in photos:
        photo_path = photo.get("path", "")
        if photo_path:
            og_image_url = storage.get_photo_url(photo_path)
            if og_image_url:
                break

    page_style = Style("html, body { margin: 0; } body { background-color: #0f172a; }")

    return (
        Title(f"{col_name} — Rhodesli"),
        *_main_mod.og_tags(
            f"{col_name} — Rhodesli Heritage Archive",
            f"Browse {len(photos)} photos from the {col_name}.",
            image_url=og_image_url,
            canonical_url=share_url,
        ),
        page_style,
        Div(
            Nav(
                Div(
                    A(
                        _archive_brand(archive_name),
                        href=f"{nav_prefix}/",
                        cls="hover:opacity-90",
                    ),
                    Div(*nav_links, cls="hidden sm:flex items-center gap-6"),
                    cls="max-w-6xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="fixed top-0 left-0 right-0 h-16 bg-slate-900/80 backdrop-blur-md border-b border-slate-800 z-50",
            ),
            Div(
                # Breadcrumb
                Div(
                    A(
                        "Collections",
                        href=f"{nav_prefix}/collections",
                        cls="inline-flex items-center min-h-11 text-indigo-300 hover:text-white text-sm",
                    ),
                    Span(" / ", cls="text-slate-600 mx-2"),
                    Span(col_name, cls="text-slate-300 text-sm"),
                    cls="mb-6",
                ),
                # Header
                Div(
                    H1(col_name, cls="text-2xl md:text-3xl font-bold text-white mb-2"),
                    Div(
                        Span(f"{total_photos} photo{'s' if total_photos != 1 else ''}", cls="text-slate-400"),
                        Span(" \u00b7 ", cls="text-slate-600 mx-2"),
                        Span(f"{col['identified_count']} people identified", cls="text-emerald-400"),
                        cls="text-sm mb-4",
                    ),
                    # Action buttons
                    Div(
                        Button(
                            NotStr(_main_mod._SHARE_ICON_SVG),
                            " Share Collection",
                            cls="px-5 py-4 sm:px-3 sm:py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-lg transition-colors inline-flex items-center gap-1",
                            type="button",
                            data_action="share-photo",
                            data_share_url=share_url,
                        ),
                        A(
                            "View on Timeline \u2192",
                            href=f"{nav_prefix}/timeline?collection={quote(col_name)}",
                            cls="text-sm text-indigo-400 hover:text-indigo-300 ml-4",
                        ),
                        A(
                            "+ Add Photos",
                            href=f"{nav_prefix}/upload",
                            cls="px-5 py-4 sm:px-3 sm:py-1.5 bg-emerald-700 hover:bg-emerald-600 text-white text-sm rounded-lg transition-colors inline-flex items-center gap-1 ml-3",
                        )
                        if (user and user.is_admin if _main_mod.is_auth_enabled() else False)
                        else None,
                        cls="flex items-center flex-wrap gap-2 mb-6",
                    ),
                    cls="mb-6",
                ),
                # Help identify banner
                Div(
                    P(
                        f"{col['unidentified_count']} face{'s' if col['unidentified_count'] != 1 else ''} waiting to be identified in this collection.",
                        cls="text-sm text-slate-300",
                    ),
                    A(
                        "Help Identify \u2192",
                        href=f"{nav_prefix}/help",
                        cls="text-sm text-indigo-400 hover:text-indigo-300 font-medium ml-4",
                    ),
                    cls="bg-indigo-900/20 border border-indigo-800/30 rounded-lg px-4 py-3 flex items-center justify-between mb-6",
                    data_testid="help-identify-banner",
                )
                if col["unidentified_count"] > 0
                else "",
                # Photo grid
                Div(
                    *photo_cards,
                    more_button,
                    cls="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3",
                    data_testid="collection-photo-grid",
                    hx_on__after_settle="""
                        const cards = this.querySelectorAll('[data-position]');
                        const count = cards.length;
                        const status = document.getElementById('collection-status');
                        if (count > Number(status.dataset.shown)) {
                            cards[Number(status.dataset.shown)].focus({preventScroll:true});
                            status.dataset.shown = count;
                            status.textContent = count + ' photos now shown';
                        }
                    """,
                ),
                P(
                    role="status",
                    id="collection-status",
                    data_shown=shown,
                    cls="text-sm text-center text-slate-300 mt-3",
                ),
                # People section
                people_section,
                cls="max-w-6xl mx-auto px-6 pt-24 pb-16",
            ),
            cls="min-h-screen bg-slate-900",
        ),
    )
