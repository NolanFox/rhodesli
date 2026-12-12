"""
Person routes extracted from app/main.py.

All /person/* and /api/person/* routes plus person-exclusive helpers.
Shared helpers (caches, registries, UI builders) remain in app.main.
"""

import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from fasthtml.common import *
from starlette.responses import HTMLResponse, RedirectResponse, Response

from app import archive_contributions
from app.auth import get_current_user
from core.photo_dates import capture_year
from core.ui_safety import ensure_utf8_display

# Import route decorator only (bound once, never reassigned)
from app.main import rt
from app.supabase_data import get_supabase_client
from app.utils import photo_url, _section_for_state

# All other main.py functions accessed via module reference
# so that test patches on app.main.X work correctly
import app.main as _main_mod

logger = logging.getLogger(__name__)


def _detect_person_community(person_id: str) -> str | None:
    """Detect which community a person belongs to by checking identity_communities.

    Returns the community slug if the person belongs to a non-default community,
    or None if rhodes/unknown. Used for auto-redirect on /person/{id} without prefix.
    """
    try:
        from app.supabase_data import load_communities

        communities = load_communities() or []
        from app.archive_visibility import listed

        for comm in communities:
            if not listed(comm):
                continue
            slug = comm.get("slug", "")
            if slug == "rhodes":
                continue  # Skip default — no redirect needed
            comm_ids = _main_mod._get_community_identity_ids(comm)
            if comm_ids and person_id in comm_ids:
                return slug
    except Exception:
        pass
    return None


# =============================================================================
# HELPERS — Person-exclusive (not used outside person routes)
# =============================================================================

# --- Person Comments ---
# _load_person_comments, _save_person_comments, and _person_comments_cache
# remain in app.main so that test patches on app.main work correctly.


def _bbox_iou(box_a, box_b) -> float:
    """Compute IoU for two [x1, y1, x2, y2] boxes."""
    if not box_a or not box_b or len(box_a) < 4 or len(box_b) < 4:
        return 0.0
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0
    inter_area = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)
    area_a = max(ax2 - ax1, 0) * max(ay2 - ay1, 0)
    area_b = max(bx2 - bx1, 0) * max(by2 - by1, 0)
    union_area = area_a + area_b - inter_area
    if union_area <= 0:
        return 0.0
    return inter_area / union_area


def _name_provenance_line(person_id: str, is_admin: bool):
    """Show provenance of this person's name — who suggested it, when approved.

    Only shown for admins. Returns None if no provenance is available.
    """
    if not is_admin:
        return None

    try:
        annotations = _main_mod._load_annotations()
        for ann in annotations.get("annotations", {}).values():
            if (
                ann.get("target_id") == person_id
                and ann.get("type") == "name_suggestion"
                and ann.get("status") == "approved"
            ):
                parts = []
                if ann.get("submitted_by"):
                    parts.append(f"Suggested by {ann['submitted_by']}")
                if ann.get("submitted_at"):
                    parts.append(f"on {ann['submitted_at'][:10]}")
                if ann.get("reviewed_by"):
                    parts.append(f"approved by {ann['reviewed_by']}")
                if ann.get("reviewed_at"):
                    parts.append(f"on {ann['reviewed_at'][:10]}")
                if parts:
                    return P(
                        " · ".join(parts),
                        cls="text-sm sm:text-xs text-slate-500 mt-1",
                        data_testid="name-provenance",
                    )
    except Exception:
        pass
    return None


def _photo_context_conflict(photo_meta: dict | None, registry, person_id: str) -> bool:
    """Return True when this person's presence in the photo is disputed."""
    if not photo_meta or not person_id:
        return False

    face_infos = []
    for face in photo_meta.get("faces", []):
        bbox = face.get("bbox") or []
        if len(bbox) < 4:
            continue
        identity = _main_mod.get_identity_for_face(registry, face.get("face_id", ""))
        if not identity:
            continue
        face_infos.append(
            {
                "bbox": bbox,
                "identity_id": identity.get("identity_id"),
                "state": identity.get("state", "INBOX"),
            }
        )

    context_faces = [fi for fi in face_infos if fi.get("identity_id") == person_id]
    if not context_faces:
        return False
    if any(fi.get("state") in {"REJECTED", "CONTESTED"} for fi in context_faces):
        return True

    for context_face in context_faces:
        for other in face_infos:
            if other is context_face or other.get("identity_id") == person_id:
                continue
            if _bbox_iou(context_face["bbox"], other["bbox"]) >= 0.8:
                return True
    return False


def _life_events_section(person_id: str, nav_prefix: str = ""):
    """Build the life events section for person pages (PRD-011). Lazy import to avoid circular."""
    from app.event_routes import person_events_section

    return person_events_section(person_id, nav_prefix=nav_prefix)


def _person_comments_section(person_id: str, is_admin: bool = False, nav_prefix: str = ""):
    """Build the comments section for person pages."""
    comments_data = _main_mod._load_person_comments()
    person_comments = comments_data.get("comments", {}).get(person_id, [])
    visible_comments = [c for c in person_comments if c.get("status", "visible") == "visible"]

    comment_items = []
    for c in visible_comments:
        author = c.get("author", "Anonymous")
        text = c.get("text", "")
        ts = c.get("timestamp", "")
        date_str = ts[:10] if ts else ""

        hide_btn = None
        if is_admin:
            hide_btn = Button(
                "Hide",
                hx_post=f"{nav_prefix}/api/person/{person_id}/comment/{c.get('id', '')}/hide",
                hx_target=f"#comment-{c.get('id', '')}",
                hx_swap="outerHTML",
                cls="text-sm sm:text-xs text-rose-400 hover:text-rose-300 ml-2",
            )

        comment_items.append(
            Div(
                Div(
                    Span(author, cls="text-sm font-medium text-slate-300"),
                    Span(f" · {date_str}", cls="text-sm sm:text-xs text-slate-600") if date_str else None,
                    hide_btn,
                    cls="flex items-center mb-1",
                ),
                P(text, cls="text-sm text-slate-400 leading-relaxed"),
                cls="py-3 border-b border-slate-800/50 last:border-0",
                id=f"comment-{c.get('id', '')}",
            )
        )

    # Comment form (no login required)
    form = Form(
        Input(type="hidden", name="person_id", value=person_id),
        Div(
            Input(
                type="text",
                name="author",
                placeholder="Your name (optional)",
                cls="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-white text-sm placeholder-slate-500 focus:border-indigo-500 focus:outline-none",
            ),
            cls="mb-3",
        ),
        Div(
            Textarea(
                name="text",
                placeholder="Share a memory, correction, or anything you know about this person...",
                rows=3,
                cls="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-white text-sm placeholder-slate-500 focus:border-indigo-500 focus:outline-none resize-none",
            ),
            cls="mb-3",
        ),
        Button(
            "Post Comment",
            type="submit",
            cls="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium rounded-lg transition-colors",
        ),
        hx_post=f"{nav_prefix}/api/person/{person_id}/comment",
        hx_target="#person-comments-list",
        hx_swap="innerHTML",
    )

    return Div(
        H3(f"Comments ({len(visible_comments)})", cls="text-3xl font-serif tracking-tight text-white mb-6"),
        Div(*comment_items, id="person-comments-list")
        if comment_items
        else Div(
            P("No comments yet. Be the first to share a memory!", cls="text-sm text-slate-500 italic"),
            id="person-comments-list",
        ),
        Div(form, cls="mt-6"),
        cls="mt-10 pt-8 border-t border-slate-800",
        id="annotations",
        data_testid="comments-section",
    )


def _story_form(person_id: str, nav_prefix: str, store: str):
    """Use the verified story insert on connected archives, never the legacy comments list."""
    if store not in {"postgres", "json"}:
        return None
    action = f"{nav_prefix}/api/annotations/submit"
    fields = (
        Input(type="hidden", name="target_type", value="identity"),
        Input(type="hidden", name="target_id", value=person_id),
        Input(type="hidden", name="annotation_type", value="story"),
    )
    text_field = "value"

    return Form(
        *fields,
        Label("Share a story", fr="person-story", cls="block text-xl font-serif text-white"),
        P(
            "What do you remember about this person? We review submissions before they appear here.",
            id="person-story-hint",
            cls="mt-2 text-sm text-slate-300",
        ),
        Textarea(
            id="person-story",
            name=text_field,
            aria_describedby="person-story-hint",
            required=True,
            maxlength=10000,
            rows=4,
            cls="mt-3 w-full rounded-lg bg-slate-800 border border-slate-600 p-3 text-white",
        ),
        Button(
            "Send for review",
            type="submit",
            cls="mt-2 min-h-[44px] rounded-lg bg-indigo-600 px-4 text-sm text-white hover:bg-indigo-500",
        ),
        action=action,
        method="post",
        hx_post=action,
        hx_target="this",
        hx_swap="outerHTML",
        hx_disabled_elt="find button",
        cls="max-w-2xl",
    )


def public_person_page(
    person_id: str,
    view: str = "faces",
    sort_by: str = "date_asc",
    user=None,
    is_admin: bool = False,
    community_slug: str = "rhodes",
    photos_share: bool = False,
) -> tuple:
    """
    Build the public shareable person page.

    Shows all photos of a specific identified person — the page you share
    when you want to say "Look at all these photos of Aunt Selma!"
    No authentication required.

    photos_share=True renders the dedicated "Photos of <Name>" share target
    (PRD-065): OG/title framing is photo-centric and og:url points at the
    /person/<id>/photos path. The gallery + viewer are otherwise identical.
    """
    from app.archive_scope import scope_for
    from app.browse_routes import visible_face_entries, visible_photo_for_face, visible_photos_for_faces

    scope = scope_for(None)
    unscoped = scope.mode == "open"
    registry = _main_mod.load_registry()
    nav_prefix = _main_mod.community_url_prefix(community_slug)
    try:
        identity = registry.get_identity(person_id)
    except KeyError:
        identity = None

    # UX-038: Redirect merged identities to canonical person (follow chains)
    if identity and identity.get("merged_into"):
        canonical_id = identity["merged_into"]
        visited = {person_id, canonical_id}
        for _ in range(10):  # max 10 hops to prevent infinite loops
            try:
                target = registry.get_identity(canonical_id)
            except KeyError:
                target = None
            if not target or not target.get("merged_into"):
                break
            next_id = target["merged_into"]
            if next_id in visited:
                # Circular chain — treat as not found
                style_404 = Style("html, body { margin: 0; } body { background-color: #0f172a; }")
                page_html = (
                    to_xml(Title("Person Not Found - Rhodesli"))
                    + to_xml(style_404)
                    + to_xml(
                        Main(
                            Nav(
                                Div(
                                    A(
                                        Span("Rhodesli", cls="text-xl font-bold text-white"),
                                        href=f"{nav_prefix}/",
                                        cls="hover:opacity-90",
                                    ),
                                    cls="max-w-5xl mx-auto px-6 flex items-center justify-between h-16",
                                ),
                                cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800",
                            ),
                            Div(
                                Div(
                                    Span("404", cls="text-6xl font-bold text-slate-700 block mb-4"),
                                    H1("Person not found", cls="text-2xl font-serif font-bold text-white mb-3"),
                                    P(
                                        "This person hasn't been identified in our archive yet.",
                                        cls="text-slate-400 mb-8",
                                    ),
                                    A(
                                        "Explore the Archive",
                                        href=f"{nav_prefix}/?section=photos",
                                        cls="inline-block px-6 py-3 bg-indigo-600 text-white font-medium rounded-lg hover:bg-indigo-500 transition-colors",
                                    ),
                                    cls="text-center",
                                ),
                                cls="flex items-center justify-center min-h-[60vh]",
                            ),
                            cls="min-h-screen bg-slate-900",
                        ),
                    )
                )
                return HTMLResponse(page_html, status_code=404)
            visited.add(next_id)
            canonical_id = next_id
        # Preserve the /photos share target when redirecting merged identities (PRD-065).
        canonical_suffix = "/photos" if photos_share else ""
        return RedirectResponse(f"{nav_prefix}/person/{canonical_id}{canonical_suffix}", status_code=301)

    if not identity:
        style_404 = Style("html, body { margin: 0; } body { background-color: #0f172a; }")
        page_html = (
            to_xml(
                Title("Person Not Found - Rhodesli"),
            )
            + to_xml(style_404)
            + to_xml(
                Main(
                    Nav(
                        Div(
                            A(
                                Span("Rhodesli", cls="text-xl font-bold text-white"),
                                href=f"{nav_prefix}/",
                                cls="hover:opacity-90",
                            ),
                            cls="max-w-5xl mx-auto px-6 flex items-center justify-between h-16",
                        ),
                        cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800",
                    ),
                    Div(
                        Div(
                            Span("404", cls="text-6xl font-bold text-slate-700 block mb-4"),
                            H1("Person not found", cls="text-2xl font-serif font-bold text-white mb-3"),
                            P("This person hasn't been identified in our archive yet.", cls="text-slate-400 mb-8"),
                            A(
                                "Explore the Archive",
                                href=f"{nav_prefix}/?section=photos",
                                cls="inline-block px-6 py-3 bg-indigo-600 text-white font-medium rounded-lg hover:bg-indigo-500 transition-colors",
                            ),
                            cls="text-center",
                        ),
                        cls="flex items-center justify-center min-h-[60vh]",
                    ),
                    cls="min-h-screen bg-slate-900",
                ),
            )
        )
        return HTMLResponse(page_html, status_code=404)

    raw_name = ensure_utf8_display(identity.get("name"))
    display_name = raw_name or f"Person {person_id[:8]}"
    state = identity.get("state", "INBOX")
    is_state_confirmed = state == "CONFIRMED"
    is_confirmed = is_state_confirmed and not display_name.startswith("Unidentified")
    target_proposals = _main_mod._get_proposal_targets_for_identity(person_id) if is_admin and unscoped else []
    similar_container_id = f"person-similar-{person_id}"

    def _person_photo_href(photo_id: str) -> str:
        if not photo_id:
            return "#"
        return f"{nav_prefix}/photo/{photo_id}?identity_id={person_id}&sort_by={sort_by}"

    # Only the current archive's evidence can affect the hero, share card, dates or gallery.
    all_face_ids = visible_face_entries(identity, scope)
    face_id_strings = [f if isinstance(f, str) else f.get("face_id", "") for f in all_face_ids]

    # Get photos where this person appears
    photo_ids = visible_photos_for_faces(face_id_strings, scope)
    crop_files = _main_mod.get_crop_files()

    # Get best face crop for avatar
    best_face_id = _main_mod.get_best_face_id(all_face_ids)
    avatar_url = _main_mod.resolve_face_image_url(best_face_id, crop_files) if best_face_id and crop_files else None

    if sort_by not in {"date_asc", "date_desc", "uploaded_desc", "uploaded_asc"}:
        sort_by = "date_asc"

    date_labels = _main_mod._display_date_labels(scope)

    def _is_unresolved_face(face_id: str) -> bool:
        if not scope.face(face_id):
            return False
        ident = _main_mod.get_identity_for_face(registry, face_id)
        ident_state = ident.get("state", "INBOX") if ident else None
        ident_name = ident.get("name", "Unidentified") if ident else "Unidentified"
        return not (ident_state == "CONFIRMED" and not ident_name.startswith("Unidentified"))


    def _parse_uploaded_timestamp(value):
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            return None

    def _build_sort_meta(photo_id: str, pm: dict | None):
        pm = pm or {}
        # documented capture date, else model estimate; never the scan/EXIF timestamp
        year = capture_year(pm, date_labels.get(photo_id))
        uploaded_ts = _parse_uploaded_timestamp(pm.get("created_at") or pm.get("updated_at"))
        return {
            "year": year,
            "has_year": year is not None,
            "uploaded_ts": uploaded_ts,
            "has_uploaded_ts": uploaded_ts is not None,
        }

    def _gallery_sort_key(sort_meta: dict, stable: str):
        year = sort_meta["year"] if sort_meta["has_year"] else 0
        uploaded_ts = sort_meta["uploaded_ts"] if sort_meta["has_uploaded_ts"] else 0.0
        if sort_by == "date_desc":
            return (0 if sort_meta["has_year"] else 1, -year, -uploaded_ts, stable)
        if sort_by == "uploaded_desc":
            return (
                0 if sort_meta["has_uploaded_ts"] else 1,
                -uploaded_ts,
                year if sort_meta["has_year"] else 9999,
                stable,
            )
        if sort_by == "uploaded_asc":
            return (
                0 if sort_meta["has_uploaded_ts"] else 1,
                uploaded_ts,
                year if sort_meta["has_year"] else 9999,
                stable,
            )
        return (0 if sort_meta["has_year"] else 1, year if sort_meta["has_year"] else 9999, uploaded_ts, stable)

    # Get collections this person appears in
    collections = set()
    for pid in photo_ids:
        pm = _main_mod.get_photo_metadata(pid)
        if pm and pm.get("collection"):
            collections.add(pm["collection"])

    # --- Build face gallery items ---
    face_entries = []
    for face_id_entry in all_face_ids:
        fid = face_id_entry if isinstance(face_id_entry, str) else face_id_entry.get("face_id", "")
        crop_url = _main_mod.resolve_face_image_url(fid, crop_files) if crop_files else None
        if not crop_url:
            continue
        # Find the photo for this face
        face_photo_id = visible_photo_for_face(fid, scope)
        face_photo = _main_mod.get_photo_metadata(face_photo_id) if face_photo_id else None
        context_conflict = _photo_context_conflict(face_photo, registry, person_id)
        source_label = ""
        if face_photo:
            source_label = face_photo.get("collection", "") or face_photo.get("source", "") or ""

        face_entries.append(
            {
                "sort_key": _gallery_sort_key(
                    _build_sort_meta(face_photo_id, face_photo), f"{face_photo_id or 'zz'}:{fid}"
                ),
                "item": A(
                    Div(
                        Img(
                            src=crop_url,
                            alt=f"{display_name}",
                            cls="w-full aspect-square object-cover face-crop-enter",
                            onerror="this.style.display='none'",
                        ),
                        # Admin-only review language — never shown to the public on
                        # the shareable /person/{id}/photos gallery (Codex P2, Session 165).
                        Span(
                            "Needs review",
                            cls="absolute top-2 left-2 bg-rose-500/85 text-white text-[10px] font-medium px-2 py-0.5 rounded-full shadow-sm",
                            data_testid="person-gallery-conflict",
                        )
                        if (context_conflict and is_admin)
                        else None,
                        Div(
                            P(source_label, cls="text-[10px] text-white/90 text-center truncate w-full leading-snug")
                            if source_label
                            else None,
                            cls="absolute bottom-0 inset-x-0 bg-gradient-to-t from-slate-900/90 to-transparent pt-6 pb-2 px-2 opacity-0 group-hover:opacity-100 transition-opacity flex justify-center items-end z-20",
                        )
                        if source_label
                        else None,
                        cls="relative w-full aspect-square rounded-lg overflow-hidden cursor-pointer transition-all duration-300 hover:scale-[1.02] hover:shadow-xl hover:z-30 hover:ring-2 hover:ring-indigo-400/50 shadow-sm bg-slate-800",
                    ),
                    href=_person_photo_href(face_photo_id),
                    onclick="event.preventDefault(); window.openLightbox(this.href, this.querySelector('img').src);",
                    cls="flex flex-col group block outline-none",
                    title=f"View photo of {display_name}",
                    data_testid="person-gallery-item-conflicted" if context_conflict else None,
                ),
            }
        )

    face_entries.sort(key=lambda entry: entry["sort_key"])
    face_gallery_items = [entry["item"] for entry in face_entries]

    # --- Build photo gallery items ---
    photo_entries = []
    for pid in photo_ids:
        pm = _main_mod.get_photo_metadata(pid)
        if not pm:
            continue
        filename = pm["filename"]
        collection_label = pm.get("collection", "") or ""
        context_conflict = _photo_context_conflict(pm, registry, person_id)
        photo_entries.append(
            {
                "sort_key": _gallery_sort_key(_build_sort_meta(pid, pm), pid),
                "item": A(
                    Div(
                        Img(
                            src=photo_url(filename),
                            alt=f"Photo featuring {display_name}",
                            cls="w-full h-auto rounded-lg shadow-sm",
                            loading="lazy",
                        ),
                        # Admin-only review language — suppressed for the public on
                        # the shareable /person/{id}/photos gallery (Codex P2, Session 165).
                        Span(
                            "Needs review",
                            cls="absolute top-2 left-2 bg-rose-500/85 text-white text-[10px] font-medium px-2 py-0.5 rounded-full shadow-sm",
                            data_testid="person-gallery-conflict",
                        )
                        if (context_conflict and is_admin)
                        else None,
                        cls="relative overflow-hidden rounded-lg",
                    ),
                    P(
                        "Conflicting face assignment",
                        cls="text-[10px] text-rose-300 mt-2 text-center leading-snug",
                    )
                    if (context_conflict and is_admin)
                    else None,
                    P(collection_label, cls="text-sm italic text-slate-400 mt-2 text-center leading-snug")
                    if collection_label
                    else None,
                    href=_person_photo_href(pid),
                    onclick="event.preventDefault(); window.openLightbox(this.href, this.querySelector('img').src);",
                    cls="flex flex-col group mb-6 transition-all duration-300 hover:scale-[1.02] hover:shadow-xl hover:z-30 cursor-pointer outline-none",
                    title=f"View photo of {display_name}",
                    data_testid="person-gallery-item-conflicted" if context_conflict else None,
                ),
            }
        )

    photo_entries.sort(key=lambda entry: entry["sort_key"])
    photo_gallery_items = [entry["item"] for entry in photo_entries]

    # --- Build "Appears with" section (with shared photo counts) ---
    companion_counts = {}  # other_id -> count of shared photos
    companion_info = {}  # other_id -> {name, crop_url}
    for pid in photo_ids:
        pm = _main_mod.get_photo_metadata(pid)
        if not pm:
            continue
        seen_in_photo = set()
        for face_data in pm.get("faces", []):
            other_fid = face_data.get("face_id", "")
            if other_fid in face_id_strings:
                continue  # skip self
            other_identity = _main_mod.get_identity_for_face(registry, other_fid)
            if not other_identity:
                continue
            other_id = other_identity["identity_id"]
            other_state = other_identity.get("state", "")
            other_name = ensure_utf8_display(other_identity.get("name", ""))
            if other_state != "CONFIRMED" or other_name.startswith("Unidentified"):
                continue
            if other_id == person_id or not scope.identity(other_id):
                continue
            if other_id in seen_in_photo:
                continue
            seen_in_photo.add(other_id)
            companion_counts[other_id] = companion_counts.get(other_id, 0) + 1
            if other_id not in companion_info:
                other_best_face = _main_mod.get_best_face_id(visible_face_entries(other_identity, scope))
                other_crop = (
                    _main_mod.resolve_face_image_url(other_best_face, crop_files)
                    if other_best_face and crop_files
                    else None
                )
                companion_info[other_id] = {"name": other_name, "crop_url": other_crop}

    # Sort by shared photo count (most co-occurring first)
    appears_with = []
    for other_id, count in sorted(companion_counts.items(), key=lambda x: -x[1]):
        info = companion_info[other_id]
        appears_with.append(
            {
                "id": other_id,
                "name": info["name"],
                "crop_url": info["crop_url"],
                "shared_photos": count,
            }
        )

    appears_with_section = None
    if appears_with:
        companion_cards = []
        shown = appears_with[:8]
        for companion in shown:
            crop_el = (
                Img(
                    src=companion["crop_url"],
                    alt=companion["name"],
                    cls="w-16 h-16 sm:w-20 sm:h-20 rounded-lg object-cover cursor-pointer group-hover:ring-2 transition-all duration-300 group-hover:scale-[1.05] group-hover:shadow-lg group-hover:ring-2 group-hover:ring-indigo-400/50 shadow-sm bg-slate-800",
                    onerror="this.style.display='none'",
                )
                if companion["crop_url"]
                else Div(
                    cls="w-16 h-16 sm:w-20 sm:h-20 rounded-lg bg-slate-800/50 border border-slate-700 border-dashed flex items-center justify-center opacity-70 cursor-pointer group-hover:ring-2 group-hover:ring-amber-400 transition-all",
                )
            )
            shared_count = companion.get("shared_photos", 0)
            count_label = Span(f"{shared_count} photos", cls="text-[9px] text-slate-500") if shared_count > 1 else None
            companion_cards.append(
                A(
                    crop_el,
                    Span(
                        companion["name"],
                        cls="text-[10px] sm:text-xs text-slate-400 mt-1.5 text-center truncate w-full",
                        title=companion["name"],
                    ),
                    count_label,
                    href=f"{nav_prefix}/person/{companion['id']}",
                    cls="flex flex-col items-center gap-1 group w-16 sm:w-20 flex-shrink-0",
                    title=f"View {companion['name']} ({shared_count} shared photos)"
                    if shared_count
                    else f"View {companion['name']}",
                )
            )
        if len(appears_with) > 8:
            companion_cards.append(
                Span(f"+{len(appears_with) - 8} more", cls="text-sm sm:text-xs text-slate-500 self-center ml-2")
            )
        appears_with_section = Div(
            H3("Often appears with", cls="text-3xl font-serif tracking-tight text-white mb-6"),
            Div(
                *companion_cards,
                cls="flex overflow-x-auto gap-4 sm:gap-6 items-start pb-2",
                data_testid="appears-with-strip",
            ),
            cls="mt-10 pt-8 border-t border-slate-800",
        )

    # --- Family relationships (from GEDCOM import) ---
    family_section = None
    try:
        # Family edges and global co-occurrence counts have no archive ownership proof.
        rel_graph = _main_mod._load_relationship_graph() if unscoped else {}
        if rel_graph.get("relationships"):
            from rhodesli_ml.graph.relationship_graph import get_relationships_for_person

            rels = get_relationships_for_person(rel_graph, person_id)

            family_items = []
            rel_labels = {
                "parents": "Parents",
                "children": "Children",
                "spouses": "Spouse",
                "siblings": "Siblings",
            }
            for rel_type, label in rel_labels.items():
                rel_ids = rels.get(rel_type, [])
                if not rel_ids:
                    continue
                names = []
                for rid in rel_ids:
                    try:
                        r_ident = registry.get_identity(rid)
                        r_name = ensure_utf8_display(r_ident.get("name", "Unknown"))
                        names.append(
                            A(
                                r_name,
                                href=f"{nav_prefix}/person/{rid}",
                                cls="text-indigo-400 hover:text-indigo-300 underline",
                            )
                        )
                    except KeyError:
                        continue
                if names:
                    separator = []
                    for i, n in enumerate(names):
                        if i > 0:
                            separator.append(Span(", ", cls="text-slate-500"))
                        separator.append(n)
                    family_items.append(
                        Div(
                            Span(f"{label}: ", cls="text-slate-400 text-sm font-medium w-20 inline-block"),
                            *separator,
                            cls="text-sm py-1",
                        )
                    )

            if family_items:
                family_items.append(
                    A(
                        "View in Family Tree →",
                        href=f"{nav_prefix}/tree?person={person_id}",
                        cls="text-sm sm:text-xs text-indigo-400 hover:text-indigo-300 mt-3 inline-block",
                        data_testid="family-tree-link",
                    ),
                )
                family_section = Div(
                    H3("Family", cls="text-3xl font-serif tracking-tight text-white mb-6"),
                    *family_items,
                    cls="mt-10 pt-8 border-t border-slate-800",
                )
    except Exception:
        pass  # Graceful degradation if graph not available

    # --- Closest connections (from social graph) ---
    connections_section = None
    try:
        from rhodesli_ml.graph.social_graph import build_social_graph, get_closest_connections

        closest = []
        if unscoped:
            social = build_social_graph(
                _main_mod._load_relationship_graph(),
                json.loads((_main_mod.data_path / "co_occurrence_graph.json").read_text(encoding="utf-8"))
                if (_main_mod.data_path / "co_occurrence_graph.json").exists()
                else {"edges": []},
            )
            closest = get_closest_connections(social, person_id, n=5)
        if closest:
            conn_items = []
            for conn in closest:
                try:
                    c_ident = registry.get_identity(conn["person_id"])
                    c_name = ensure_utf8_display(c_ident.get("name", "Unknown"))
                except (KeyError, TypeError):
                    continue
                edge_type = conn.get("edge_type", "indirect")
                if edge_type == "spouse_of":
                    badge = Span("Spouse", cls="text-[10px] px-1.5 py-0.5 rounded bg-amber-900/40 text-amber-400 ml-2")
                elif edge_type in ("parent_child", "child_of"):
                    badge = Span("Family", cls="text-[10px] px-1.5 py-0.5 rounded bg-amber-900/40 text-amber-400 ml-2")
                elif edge_type == "sibling_of":
                    badge = Span("Sibling", cls="text-[10px] px-1.5 py-0.5 rounded bg-amber-900/40 text-amber-400 ml-2")
                elif edge_type == "photographed_with":
                    photo_ct = conn.get("photo_count", 0)
                    photo_label = f"{photo_ct} shared photo{'s' if photo_ct != 1 else ''}" if photo_ct else "Photos"
                    badge = Span(
                        photo_label, cls="text-[10px] px-1.5 py-0.5 rounded bg-indigo-900/40 text-indigo-400 ml-2"
                    )
                else:
                    steps = conn.get("path_length", 0)
                    badge = Span(
                        f"{steps} step{'s' if steps != 1 else ''}",
                        cls="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 ml-2",
                    )
                conn_items.append(
                    Div(
                        A(
                            c_name,
                            href=f"{nav_prefix}/person/{conn['person_id']}",
                            cls="text-indigo-400 hover:text-indigo-300 text-sm",
                        ),
                        badge,
                        cls="flex items-center py-1",
                    )
                )
            if conn_items:
                conn_items.append(
                    Div(
                        A(
                            "Find connections →",
                            href=f"{nav_prefix}/connect?person_a={person_id}",
                            cls="text-sm sm:text-xs text-indigo-400 hover:text-indigo-300 mr-4",
                        ),
                        A(
                            "View in Tree →",
                            href=f"{nav_prefix}/tree?person={person_id}",
                            cls="text-sm sm:text-xs text-indigo-400 hover:text-indigo-300",
                        ),
                        cls="mt-2 flex gap-4",
                    )
                )
                connections_section = Div(
                    H3("Connections", cls="text-3xl font-serif tracking-tight text-white mb-6"),
                    *conn_items,
                    cls="mt-10 pt-8 border-t border-slate-800",
                    data_testid="connections-section",
                )
    except Exception:
        pass  # Graceful degradation

    # Keep the form available even if optional approved notes cannot be loaded.
    story_form = None
    if scope.mode == "scoped" and is_confirmed and archive_contributions.story_target(scope, person_id):
        story_form = _story_form(person_id, nav_prefix, _main_mod.DATA_SOURCE)
    annotations_section = None
    try:
        annotations_data = _main_mod._load_annotations() if unscoped or story_form is not None else {}
        approved_anns = [
            ann
            for ann in archive_contributions.visible_rows(annotations_data, target_type="identity", target_id=person_id)
            if ann.get("status") == "approved"
            and (unscoped or (ann.get("type") == "story" and archive_contributions.approved(ann)))
        ]
        if approved_anns:
            type_labels = {
                "bio": "Bio",
                "relationship": "Relationship",
                "story": "Story",
                "name_suggestion": "Name",
                "caption": "Caption",
            }
            # Deduplicate by value
            seen_values = set()
            unique_anns = []
            for ann in sorted(approved_anns, key=lambda a: str(a.get("submitted_at") or "")):
                if ann["value"] not in seen_values:
                    seen_values.add(ann["value"])
                    unique_anns.append(ann)
            ann_items = []
            for ann in unique_anns:
                label = type_labels.get(ann["type"], ann["type"].title())
                ann_items.append(
                    Div(
                        Span(f"{label}", cls="text-sm sm:text-xs text-slate-500 font-medium block mb-0.5"),
                        P(f"\u201c{ann['value']}\u201d", cls="text-slate-300 text-sm italic"),
                        cls="py-2",
                    )
                )
            annotations_section = Div(
                H3("Community Notes", cls="text-3xl font-serif tracking-tight text-white mb-6"),
                *ann_items,
                cls="mt-10 pt-8 border-t border-slate-800",
            )
    except Exception:
        pass

    if story_form is not None:
        annotations_section = Section(
            story_form,
            annotations_section,
            id="annotations",
            tabindex="-1",
            aria_live="polite",
            cls="mt-10 scroll-mt-6 border-t border-slate-800 pt-8 text-slate-200",
        )

    # --- Open Graph meta tags ---
    og_title = f"{display_name} — Rhodesli Heritage Archive"
    photo_count = len(photo_ids)
    collection_count = len(collections)
    if photo_count > 0:
        og_description = f"Appears in {photo_count} {'photo' if photo_count == 1 else 'photos'} across {collection_count} {'collection' if collection_count == 1 else 'collections'}. Help identify more photos of {display_name}."
    else:
        og_description = (
            f"{display_name} in the Rhodesli Heritage Archive. Explore photographs from the Jewish community of Rhodes."
        )

    # PRD-065: the dedicated, unambiguous "Photos of <Name>" share target.
    person_photos_url = f"{_main_mod.SITE_URL}{nav_prefix}/person/{person_id}/photos"

    og_image_url = avatar_url or ""
    if og_image_url and not og_image_url.startswith("http"):
        og_image_url = f"{_main_mod.SITE_URL}{og_image_url}"
    og_page_url = f"{_main_mod.SITE_URL}{nav_prefix}/person/{person_id}"

    # When rendered as the dedicated person-photo gallery, reframe OG/title and
    # point og:url at the /photos path so previews read "Photos of <Name>".
    if photos_share:
        og_title = f"Photos of {display_name} — Rhodesli Heritage Archive"
        og_page_url = person_photos_url
        if photo_count > 0:
            og_description = (
                f"{photo_count} {'photo' if photo_count == 1 else 'photos'} of {display_name} "
                f"in the Rhodesli Heritage Archive. Do you recognize this person?"
            )

    og_image_tags = (Meta(property="og:image", content=og_image_url),) if og_image_url else ()
    twitter_image_tags = (Meta(name="twitter:image", content=og_image_url),) if og_image_url else ()
    og_meta_tags = (
        Meta(property="og:title", content=og_title),
        Meta(property="og:description", content=og_description),
        *og_image_tags,
        Meta(property="og:url", content=og_page_url),
        Meta(property="og:type", content="profile"),
        Meta(property="og:site_name", content="Rhodesli — Heritage Photo Archive"),
        Meta(name="twitter:card", content="summary_large_image" if og_image_url else "summary"),
        Meta(name="twitter:title", content=og_title),
        Meta(name="twitter:description", content=og_description),
        *twitter_image_tags,
        Meta(name="description", content=og_description),
    )

    # --- Navigation ---
    nav_links = _main_mod._public_nav_links(active="people", user=user, community_slug=community_slug)
    workstation_prefix = _main_mod.community_url_prefix(community_slug)
    has_tree_link = (
        bool(_main_mod._load_gedcom_face_links().get(person_id) or identity.get("gedcom_xref"))
        if is_admin and unscoped
        else False
    )

    # --- View toggle (HTMX partial swap for fast switching) ---
    faces_active = view != "photos"
    toggle = Div(
        Button(
            "Faces",
            cls="px-4 py-2 text-sm font-medium rounded-lg transition-colors "
            + ("bg-indigo-600 text-white" if faces_active else "text-slate-400 hover:text-white hover:bg-slate-700/50"),
            hx_get=f"{workstation_prefix}/api/person/{person_id}/gallery?view=faces&sort_by={sort_by}",
            hx_target="#person-gallery-container",
            hx_swap="innerHTML",
            type="button",
        ),
        Button(
            "Photos",
            cls="px-4 py-2 text-sm font-medium rounded-lg transition-colors "
            + (
                "bg-indigo-600 text-white"
                if not faces_active
                else "text-slate-400 hover:text-white hover:bg-slate-700/50"
            ),
            hx_get=f"{workstation_prefix}/api/person/{person_id}/gallery?view=photos&sort_by={sort_by}",
            hx_target="#person-gallery-container",
            hx_swap="innerHTML",
            type="button",
        ),
        cls="flex gap-1 bg-slate-800/50 p-1 rounded-xl",
    )

    sort_select = Select(
        Option("Earliest First \u2191", value="date_asc", selected=(sort_by == "date_asc")),
        Option("Earliest Last \u2193", value="date_desc", selected=(sort_by == "date_desc")),
        Option("Newest Uploads \u2191", value="uploaded_desc", selected=(sort_by == "uploaded_desc")),
        Option("Oldest Uploads \u2193", value="uploaded_asc", selected=(sort_by == "uploaded_asc")),
        cls="bg-slate-800/80 hover:bg-slate-700 border border-slate-600 text-white font-medium text-sm rounded-lg px-4 py-2 cursor-pointer focus:ring-2 focus:ring-indigo-400/50 transition-colors shadow-sm active:scale-95",
        hx_get=f"{workstation_prefix}/api/person/{person_id}/gallery?view={'faces' if faces_active else 'photos'}",
        hx_target="#person-gallery-container",
        hx_swap="innerHTML",
        hx_trigger="change",
        hx_include="this",
        name="sort_by",
        aria_label="Sort gallery",
    )

    # --- Gallery content ---
    gallery_items = face_gallery_items if faces_active else photo_gallery_items
    gallery_count = len(gallery_items)
    gallery_grid_cls = (
        "grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6 gap-3 sm:gap-4"
        if faces_active
        else "columns-2 sm:columns-3 lg:columns-4 gap-4 sm:gap-6 space-y-4 sm:space-y-6"
    )

    if gallery_items:
        gallery_content = Div(*gallery_items, cls=gallery_grid_cls)
    else:
        gallery_content = Div(
            P("No photos available yet.", cls="text-slate-500 text-center py-8"),
        )

    # --- Status badge ---
    if is_state_confirmed:
        badge = Span(
            "Identified",
            cls="text-sm sm:text-xs text-emerald-400 bg-emerald-500/10 px-4 py-3 sm:px-2.5 sm:py-1 rounded-full border border-emerald-500/20 transition-all duration-300 hover:ring-2 hover:ring-indigo-400/50",
            title="This person has been identified",
        )
    else:
        badge = Span(
            "Under Review",
            cls="text-sm sm:text-xs text-amber-400 bg-amber-500/10 px-4 py-3 sm:px-2.5 sm:py-1 rounded-full border border-amber-500/20 cursor-help transition-all duration-300 hover:ring-2 hover:ring-indigo-400/50",
            title="This identity is awaiting admin review",
        )

    # --- Birth year (Gatekeeper: public sees confirmed only, admin sees ML estimates) ---
    # In an archive use only the projected field, never the global JSON fallback.
    if unscoped:
        person_birth_year, _, _ = _main_mod._get_birth_year(person_id, identity, include_unreviewed=False)
    else:
        person_birth_year = identity.get("birth_year")
    birth_year_line = None
    if person_birth_year:
        birth_year_line = f"Born {person_birth_year}"

    # Admin: also check for pending ML suggestion
    ml_suggestion_card = None
    if is_admin and unscoped and not person_birth_year:
        _admin_by, _admin_src, _admin_conf = _main_mod._get_birth_year(person_id, identity, include_unreviewed=True)
        if _admin_by and _admin_src == "ml_inferred":
            estimates = _main_mod._load_birth_year_estimates()
            est = estimates.get(person_id, {})
            est_range = est.get("birth_year_range", [])
            range_str = f"{est_range[0]}\u2013{est_range[1]}" if len(est_range) == 2 else ""
            n_photos = est.get("n_with_age_data", 0)
            conf_label = (_admin_conf or "low").capitalize()
            conf_cls = {
                "High": "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
                "Medium": "text-amber-400 bg-amber-500/10 border-amber-500/20",
                "Low": "text-slate-400 bg-slate-500/10 border-slate-500/20",
            }.get(conf_label, "text-slate-400 bg-slate-500/10 border-slate-500/20")
            ml_suggestion_card = Div(
                Div(
                    Span("\u2728 ", cls="mr-1"),
                    Span("ML Estimate", cls="text-sm sm:text-xs font-semibold text-indigo-300"),
                    cls="mb-2",
                ),
                Div(
                    Span(f"Born c. {_admin_by}", cls="text-white text-sm font-medium"),
                    Span(f" ({range_str})" if range_str else "", cls="text-slate-400 text-sm sm:text-xs"),
                    cls="mb-1",
                ),
                Div(
                    Span(conf_label, cls=f"text-sm sm:text-xs px-2 py-0.5 rounded-full border {conf_cls} mr-2"),
                    Span(
                        f"Based on {n_photos} photo{'s' if n_photos != 1 else ''}",
                        cls="text-sm sm:text-xs text-slate-500",
                    ),
                    cls="mb-3",
                ),
                Div(
                    Button(
                        "Accept",
                        type="button",
                        hx_post=f"{nav_prefix}/api/ml-review/birth-year/{person_id}/accept",
                        hx_target=f"#ml-suggestion-{person_id}",
                        hx_swap="outerHTML",
                        hx_vals=json.dumps({"birth_year": _admin_by}),
                        cls="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white text-sm sm:text-xs rounded",
                    ),
                    Button(
                        "Edit & Accept",
                        type="button",
                        onclick=f"document.getElementById('ml-edit-{person_id}').classList.toggle('hidden')",
                        cls="px-3 py-1 bg-indigo-600 hover:bg-indigo-500 text-white text-sm sm:text-xs rounded",
                    ),
                    Button(
                        "Reject",
                        type="button",
                        hx_post=f"{nav_prefix}/api/ml-review/birth-year/{person_id}/reject",
                        hx_target=f"#ml-suggestion-{person_id}",
                        hx_swap="outerHTML",
                        hx_confirm="Reject this ML birth year estimate?",
                        cls="px-3 py-1 bg-red-600/80 hover:bg-red-500 text-white text-sm sm:text-xs rounded",
                    ),
                    cls="flex gap-2 flex-wrap",
                ),
                # Inline edit form (hidden by default)
                Div(
                    Form(
                        Div(
                            Label("Birth year:", cls="text-sm sm:text-xs text-slate-400"),
                            Input(
                                type="number",
                                name="birth_year",
                                value=str(_admin_by),
                                cls="bg-slate-700 border border-slate-600 rounded px-4 py-3 sm:px-2 sm:py-1 text-sm sm:text-xs text-white w-24",
                            ),
                            cls="flex items-center gap-2",
                        ),
                        Div(
                            Label("Source:", cls="text-sm sm:text-xs text-slate-400"),
                            Input(
                                type="text",
                                name="source_detail",
                                placeholder="e.g. Italian census 1903",
                                cls="bg-slate-700 border border-slate-600 rounded px-4 py-3 sm:px-2 sm:py-1 text-sm sm:text-xs text-white w-48",
                            ),
                            cls="flex items-center gap-2 mt-2",
                        ),
                        Button(
                            "Save",
                            type="submit",
                            cls="mt-2 px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white text-sm sm:text-xs rounded",
                            onclick="event.stopPropagation()",
                        ),
                        hx_post=f"{nav_prefix}/api/ml-review/birth-year/{person_id}/accept",
                        hx_target=f"#ml-suggestion-{person_id}",
                        hx_swap="outerHTML",
                    ),
                    id=f"ml-edit-{person_id}",
                    cls="hidden mt-3 pt-3 border-t border-slate-700/50",
                ),
                id=f"ml-suggestion-{person_id}",
                cls="bg-indigo-500/5 border border-indigo-500/20 rounded-lg p-4 mt-3 mb-3 text-left max-w-sm mx-auto",
                data_testid="ml-suggestion-card",
            )

    # --- Admin: Identity inference suggestion (PRD-059 Phase 4) ---
    identity_suggestion_panel = None
    if is_admin and unscoped:
        try:

            sb = get_supabase_client()
            if sb:
                resp = (
                    sb.table("identity_suggestions")
                    .select("*")
                    .eq("target_identity_id", person_id)
                    .eq("status", "PENDING")
                    .execute()
                )
                if resp.data:
                    suggestion = resp.data[0]
                    identity_suggestion_panel = _build_identity_suggestion_panel(suggestion)
        except Exception:
            pass  # Graceful degradation

    # --- Stats line ---
    stats_parts = []
    if birth_year_line:
        stats_parts.append(birth_year_line)
    if photo_count > 0:
        stats_parts.append(f"Appears in {photo_count} {'photo' if photo_count == 1 else 'photos'}")
    if collection_count > 0:
        stats_parts.append(f"{collection_count} {'collection' if collection_count == 1 else 'collections'}")
    stats_line = " · ".join(stats_parts) if stats_parts else None

    # --- Life details section (show even when empty, with contribution prompts) ---
    life_detail_items = []
    death_year = identity.get("death_year")
    birth_place = identity.get("birth_place")
    death_place = identity.get("death_place")
    maiden_name = identity.get("maiden_name")

    def _life_detail_row(label, value, prompt_text):
        if value:
            return Div(
                Span(f"{label}: ", cls="text-slate-500 text-sm w-20 inline-block"),
                Span(str(value), cls="text-slate-300 text-sm"),
                cls="py-0.5",
            )
        elif is_admin:
            # UX-089: Only show "Unknown" fields to admin (for data entry).
            # Public visitors see a clean page without empty fields.
            return Div(
                Span(f"{label}: ", cls="text-slate-500 text-sm w-20 inline-block"),
                Span("Unknown", cls="text-slate-600 text-sm italic"),
                cls="py-0.5",
            )
        else:
            return None

    # Only show life details section if person is identified or under active review
    if is_confirmed or identity.get("state") in ("PROPOSED", "INBOX"):
        if not person_birth_year:
            life_detail_items.append(_life_detail_row("Born", None, "Can you help?"))
        if not death_year:
            life_detail_items.append(_life_detail_row("Died", None, "Can you help?"))
        if birth_place or not is_confirmed:
            life_detail_items.append(_life_detail_row("From", birth_place, "Can you help?"))
        elif not birth_place:
            life_detail_items.append(_life_detail_row("From", None, "Can you help?"))
        if death_place:
            life_detail_items.append(_life_detail_row("Resting", death_place, ""))
        if maiden_name:
            life_detail_items.append(
                Div(
                    Span("Maiden: ", cls="text-slate-500 text-sm w-20 inline-block"),
                    Span(maiden_name, cls="text-slate-300 text-sm"),
                    cls="py-0.5",
                )
            )

    # Only show section if there are empty fields to prompt about (or filled fields to display)
    life_details_section = None
    if life_detail_items:
        life_details_section = Div(
            *life_detail_items,
            cls="text-center mb-4",
            data_testid="life-details",
        )

    # --- "Can you help?" CTA for confirmed persons with unknown fields ---
    can_you_help_cta = None
    if is_confirmed and not is_admin and (unscoped or story_form is not None):
        unknown_fields = []
        if not person_birth_year:
            unknown_fields.append("when they were born")
        if not death_year:
            unknown_fields.append("when they passed away")
        if not birth_place:
            unknown_fields.append("where they were from")
        if unknown_fields:
            can_you_help_cta = Div(
                P(
                    f"Do you know {', '.join(unknown_fields[:-1]) + ' or ' + unknown_fields[-1] if len(unknown_fields) > 1 else unknown_fields[0]}?",
                    cls="text-slate-200 text-sm mb-1",
                ),
                P(
                    f"Help us complete {display_name}'s record.",
                    cls="text-slate-400 text-sm sm:text-xs mb-3",
                ),
                A(
                    "Share what you know",
                    href="#annotations",
                    cls="inline-block px-4 py-2 text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-500 rounded-lg transition-colors",
                ),
                cls="text-center mb-5 bg-indigo-500/10 border border-indigo-500/30 rounded-xl px-5 py-4 max-w-md mx-auto",
                data_testid="can-you-help-cta",
            )

    # --- Page style ---
    page_style = Style("""
        html, body { margin: 0; }
        body { background-color: #0f172a; }
    """)

    # --- Lightbox JS and Dialog ---
    lightbox_js = Script("""
        window.openLightbox = function(href, src) {
            const d = document.getElementById('lightbox-dialog');
            d.querySelector('img').src = src;
            d.querySelector('a').href = href;
            d.classList.remove('hidden');
            d.showModal();
        };
        window.closeLightbox = function() {
            const d = document.getElementById('lightbox-dialog');
            d.classList.add('hidden');
            d.close();
            d.querySelector('img').src = '';
        };
    """)
    lightbox_dialog = Dialog(
        Div(
            Button(
                "✕",
                onclick="window.closeLightbox()",
                cls="absolute top-4 right-4 text-white hover:text-amber-400 bg-black/50 hover:bg-black/80 rounded-full w-10 h-10 flex items-center justify-center transition-colors text-xl font-bold z-50 focus:outline-none",
                type="button",
                aria_label="Close lightbox",
            ),
            Img(
                src="",
                alt="Enlarged photo view",
                cls="max-w-full max-h-[85vh] object-contain mx-auto rounded-lg shadow-2xl",
            ),
            Div(
                A(
                    "View Photo Details \u2192",
                    href="#",
                    cls="inline-block mt-4 px-6 py-2 bg-indigo-600 hover:bg-indigo-500 text-white font-medium rounded-lg transition-colors active:scale-95",
                ),
                cls="text-center",
            ),
            cls="relative p-2 md:p-6",
        ),
        id="lightbox-dialog",
        cls="hidden backdrop:bg-slate-950/90 backdrop:backdrop-blur-sm bg-transparent border-0 fixed inset-0 m-auto max-w-5xl w-full p-4 outline-none",
        onclick="if(event.target === this) window.closeLightbox()",
    )

    # --- Share button ---
    share_btn = Button(
        NotStr(
            '<svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 mr-1.5 inline" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M8.684 13.342C8.886 12.938 9 12.482 9 12c0-.482-.114-.938-.316-1.342m0 2.684a3 3 0 110-2.684m0 2.684l6.632 3.316m-6.632-6l6.632-3.316m0 0a3 3 0 105.367-2.684 3 3 0 00-5.367 2.684zm0 9.316a3 3 0 105.368 2.684 3 3 0 00-5.368-2.684z"/></svg>'
        ),
        "Share",
        cls="px-4 py-2 min-h-[44px] min-w-[44px] bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-lg transition-colors inline-flex items-center justify-center active:scale-95",
        type="button",
        data_action="share-photo",
        # PRD-065: share the unambiguous "Photos of <Name>" gallery link.
        data_share_url=person_photos_url,
        data_share_title=f"Photos of {display_name} — Jews of Rhodes Heritage Archive",
        data_share_text=f"Do you recognize {display_name}? See their photos in our heritage archive and help identify more.",
    )

    return (
        Title(og_title),
        *og_meta_tags,
        page_style,
        lightbox_js,
        lightbox_dialog,
        Main(
            # Top navigation bar
            Nav(
                Div(
                    A(
                        Span("Rhodesli", cls="text-xl font-bold text-white"),
                        href=f"{nav_prefix}/",
                        cls="hover:opacity-90",
                    ),
                    Div(
                        *nav_links,
                        A(
                            "Explore More Photos",
                            href=f"{nav_prefix}/photos",
                            cls="text-indigo-400 hover:text-indigo-300 text-sm font-medium transition-colors ml-4",
                        ),
                        cls="hidden sm:flex items-center gap-6",
                    ),
                    cls="max-w-5xl mx-auto px-6 flex items-center justify-between h-16",
                ),
                cls="bg-slate-900/80 backdrop-blur-md border-b border-slate-800 sticky top-0 z-50",
            ),
            _main_mod._admin_bar(user, community_slug=community_slug),
            # Hero section
            Section(
                Div(
                    # Avatar
                    Div(
                        Img(
                            src=avatar_url,
                            alt=display_name,
                            cls="w-32 h-32 rounded-2xl object-cover border-4 border-emerald-500/30 shadow-lg shadow-emerald-500/10",
                            onerror="this.style.display='none'",
                        )
                        if avatar_url
                        else Div(
                            Span(
                                display_name[0].upper() if display_name else "?",
                                cls="text-4xl font-serif text-slate-400",
                            ),
                            cls="w-32 h-32 rounded-2xl bg-slate-800 border-4 border-slate-700 flex items-center justify-center",
                        ),
                        cls="flex justify-center mb-6",
                    ),
                    # Name + badge
                    Div(
                        H1(
                            display_name,
                            cls="text-2xl sm:text-3xl md:text-4xl font-serif font-bold text-white mb-3 tracking-tight break-words",
                        ),
                        Div(badge, cls="flex justify-center mb-2"),
                        _name_provenance_line(person_id, is_admin) if unscoped else None,
                        cls="text-center mb-3",
                    ),
                    # Contextual explanation for unidentified persons (Gap 1, Session 83a-cont)
                    Div(
                        P(
                            "This person hasn't been identified yet — the AI detected a face but doesn't know who they are. Can you help?",
                            cls="text-amber-300/80 text-sm",
                        ),
                        A(
                            "Help identify this person",
                            href=f"{nav_prefix}/identify/{person_id}",
                            cls="inline-block mt-2 text-indigo-400 hover:text-indigo-300 text-sm font-medium",
                        ),
                        cls="text-center mb-4 bg-amber-500/5 border border-amber-500/20 rounded-lg px-4 py-3 max-w-lg mx-auto",
                        data_testid="unidentified-explanation",
                    )
                    if not is_confirmed
                    else None,
                    # Stats line
                    P(stats_line, cls="text-slate-400 text-sm text-center mb-4 tabular-nums") if stats_line else None,
                    # Life details (birth/death/place with prompts for unknowns)
                    life_details_section,
                    # "Can you help?" CTA for confirmed persons with unknown fields
                    can_you_help_cta,
                    # Admin: ML birth year suggestion card (Gatekeeper pattern)
                    ml_suggestion_card,
                    # Admin: Identity inference suggestion (PRD-059 Phase 4)
                    identity_suggestion_panel,
                    # Admin: inline metadata editing
                    Div(
                        Form(
                            Div(
                                Div(
                                    Label("Birth year:", cls="text-sm sm:text-xs text-slate-500"),
                                    Input(
                                        type="number",
                                        name="birth_year",
                                        value=str(person_birth_year) if person_birth_year else "",
                                        placeholder="e.g. 1905",
                                        cls="bg-slate-800 border border-slate-600 rounded px-2 py-0.5 text-sm sm:text-xs text-white w-24",
                                    ),
                                    cls="flex items-center gap-1",
                                ),
                                Div(
                                    Label("Death year:", cls="text-sm sm:text-xs text-slate-500"),
                                    Input(
                                        type="number",
                                        name="death_year",
                                        value=str(identity.get("death_year", "")) if identity.get("death_year") else "",
                                        placeholder="e.g. 1985",
                                        cls="bg-slate-800 border border-slate-600 rounded px-2 py-0.5 text-sm sm:text-xs text-white w-24",
                                    ),
                                    cls="flex items-center gap-1",
                                ),
                                cls="flex flex-wrap gap-3 mb-1",
                            ),
                            Div(
                                Div(
                                    Label("Birth place:", cls="text-sm sm:text-xs text-slate-500"),
                                    Input(
                                        type="text",
                                        name="birth_place",
                                        value=identity.get("birth_place", ""),
                                        placeholder="e.g. Rhodes, Greece",
                                        list="places-list",
                                        cls="bg-slate-800 border border-slate-600 rounded px-2 py-0.5 text-sm sm:text-xs text-white w-40",
                                    ),
                                    cls="flex items-center gap-1",
                                ),
                                Div(
                                    Label("Death place:", cls="text-sm sm:text-xs text-slate-500"),
                                    Input(
                                        type="text",
                                        name="death_place",
                                        value=identity.get("death_place", ""),
                                        placeholder="e.g. New York, NY",
                                        list="places-list",
                                        cls="bg-slate-800 border border-slate-600 rounded px-2 py-0.5 text-sm sm:text-xs text-white w-40",
                                    ),
                                    cls="flex items-center gap-1",
                                ),
                                cls="flex flex-wrap gap-3 mb-1",
                            ),
                            Div(
                                Label("Maiden name:", cls="text-sm sm:text-xs text-slate-500"),
                                Input(
                                    type="text",
                                    name="maiden_name",
                                    value=identity.get("maiden_name", ""),
                                    cls="bg-slate-800 border border-slate-600 rounded px-2 py-0.5 text-sm sm:text-xs text-white w-40",
                                ),
                                cls="flex items-center gap-1 mb-2",
                            ),
                            Button(
                                "Save Metadata",
                                type="submit",
                                cls="px-3 py-1 bg-indigo-600 hover:bg-indigo-500 text-white text-sm sm:text-xs rounded",
                                onclick="event.stopPropagation()",
                            ),
                            Div(id=f"metadata-status-{person_id}", cls="inline ml-2"),
                            hx_post=f"{nav_prefix}/api/identity/{person_id}/metadata",
                            hx_target=f"#metadata-status-{person_id}",
                            hx_swap="innerHTML",
                        ),
                        _main_mod._place_datalist(),
                        cls="mt-3 mb-4 bg-slate-800/50 rounded-lg p-3 border border-slate-700/50 text-left",
                        data_testid="person-metadata-edit",
                    )
                    if is_admin and is_state_confirmed
                    else None,
                    # Action buttons
                    Div(
                        share_btn,
                        cls="flex justify-center gap-3 mb-4",
                    ),
                    # UX-039: Admin controls — inline rename, state actions, merge search
                    Div(
                        # State badge + nav links
                        Div(
                            Span(
                                state,
                                cls="text-sm sm:text-xs px-2 py-0.5 rounded-full font-medium cursor-help "
                                + (
                                    "bg-emerald-500/20 text-emerald-400"
                                    if state == "CONFIRMED"
                                    else "bg-amber-500/20 text-amber-400"
                                    if state in ("INBOX", "PROPOSED")
                                    else "bg-slate-500/20 text-slate-400"
                                ),
                                title=f"This identity is {state.lower()}",
                            ),
                            A(
                                "Edit in Admin",
                                href=f"{workstation_prefix}/?section={_section_for_state(state)}&view=focus&current={person_id}",
                                cls="text-sm sm:text-xs text-indigo-400 hover:text-white",
                                data_testid="edit-in-admin-link",
                            )
                            if unscoped
                            else None,
                            Button(
                                "Find Similar",
                                hx_get=f"{nav_prefix}/api/identity/{person_id}/neighbors?container_id={similar_container_id}",
                                hx_target=f"#{similar_container_id}",
                                hx_swap="innerHTML",
                                hx_disabled_elt="this",
                                cls="text-sm sm:text-xs px-2.5 py-2 rounded-full bg-indigo-500/15 text-indigo-300 hover:bg-indigo-500/25 hover:text-white transition-colors disabled:opacity-50",
                                type="button",
                                **{"_": "on click put 'Searching...' into me"},
                            )
                            if unscoped
                            else None,
                            A(
                                "Tree Linked" if has_tree_link else "Needs Tree Link",
                                href="#gedcom",
                                cls=(
                                    "text-sm sm:text-xs px-2.5 py-2 rounded-full bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25 hover:text-white transition-colors"
                                    if has_tree_link
                                    else "text-sm sm:text-xs px-2.5 py-2 rounded-full bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 hover:text-white transition-colors"
                                ),
                                data_testid="jump-to-gedcom-link",
                            )
                            if is_confirmed and unscoped
                            else None,
                            A(
                                f"Review Proposals ({len(target_proposals)})",
                                href=f"{nav_prefix}/admin/upload-review#identity-group-{person_id}",
                                cls="text-sm sm:text-xs px-2.5 py-2 rounded-full bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 hover:text-white transition-colors",
                                data_testid="review-proposals-link",
                            )
                            if target_proposals
                            else None,
                            cls="flex items-center justify-center gap-3 mb-3",
                        ),
                        # Inline rename
                        Form(
                            Input(
                                name="name",
                                value=display_name,
                                placeholder="Enter name...",
                                cls="bg-slate-700 border border-slate-600 rounded px-4 py-3 sm:px-2 sm:py-1 text-sm text-white w-48 focus:ring-2 focus:ring-indigo-400 focus:outline-none",
                            ),
                            Button(
                                "Rename",
                                type="submit",
                                cls="px-4 py-3 sm:px-2 sm:py-1 text-sm sm:text-xs bg-indigo-600 hover:bg-indigo-500 text-white rounded disabled:opacity-50 active:scale-95 transition-transform",
                                **{"_": "on click put 'Saving...' into me"},
                            ),
                            Span(id=f"rename-status-{person_id}", cls="text-sm sm:text-xs text-emerald-400 ml-1"),
                            hx_post=f"{nav_prefix}/api/identity/{person_id}/rename",
                            hx_target=f"#rename-status-{person_id}",
                            hx_swap="innerHTML",
                            cls="flex items-center justify-center gap-2 mb-3",
                            data_testid="inline-rename-form",
                        ),
                        # State actions (confirm/skip/reject) — only for unresolved states
                        # FB-017: Use from_person_page=true so handler returns status, not full card
                        # FB-016/FB-024: Loading indicators via hx_disabled_elt
                        Div(
                            # Session 138 FB-006: Confirm enabled for all (including unidentified)
                            Button(
                                "\u2713 Confirm",
                                cls="px-5 py-4 sm:px-3 sm:py-1.5 text-sm sm:text-xs font-bold bg-emerald-600 text-white rounded hover:bg-emerald-700 disabled:opacity-50",
                                hx_post=f"{nav_prefix}/{'inbox/' + person_id + '/confirm' if state == 'INBOX' else 'confirm/' + person_id}?from_person_page=true",
                                hx_target="#person-admin-actions",
                                hx_swap="outerHTML",
                                hx_disabled_elt="this",
                                type="button",
                                **{"_": "on click put 'Confirming...' into me"},
                            )
                            if state in ("INBOX", "PROPOSED", "SKIPPED")
                            else None,
                            Button(
                                "\u23f8 Skip",
                                cls="px-5 py-4 sm:px-3 sm:py-1.5 text-sm sm:text-xs font-bold bg-amber-500 text-white rounded hover:bg-amber-600 disabled:opacity-50",
                                hx_post=f"{nav_prefix}/identity/{person_id}/skip?from_person_page=true",
                                hx_target="#person-admin-actions",
                                hx_swap="outerHTML",
                                hx_disabled_elt="this",
                                type="button",
                                **{"_": "on click put 'Skipping...' into me"},
                            )
                            if state in ("INBOX", "PROPOSED")
                            else None,
                            Button(
                                "\u2717 Reject",
                                cls="px-5 py-4 sm:px-3 sm:py-1.5 text-sm sm:text-xs font-bold border border-red-500 text-red-500 rounded hover:bg-red-500/20 disabled:opacity-50",
                                hx_post=f"{nav_prefix}/{'inbox/' + person_id + '/reject' if state == 'INBOX' else 'reject/' + person_id}?from_person_page=true",
                                hx_target="#person-admin-actions",
                                hx_swap="outerHTML",
                                hx_disabled_elt="this",
                                type="button",
                                **{"_": "on click put 'Rejecting...' into me"},
                            )
                            if state in ("INBOX", "PROPOSED", "SKIPPED")
                            else None,
                            # Session 153: Restore button for SKIPPED identities so
                            # an accidental skip can be reversed directly from the
                            # person page (amber accent mirrors the SKIPPED pill).
                            Button(
                                "\u21a9 Restore (was skipped)",
                                cls="px-5 py-4 sm:px-3 sm:py-1.5 text-sm sm:text-xs font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 rounded hover:bg-amber-500/30 disabled:opacity-50",
                                hx_post=f"{nav_prefix}/api/identity/{person_id}/restore?from_person_page=true",
                                hx_target="#person-admin-actions",
                                hx_swap="outerHTML",
                                hx_confirm="Restore this person to inbox? They will appear in review queues again.",
                                hx_disabled_elt="this",
                                type="button",
                                data_testid="person-restore-skipped",
                                **{"_": "on click put 'Restoring...' into me"},
                            )
                            if state == "SKIPPED"
                            else None,
                            id="person-admin-actions",
                            cls="flex items-center justify-center gap-2 mb-3",
                            data_testid="person-state-actions",
                        )
                        if unscoped and state in ("INBOX", "PROPOSED", "SKIPPED")
                        # Restore button for REJECTED/CONTESTED identities
                        else (
                            Div(
                                Span(
                                    "\u2717 REJECTED" if state == "REJECTED" else "\u26a0 CONTESTED",
                                    cls="text-sm sm:text-xs px-2 py-0.5 rounded-full font-medium "
                                    + (
                                        "bg-red-500/20 text-red-400"
                                        if state == "REJECTED"
                                        else "bg-amber-500/20 text-amber-400"
                                    ),
                                ),
                                Button(
                                    "\u21a9 Restore to Inbox",
                                    hx_post=f"{nav_prefix}/api/identity/{person_id}/restore?from_person_page=true",
                                    hx_target="#person-admin-actions",
                                    hx_swap="outerHTML",
                                    hx_confirm="Restore this person to inbox for re-review?",
                                    hx_disabled_elt="this",
                                    cls="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded disabled:opacity-50",
                                    type="button",
                                    **{"_": "on click put 'Restoring...' into me"},
                                ),
                                id="person-admin-actions",
                                cls="flex items-center justify-center gap-2 mb-3",
                                data_testid="person-state-actions",
                            )
                            if unscoped and state in ("REJECTED", "CONTESTED") and is_admin
                            else None
                        ),
                        # Merge search (with confirmation gate for CONFIRMED persons)
                        Div(
                            Input(
                                name="q",
                                placeholder="Search to merge...",
                                autocomplete="off",
                                hx_get=f"{nav_prefix}/api/identity/{person_id}/search-merge",
                                hx_trigger="keyup changed delay:300ms",
                                hx_target=f"#merge-search-results-{person_id}",
                                cls="bg-slate-700 border border-slate-600 rounded px-4 py-3 sm:px-2 sm:py-1 text-sm text-white w-48 focus:ring-2 focus:ring-indigo-400 focus:outline-none",
                            ),
                            # Confirmation warning for confirmed persons (hidden until merge attempt)
                            Div(
                                Div(
                                    Span(
                                        "\u26a0",
                                        cls="text-amber-400 mr-2",
                                    ),
                                    Span(
                                        "This person is confirmed. Are you sure you want to merge?",
                                        cls="text-amber-300 text-sm sm:text-xs",
                                    ),
                                    cls="flex items-center mb-2",
                                ),
                                Button(
                                    "Yes, merge anyway",
                                    type="button",
                                    cls="px-3 py-1 text-sm sm:text-xs font-bold bg-amber-600 text-white rounded hover:bg-amber-500 mr-2",
                                    data_testid="confirm-merge-btn",
                                    **{
                                        "_": "on click "
                                        "set el to my.closest('.merge-confirm-gate') "
                                        "then set btn to el's @data-pending-btn "
                                        "then if btn exists "
                                        "set target to document.querySelector('[data-merge-id=\"' + btn + '\"]') "
                                        "then if target exists trigger confirmed-merge on target "
                                        "end "
                                        "then add .hidden to el"
                                    },
                                ),
                                Button(
                                    "Cancel",
                                    type="button",
                                    cls="px-3 py-1 text-sm sm:text-xs text-slate-400 hover:text-white rounded border border-slate-600",
                                    **{"_": "on click add .hidden to my.closest('.merge-confirm-gate')"},
                                ),
                                cls="merge-confirm-gate hidden bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2 mb-2",
                                id=f"merge-confirm-gate-{person_id}",
                                data_testid="merge-confirm-gate",
                            )
                            if is_state_confirmed
                            else None,
                            Div(id=f"merge-search-results-{person_id}"),
                            # Hyperscript: intercept merge clicks for confirmed persons
                            Script(f"""
                                document.addEventListener('click', function(e) {{
                                    var btn = e.target.closest('[hx-post*="/merge/"]');
                                    if (!btn) return;
                                    var container = document.getElementById('merge-search-results-{person_id}');
                                    if (!container || !container.contains(btn)) return;
                                    var gate = document.getElementById('merge-confirm-gate-{person_id}');
                                    if (!gate) return;
                                    if (btn.hasAttribute('data-merge-confirmed')) return;
                                    e.preventDefault();
                                    e.stopPropagation();
                                    e.stopImmediatePropagation();
                                    var mergeId = 'merge-' + Date.now();
                                    btn.setAttribute('data-merge-id', mergeId);
                                    gate.setAttribute('data-pending-btn', mergeId);
                                    gate.classList.remove('hidden');
                                    var confirmBtn = gate.querySelector('[data-testid="confirm-merge-btn"]');
                                    if (confirmBtn) {{
                                        confirmBtn.onclick = function() {{
                                            gate.classList.add('hidden');
                                            btn.setAttribute('data-merge-confirmed', 'true');
                                            btn.click();
                                        }};
                                    }}
                                }}, true);
                            """)
                            if is_state_confirmed
                            else None,
                            cls="flex flex-col items-center gap-1 mb-3",
                            data_testid="merge-search",
                        )
                        if unscoped
                        else None,
                        cls="bg-slate-800/50 rounded-lg p-4 border border-indigo-500/20 mb-4",
                        data_testid="admin-controls",
                    )
                    if is_admin
                    else None,
                    Div(id=similar_container_id, cls="mb-6", data_testid="person-similar-container")
                    if is_admin and unscoped
                    else None,
                    # Cross-feature action bar
                    Div(
                        A(
                            "Timeline",
                            href=f"{nav_prefix}/timeline?person={person_id}",
                            cls="px-3 py-2 min-h-[44px] inline-flex items-center text-sm rounded-full bg-slate-800/60 text-slate-300 hover:text-white border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                        ),
                        A(
                            "Map",
                            href=f"{nav_prefix}/map?person={person_id}",
                            cls="px-3 py-2 min-h-[44px] inline-flex items-center text-sm rounded-full bg-slate-800/60 text-slate-300 hover:text-white border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                            data_testid="person-map-link",
                        )
                        if unscoped
                        else None,
                        A(
                            "Family Tree",
                            href=f"{nav_prefix}/tree?person={person_id}",
                            cls="px-3 py-2 min-h-[44px] inline-flex items-center text-sm rounded-full bg-slate-800/60 text-slate-300 hover:text-white border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                        )
                        if unscoped
                        else None,
                        A(
                            "Connections",
                            href=f"{nav_prefix}/connect?person_a={person_id}",
                            cls="px-3 py-2 min-h-[44px] inline-flex items-center text-sm rounded-full bg-slate-800/60 text-slate-300 hover:text-white border border-slate-700/50 hover:border-indigo-500/50 transition-colors",
                        )
                        if unscoped
                        else None,
                        A(
                            "Compare with a photo",
                            href=f"{nav_prefix}/compare?person_id={person_id}",
                            cls="px-3 py-2 min-h-[44px] inline-flex items-center text-sm rounded-full bg-amber-500/10 text-amber-300 hover:text-white border border-amber-500/30 hover:border-amber-500/50 transition-colors",
                            data_testid="compare-cta",
                        )
                        if unscoped
                        else None,
                        A(
                            "Share a story",
                            href="#annotations",
                            cls="inline-flex items-center min-h-[44px] px-3 text-sm text-indigo-300 hover:text-white",
                        )
                        if story_form is not None and can_you_help_cta is None
                        else None,
                        cls="flex flex-wrap justify-center gap-2 mb-8",
                        data_testid="person-action-bar",
                    ),
                    cls="max-w-3xl mx-auto pt-12 pb-8 px-6",
                ),
                cls="border-b border-slate-800",
            ),
            # Gallery section
            Section(
                Div(
                    # Toggle + sort + gallery (HTMX partial swap target)
                    Div(
                        # Section header with toggle
                        Div(
                            H2(
                                f"{'Faces' if faces_active else 'Photos'} of {display_name}",
                                cls="text-xl font-serif font-semibold text-white",
                                id="gallery-heading",
                            ),
                            Div(
                                toggle,
                                Div(
                                    Span("Sort:", cls="text-sm sm:text-xs text-slate-500 mr-2"),
                                    sort_select,
                                    cls="flex items-center ml-3",
                                ),
                                Span(
                                    f"{gallery_count} {'face' if gallery_count == 1 else 'faces'}"
                                    if faces_active
                                    else f"{gallery_count} {'photo' if gallery_count == 1 else 'photos'}",
                                    cls="text-sm sm:text-xs text-slate-500 ml-3 self-center",
                                ),
                                cls="flex flex-wrap items-center",
                            ),
                            cls="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6",
                        ),
                        gallery_content,
                        id="person-gallery-container",
                    ),
                    # Family relationships (from GEDCOM)
                    family_section if family_section else None,
                    # GEDCOM link management (admin only, AD-160)
                    _main_mod._person_gedcom_link_section(person_id, display_name, is_admin)
                    if is_admin and is_state_confirmed and unscoped
                    else None,
                    # Closest connections (social graph)
                    connections_section if connections_section else None,
                    # Appears with section
                    appears_with_section if appears_with_section else None,
                    # Approved community annotations
                    annotations_section if annotations_section else None,
                    # Life events (PRD-011)
                    _life_events_section(person_id, nav_prefix=nav_prefix),
                    # Comments section
                    _person_comments_section(person_id, is_admin, nav_prefix) if unscoped else None,
                    cls="max-w-5xl mx-auto px-6 py-10",
                ),
            ),
            # CTA section
            Section(
                Div(
                    H3(
                        f"Do you have more photos of {display_name}?",
                        cls="text-xl sm:text-lg font-serif text-white mb-2",
                    ),
                    P(
                        "Upload your family photos to help us build a more complete picture.",
                        cls="text-slate-400 text-sm mb-4",
                    ),
                    Div(
                        A(
                            "Upload Photos",
                            href=f"{workstation_prefix}/?section=upload",
                            cls="inline-block px-5 py-2.5 bg-amber-600 hover:bg-amber-500 text-white text-sm font-medium rounded-lg transition-colors",
                        ),
                        A(
                            "Help Identify",
                            href=f"{nav_prefix}/identify/{person_id}",
                            cls="inline-block px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium rounded-lg transition-colors",
                        )
                        if not is_confirmed
                        else None,
                        cls="flex flex-wrap justify-center gap-3",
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
                    Div(
                        A(
                            "Photos",
                            href=f"{nav_prefix}/photos",
                            cls="text-sm sm:text-xs text-slate-500 hover:text-slate-300",
                        ),
                        Span("·", cls="text-slate-700"),
                        A(
                            "People",
                            href=f"{nav_prefix}/people",
                            cls="text-sm sm:text-xs text-slate-500 hover:text-slate-300",
                        ),
                        cls="flex items-center gap-2 mt-2",
                    ),
                    cls="max-w-5xl mx-auto px-6 flex flex-col items-center",
                ),
                cls="py-8 border-t border-slate-800",
            ),
            # Share JS (standalone page uses reusable _share_script)
            _main_mod._share_script(),
            Script("""
                document.addEventListener('click', function(e) {
                    var toggleBtn = e.target.closest('[data-action="toggle-date-correction"]');
                    if (toggleBtn) {
                        var photoId = toggleBtn.getAttribute('data-photo-id') || toggleBtn.closest('[data-photo-id]')?.getAttribute('data-photo-id');
                        if (!photoId) {
                            var form = document.querySelector('[id^="date-correction-form-"]');
                            if (form) form.classList.toggle('hidden');
                            return;
                        }
                        var formId = 'date-correction-form-' + photoId.substring(0, 8);
                        var form = document.getElementById(formId);
                        if (form) form.classList.toggle('hidden');
                        return;
                    }
                });
            """),
            _main_mod.compare_modal(),
            _main_mod.confirm_modal(),
            _main_mod.login_modal(),
            _main_mod.toast_container(),
            cls="min-h-screen bg-slate-900",
        ),
    )


@rt("/person/{person_id}")
def get(person_id: str, view: str = "faces", sort_by: str = "date_asc", sess=None, request=None):
    """
    Public shareable person page showing all photos of a specific person.

    No authentication required — anyone can view.

    Query params:
    - view: "faces" (default) or "photos" — gallery view mode
    - sort_by: date_asc (default), date_desc, uploaded_desc, uploaded_asc
    """
    _main_mod.touch_user_activity()  # SWR bot guard (egress reduction)
    user = get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    user_is_admin = (user.is_admin if user else False) if _main_mod.is_auth_enabled() else True
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"

    # FB-063: If no explicit community prefix was used, auto-detect the person's
    # primary community and redirect so all links on the page get the right prefix.
    community_explicit = getattr(request.state, "community_explicit", False) if request else False
    from app.archive_scope import scope_for

    if not community_explicit and user_is_admin and scope_for(request).mode == "open":
        detected_slug = _detect_person_community(person_id)
        if detected_slug and detected_slug != "rhodes":
            from starlette.responses import RedirectResponse

            qs = request.url.query
            redirect_url = f"/c/{detected_slug}/person/{person_id}"
            if qs:
                redirect_url += f"?{qs}"
            return RedirectResponse(redirect_url, status_code=302)

    return public_person_page(
        person_id, view=view, sort_by=sort_by, user=user, is_admin=user_is_admin, community_slug=community_slug
    )


@rt("/person/{person_id}/photos")
def get(person_id: str, sort_by: str = "date_asc", sess=None, request=None):
    """
    Dedicated shareable person-photo gallery — the "Photos of <Name>" link
    surfaced by the person page Share button (PRD-065, FB-004).

    Renders the same gallery + in-set viewer as the person page (view=photos)
    but with photo-centric OG/title framing so a shared link is unambiguous.
    No authentication required.
    """
    _main_mod.touch_user_activity()  # SWR bot guard (egress reduction)
    user = get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    user_is_admin = (user.is_admin if user else False) if _main_mod.is_auth_enabled() else True
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"

    # FB-063: auto-detect the person's primary community when no explicit prefix
    # was used, so all on-page links get the right prefix (mirrors /person/{id}).
    community_explicit = getattr(request.state, "community_explicit", False) if request else False
    from app.archive_scope import scope_for

    if not community_explicit and user_is_admin and scope_for(request).mode == "open":
        detected_slug = _detect_person_community(person_id)
        if detected_slug and detected_slug != "rhodes":
            from starlette.responses import RedirectResponse

            qs = request.url.query
            redirect_url = f"/c/{detected_slug}/person/{person_id}/photos"
            if qs:
                redirect_url += f"?{qs}"
            return RedirectResponse(redirect_url, status_code=302)

    return public_person_page(
        person_id,
        view="photos",
        sort_by=sort_by,
        user=user,
        is_admin=user_is_admin,
        community_slug=community_slug,
        photos_share=True,
    )


# --- Person Gallery HTMX Partial (Phase 5: fast toggle) ---


@rt("/api/person/{person_id}/gallery")
def get(person_id: str, view: str = "faces", sort_by: str = "date_asc", sess=None, request=None):
    """Return gallery toggle + grid as HTMX partial for fast Faces/Photos switching."""
    user = get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    is_admin = (user.is_admin if user else False) if _main_mod.is_auth_enabled() else True
    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    registry = _main_mod.load_registry()
    try:
        identity = registry.get_identity(person_id)
    except KeyError:
        return Response("Not found", status_code=404)

    from app.archive_scope import scope_for
    from app.browse_routes import visible_face_entries, visible_photo_for_face

    scope = scope_for(request)
    display_name = ensure_utf8_display(identity.get("name", ""))
    all_face_ids = visible_face_entries(identity, scope)
    crop_files = _main_mod.get_crop_files()

    face_id_strings = set()
    for f in all_face_ids:
        face_id_strings.add(f if isinstance(f, str) else f.get("face_id", ""))

    # Build photo IDs from face-to-photo mapping
    photo_ids = []
    seen_photos = set()
    for fid in face_id_strings:
        pid = visible_photo_for_face(fid, scope)
        if pid and pid not in seen_photos:
            photo_ids.append(pid)
            seen_photos.add(pid)

    date_labels = _main_mod._display_date_labels(scope)

    def _is_unresolved_face(face_id: str) -> bool:
        if not scope.face(face_id):
            return False
        ident = _main_mod.get_identity_for_face(registry, face_id)
        ident_state = ident.get("state", "INBOX") if ident else None
        ident_name = ident.get("name", "Unidentified") if ident else "Unidentified"
        return not (ident_state == "CONFIRMED" and not ident_name.startswith("Unidentified"))


    def _parse_uploaded_timestamp(value):
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            return None

    def _build_sort_meta(photo_id, pm):
        pm = pm or {}
        # documented capture date, else model estimate; never the scan/EXIF timestamp
        year = capture_year(pm, date_labels.get(photo_id))
        uploaded_ts = _parse_uploaded_timestamp(pm.get("created_at") or pm.get("updated_at"))
        return {
            "year": year,
            "has_year": year is not None,
            "uploaded_ts": uploaded_ts,
            "has_uploaded_ts": uploaded_ts is not None,
        }

    def _gallery_sort_key(sort_meta, stable):
        year = sort_meta["year"] if sort_meta["has_year"] else 0
        uploaded_ts = sort_meta["uploaded_ts"] if sort_meta["has_uploaded_ts"] else 0.0
        if sort_by == "date_desc":
            return (0 if sort_meta["has_year"] else 1, -year, -uploaded_ts, stable)
        if sort_by == "uploaded_desc":
            return (
                0 if sort_meta["has_uploaded_ts"] else 1,
                -uploaded_ts,
                year if sort_meta["has_year"] else 9999,
                stable,
            )
        if sort_by == "uploaded_asc":
            return (
                0 if sort_meta["has_uploaded_ts"] else 1,
                uploaded_ts,
                year if sort_meta["has_year"] else 9999,
                stable,
            )
        return (0 if sort_meta["has_year"] else 1, year if sort_meta["has_year"] else 9999, uploaded_ts, stable)

    def _person_photo_href(photo_id: str) -> str:
        if not photo_id:
            return "#"
        return f"{nav_prefix}/photo/{photo_id}?identity_id={person_id}&sort_by={sort_by}"

    ordered_photo_entries = []
    for pid in photo_ids:
        pm = _main_mod.get_photo_metadata(pid)
        if not pm:
            continue
        ordered_photo_entries.append(
            {
                "photo_id": pid,
                "photo_meta": pm,
                "sort_key": _gallery_sort_key(_build_sort_meta(pid, pm), pid),
                "context_conflict": _photo_context_conflict(pm, registry, person_id),
            }
        )
    ordered_photo_entries.sort(key=lambda e: e["sort_key"])

    speed_loop_photo_id = None
    speed_loop_photo_count = 0
    if is_admin:
        for entry in ordered_photo_entries:
            unresolved_here = any(
                _is_unresolved_face(face.get("face_id", "")) for face in entry["photo_meta"].get("faces", [])
            )
            if unresolved_here:
                speed_loop_photo_count += 1
                if not speed_loop_photo_id:
                    speed_loop_photo_id = entry["photo_id"]

    faces_active = view != "photos"

    if faces_active:
        face_entries = []
        for face_id_entry in all_face_ids:
            fid = face_id_entry if isinstance(face_id_entry, str) else face_id_entry.get("face_id", "")
            crop_url = _main_mod.resolve_face_image_url(fid, crop_files) if crop_files else None
            if not crop_url:
                continue
            face_photo_id = visible_photo_for_face(fid, scope)
            face_photo = _main_mod.get_photo_metadata(face_photo_id) if face_photo_id else None
            context_conflict = _photo_context_conflict(face_photo, registry, person_id)
            source_label = ""
            if face_photo:
                source_label = face_photo.get("collection", "") or face_photo.get("source", "") or ""
            face_entries.append(
                {
                    "sort_key": _gallery_sort_key(
                        _build_sort_meta(face_photo_id, face_photo), f"{face_photo_id or 'zz'}:{fid}"
                    ),
                    "item": A(
                        Div(
                            Img(
                                src=crop_url,
                                alt=display_name,
                                cls="w-full aspect-square object-cover face-crop-enter",
                                loading="lazy",
                                onerror="this.style.display='none'",
                            ),
                            Span(
                                "Needs review",
                                cls="absolute top-2 left-2 bg-rose-500/85 text-white text-[10px] font-medium px-2 py-0.5 rounded-full shadow-sm",
                                data_testid="person-gallery-conflict",
                            )
                            if context_conflict
                            else None,
                            Div(
                                P(
                                    source_label,
                                    cls="text-[10px] text-white/90 text-center truncate w-full leading-snug",
                                )
                                if source_label
                                else None,
                                cls="absolute bottom-0 inset-x-0 bg-gradient-to-t from-slate-900/90 to-transparent pt-6 pb-2 px-2 opacity-0 group-hover:opacity-100 transition-opacity flex justify-center items-end",
                            )
                            if source_label
                            else None,
                            cls="relative w-full aspect-square rounded-lg overflow-hidden cursor-pointer hover:ring-2 hover:ring-amber-400 transition-all shadow-sm bg-slate-800",
                        ),
                        href=_person_photo_href(face_photo_id),
                        cls="flex flex-col group block",
                        title=f"View photo of {display_name}",
                        data_testid="person-gallery-item-conflicted" if context_conflict else None,
                    ),
                }
            )
        face_entries.sort(key=lambda e: e["sort_key"])
        gallery_items = [e["item"] for e in face_entries]
        grid_cls = "grid grid-cols-4 sm:grid-cols-5 md:grid-cols-6 lg:grid-cols-8 gap-2"
    else:
        photo_entries = []
        for entry in ordered_photo_entries:
            pid = entry["photo_id"]
            pm = entry["photo_meta"]
            filename = pm["filename"]
            collection_label = pm.get("collection", "") or ""
            context_conflict = entry["context_conflict"]
            photo_entries.append(
                {
                    "sort_key": entry["sort_key"],
                    "item": A(
                        Div(
                            Img(
                                src=photo_url(filename),
                                alt=f"Photo of {display_name}",
                                cls="w-full h-48 sm:h-56 object-cover rounded-lg",
                                loading="lazy",
                            ),
                            Span(
                                "Needs review",
                                cls="absolute top-2 left-2 bg-rose-500/85 text-white text-[10px] font-medium px-2 py-0.5 rounded-full shadow-sm",
                                data_testid="person-gallery-conflict",
                            )
                            if context_conflict
                            else None,
                            cls="relative overflow-hidden rounded-lg",
                        ),
                        P(
                            "Conflicting face assignment",
                            cls="text-[10px] text-rose-300 mt-1 text-center leading-snug",
                        )
                        if context_conflict
                        else None,
                        P(collection_label, cls="text-[10px] text-slate-500 mt-1 text-center leading-snug")
                        if collection_label
                        else None,
                        href=_person_photo_href(pid),
                        cls="flex flex-col group",
                        data_testid="person-gallery-item-conflicted" if context_conflict else None,
                    ),
                }
            )
        photo_entries.sort(key=lambda e: e["sort_key"])
        gallery_items = [e["item"] for e in photo_entries]
        grid_cls = "grid grid-cols-1 sm:grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4"

    gallery_count = len(gallery_items)

    # Toggle buttons (HTMX swap)
    toggle = Div(
        Button(
            "Faces",
            cls="px-4 py-2 text-sm font-medium rounded-lg transition-colors "
            + ("bg-indigo-600 text-white" if faces_active else "text-slate-400 hover:text-white hover:bg-slate-700/50"),
            hx_get=f"{nav_prefix}/api/person/{person_id}/gallery?view=faces&sort_by={sort_by}",
            hx_target="#person-gallery-container",
            hx_swap="innerHTML",
            type="button",
        ),
        Button(
            "Photos",
            cls="px-4 py-2 text-sm font-medium rounded-lg transition-colors "
            + (
                "bg-indigo-600 text-white"
                if not faces_active
                else "text-slate-400 hover:text-white hover:bg-slate-700/50"
            ),
            hx_get=f"{nav_prefix}/api/person/{person_id}/gallery?view=photos&sort_by={sort_by}",
            hx_target="#person-gallery-container",
            hx_swap="innerHTML",
            type="button",
        ),
        cls="flex gap-1 bg-slate-800/50 p-1 rounded-xl",
    )

    sort_select = Select(
        Option("Earliest First", value="date_asc", selected=(sort_by == "date_asc")),
        Option("Earliest Last", value="date_desc", selected=(sort_by == "date_desc")),
        Option("Newest Uploads", value="uploaded_desc", selected=(sort_by == "uploaded_desc")),
        Option("Oldest Uploads", value="uploaded_asc", selected=(sort_by == "uploaded_asc")),
        cls="bg-slate-800/60 border border-slate-700 text-slate-200 text-sm rounded-lg px-3 py-2 focus:ring-2 focus:ring-indigo-500",
        hx_get=f"{nav_prefix}/api/person/{person_id}/gallery?view={'faces' if faces_active else 'photos'}",
        hx_target="#person-gallery-container",
        hx_swap="innerHTML",
        hx_trigger="change",
        hx_include="this",
        name="sort_by",
        aria_label="Sort gallery",
    )

    gallery_content = (
        Div(*gallery_items, cls=grid_cls)
        if gallery_items
        else Div(P("No photos available yet.", cls="text-slate-500 text-center py-8"))
    )

    count_label = (
        f"{gallery_count} {'face' if gallery_count == 1 else 'faces'}"
        if faces_active
        else f"{gallery_count} {'photo' if gallery_count == 1 else 'photos'}"
    )
    speed_loop_cta = (
        A(
            f"Start Speed Loop ({speed_loop_photo_count} photo{'s' if speed_loop_photo_count != 1 else ''} to review)",
            href=f"{nav_prefix}/photo/{speed_loop_photo_id}?identity_id={person_id}&sort_by={sort_by}&seq=1",
            cls="inline-flex items-center px-3 py-2 text-sm font-medium rounded-lg bg-amber-600 hover:bg-amber-500 text-white transition-colors",
            data_testid="person-speed-loop",
        )
        if speed_loop_photo_id
        else None
    )

    return Div(
        Div(
            H2(
                f"{'Faces' if faces_active else 'Photos'} of {display_name}",
                cls="text-xl font-serif font-semibold text-white",
                id="gallery-heading",
            ),
            Div(
                toggle,
                speed_loop_cta,
                Div(
                    Span("Sort:", cls="text-sm sm:text-xs text-slate-500 mr-2"),
                    sort_select,
                    cls="flex items-center ml-3",
                ),
                Span(count_label, cls="text-sm sm:text-xs text-slate-500 ml-3 self-center"),
                cls="flex flex-wrap items-center gap-3",
            ),
            cls="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6",
        ),
        gallery_content,
    )


# --- Person Comments API ---

# Five submissions per client per hour. Keep one archive's quota private from the others.
_comment_rate_limit: dict = {}


async def valid_story_form(request, person_id):
    """Validate the original form before FastHTML combines it with implicit inputs."""
    from starlette.exceptions import HTTPException
    from app.archive_gate import _same_origin

    fields = {"person_id", "author", "text"}
    if request.query_params or not _same_origin(request):
        return False
    if fields.intersection(request.cookies) or any(k.lower().replace("-", "_") in fields for k in request.headers):
        return False
    if request.headers.get("content-type", "").split(";")[0] not in {
        "application/x-www-form-urlencoded",
        "multipart/form-data",
    }:
        return False
    try:
        await request.body()  # Preserve the body for the downstream request.
        async with request.form() as form:
            if not (
                "text" in form
                and set(form) <= fields
                and len(form) == len(form.multi_items())
                and all(isinstance(v, str) for v in form.values())
                and form.get("person_id", person_id) == person_id
                and form["text"].strip()
                and len(form["text"]) <= 10000
                and len(form.get("author", "")) <= 200
            ):
                return False
            request.state.story_form = (person_id, form.get("author", ""), form["text"])
            return True
    except (HTTPException, ValueError, TypeError):
        return False


def _save_pending_story(db, proposal, scope):
    """Insert one annotation. The general snapshot sync upserts and suppresses write failures."""
    row = {
        "annotation_id": proposal["annotation_id"],
        "identity_id": proposal["target_id"] if proposal["target_type"] == "identity" else None,
        "photo_id": proposal["target_id"] if proposal["target_type"] == "photo" else None,
        "type": proposal["type"],
        "status": proposal["status"],
        "data": proposal,
        "updated_at": proposal["submitted_at"],
    }
    from copy import deepcopy

    receipt = db.rpc("archive_insert_story", {
        "p_archive": scope.community["id"],
        "p_members": sorted(scope.ids),
        "p_row": deepcopy(row),
    }).execute()
    _main_mod._invalidate_annotations_cache()
    if getattr(receipt, "error", None):
        return False
    saved = receipt.data
    if not isinstance(saved, list) or len(saved) != 1 or not isinstance(saved[0], dict):
        return False
    return all(key in saved[0] and saved[0][key] == row[key] for key in (
        "annotation_id", "identity_id", "photo_id", "type", "status", "data"
    )) and all(saved[0].get(k, proposal[k]) == proposal[k] for k in ("community_id", "community_slug"))


def _comment_limited(request, community_id):
    import hashlib

    host = request.client.host if request and request.client else ""
    key = (community_id, hashlib.sha256(host.encode()).hexdigest()[:12])
    now = datetime.now()
    cutoff = now - timedelta(hours=1)
    recent = [stamp for stamp in _comment_rate_limit.get(key, ()) if stamp > cutoff]
    if len(recent) >= 5:
        return True
    _comment_rate_limit[key] = [*recent, now]
    return False


@rt("/api/person/{person_id}/comment")
def post(person_id: str, author: str = "", text: str = "", sess=None, request=None):
    """Public submission for admin review. Never append to the visible person comments."""
    from app import archive_scope, supabase_data
    from app.archive_account import has_account
    from app.archive_gate import denied

    scope = archive_scope.scope_for(request)
    if scope.mode == "open" and _main_mod.DATA_SOURCE == "json":
        # The offline form still targets this fragment. It has no archive or moderation store.
        if not isinstance(text, str) or not text.strip():
            return Div(P("Please enter a comment.", cls="text-amber-400 text-sm py-2"))
        if _comment_limited(request, None):
            return Div(P("Please wait before submitting another comment.", cls="text-amber-400 text-sm py-2"))
        return Div(P("Stories require a connected archive. Nothing was saved.", cls="text-amber-400 text-sm py-2"))

    if (
        scope.mode != "scoped"
        or scope is not archive_scope.current_scope()
        or _main_mod.DATA_SOURCE != "postgres"
        or getattr(request.state, "story_form", None) != (person_id, author, text)
    ):
        return denied()
    community = scope.community or {}
    cid, slug = community.get("id"), community.get("slug")
    if not isinstance(cid, str) or not cid.strip() or not slug or slug != request.state.community_slug:
        return denied()

    user = _main_mod.get_current_user(sess or {}) if _main_mod.is_auth_enabled() else None
    signed_in = has_account(user) and isinstance(user.email, str) and "@" in user.email
    proposal = {
        **archive_contributions.provenance(scope),
        "annotation_id": str(uuid.uuid4()),
        "target_type": "identity",
        "target_id": person_id,
        "type": "story",
        "value": text.strip(),
        "author": author.strip() or "Anonymous",
        "submitted_by": user.email if signed_in else "anonymous",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending" if signed_in else "pending_unverified",
        "reviewed_by": None,
        "reviewed_at": None,
    }
    if signed_in:
        proposal["user_id"] = user.id

    try:
        # A warm membership cache may predate a transfer. Require the durable owners
        # to still agree, then exclude local invalidation through the insert.
        db = supabase_data.get_supabase_client()
        if db is None:
            return denied()
        owners = supabase_data.load_photos_for_community(cid)
        with archive_scope.write_access() as permitted:
            if not permitted:
                return denied()
            if owners is None or frozenset(owners) != scope.ids:
                # Subsequent reads must not reuse the membership we just disproved.
                archive_scope.retire_membership(scope)
                return denied()
            if not archive_contributions.pending_allowed(scope, {**proposal, "annotation_type": proposal["type"]}):
                return denied()
            if _comment_limited(request, cid):
                return Response("Please wait before submitting another comment.", status_code=429)
            if not _save_pending_story(db, proposal, scope):
                archive_scope.retire_membership(scope)
                return denied()
    except (NotImplementedError, AttributeError):
        return Response("Story submission is unavailable.", status_code=503)
    except Exception as exc:
        if getattr(exc, "code", None) in {"PGRST202", "42883"}:
            return Response("Story submission is unavailable.", status_code=503)
        # Never return or log unreviewed text or database diagnostics.
        _main_mod.logging.warning("Could not verify pending story submission")
        return denied()
    return Response("Thank you. Your story is pending review.", media_type="text/html")


@rt("/api/person/{person_id}/comment/{comment_id}/hide")
def post(person_id: str, comment_id: str, sess=None):
    """Hide a comment (admin only)."""
    err = _main_mod._check_admin(sess)
    if err:
        return err

    comments_data = _main_mod._load_person_comments()
    person_comments = comments_data.get("comments", {}).get(person_id, [])
    for c in person_comments:
        if c.get("id") == comment_id:
            c["status"] = "hidden"
            break
    _main_mod._save_person_comments(comments_data)
    return Div(P("Comment hidden.", cls="text-sm sm:text-xs text-slate-500 italic py-2"))


# ---------------------------------------------------------------------------
# Identity Suggestion Evidence Panel (PRD-059 Phase 4)
# ---------------------------------------------------------------------------

_SIGNAL_DISPLAY_NAMES = {
    "family_cluster": "Family Resemblance",
    "co_occurrence": "Co-occurrence",
    "age_trajectory": "Age Consistency",
    "gedcom_match": "GEDCOM Match",
    "testimony": "Testimony",
    "provenance": "Photo Source",
}


def _signal_bar(display_name: str, score: float, detail_text: str | None = None):
    """Render a single signal bar with label, bar, and value."""
    if score > 0.7:
        color_cls = "bg-emerald-500"
    elif score > 0.4:
        color_cls = "bg-amber-500"
    else:
        color_cls = "bg-slate-500"

    bar_or_na = (
        Div(
            Div(cls=f"h-full rounded {color_cls}", style=f"width: {int(score * 100)}%"),
            cls="flex-1 h-2 bg-slate-700 rounded overflow-hidden",
        )
        if score > 0
        else Span("(not available)", cls="text-xs text-slate-600 italic")
    )

    return Div(
        Span(display_name, cls="text-xs text-slate-400 w-32 shrink-0"),
        bar_or_na,
        Span(f"{score:.2f}" if score > 0 else "", cls="text-xs text-slate-500 w-10 text-right"),
        cls="flex items-center gap-2 mb-1",
    )


def _build_identity_suggestion_panel(suggestion: dict):
    """Build the identity suggestion evidence card for the person page."""
    # evidence_json contains per-signal breakdown (batch writes this column)
    signals = suggestion.get("evidence_json", {}) or {}
    if isinstance(signals, str):
        import json as _json

        try:
            signals = _json.loads(signals)
        except (ValueError, TypeError):
            signals = {}

    # Extract scores from nested signal dicts: {"family_cluster": {"score": 0.82}, ...}
    signal_scores = {}
    for key in _SIGNAL_DISPLAY_NAMES:
        sig_data = signals.get(key, {})
        if isinstance(sig_data, dict):
            signal_scores[key] = sig_data.get("score", 0) or 0
        else:
            signal_scores[key] = float(sig_data) if sig_data else 0

    composite = suggestion.get("confidence", 0) or 0
    suggested_name = suggestion.get("suggested_name", "Unknown")
    suggestion_id = suggestion.get("id", "")

    # Confidence color
    if composite > 0.7:
        conf_cls = "text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
    elif composite >= 0.4:
        conf_cls = "text-amber-400 bg-amber-500/10 border-amber-500/20"
    else:
        conf_cls = "text-slate-400 bg-slate-500/10 border-slate-500/20"

    # Build signal bars
    signal_bars = []
    for key, display_name in _SIGNAL_DISPLAY_NAMES.items():
        score = signal_scores.get(key, 0) or 0
        signal_bars.append(_signal_bar(display_name, float(score)))

    # Build accept button — name input for placeholder names, direct accept for real names
    _is_placeholder = suggested_name.startswith("Fox family member") or "(score:" in suggested_name
    if _is_placeholder:
        accept_el = Div(
            Input(
                type="text",
                name="override_name",
                placeholder="Enter name to confirm as...",
                cls="bg-slate-700 border border-slate-600 rounded px-2 py-1 text-xs text-white w-full mb-2",
            ),
            Button(
                "Accept with Name",
                hx_post=f"/api/identity-suggestion/{suggestion_id}/accept",
                hx_target=f"#identity-suggestion-{suggestion_id}",
                hx_swap="outerHTML",
                hx_include="closest div",
                hx_disabled_elt="this",
                cls="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white text-xs rounded",
            ),
            cls="mb-1",
        )
    else:
        accept_el = Button(
            f"Accept as {suggested_name}",
            hx_post=f"/api/identity-suggestion/{suggestion_id}/accept",
            hx_target=f"#identity-suggestion-{suggestion_id}",
            hx_swap="outerHTML",
            hx_disabled_elt="this",
            cls="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white text-xs rounded",
        )

    action_div = Div(
        accept_el,
        Button(
            "Reject",
            hx_post=f"/api/identity-suggestion/{suggestion_id}/reject",
            hx_target=f"#identity-suggestion-{suggestion_id}",
            hx_swap="outerHTML",
            hx_confirm="Reject this identity suggestion?",
            cls="px-3 py-1 bg-red-600/80 hover:bg-red-500 text-white text-xs rounded",
        ),
        Button(
            "Need More Evidence",
            hx_post=f"/api/identity-suggestion/{suggestion_id}/needs-more",
            hx_target=f"#identity-suggestion-{suggestion_id}",
            hx_swap="outerHTML",
            cls="px-3 py-1 bg-indigo-600 hover:bg-indigo-500 text-white text-xs rounded",
        ),
        cls="flex gap-2 flex-wrap mt-3",
    )

    return Div(
        Div(
            Span("\U0001f50d ", cls="mr-1"),
            Span("Identity Suggestion", cls="text-sm font-semibold text-amber-300"),
            cls="mb-2",
        ),
        Div(
            Span(f"Suggested: {suggested_name}", cls="text-white text-sm font-medium"),
            Span(
                f"{composite:.2f}",
                cls=f"text-xs px-2 py-0.5 rounded-full border ml-2 {conf_cls}",
            ),
            cls="mb-3",
        ),
        Div(*signal_bars, cls="mb-2"),
        action_div,
        id=f"identity-suggestion-{suggestion_id}",
        cls="bg-amber-500/5 border border-amber-500/20 rounded-lg p-4 mt-3 mb-3 text-left max-w-sm mx-auto",
        data_testid="identity-suggestion-card",
    )
