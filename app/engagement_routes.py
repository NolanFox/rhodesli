"""
Engagement routes extracted from app/main.py.

Annotation submission/review, contributions, activity feed,
proposed matches, and associated annotation helpers.
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import NamedTuple

from fasthtml.common import *
from starlette.responses import RedirectResponse, Response

from core.ui_safety import ensure_utf8_display

from app.main import rt

import app.main as _main_mod
from app import annotation_drafts, archive_contributions as _contributions, archive_scope
from app.archive_gate import denied

logger = logging.getLogger(__name__)

# =============================================================================
# ROUTES - PROPOSED MATCHES
# =============================================================================


@rt("/api/identity/{identity_id}/propose-match")
def post(identity_id: str, target_id: str, note: str = "", sess=None):
    """Propose a match between two identities without executing it. Requires admin."""
    denied = _main_mod._check_admin(sess)
    if denied:
        return denied

    user_email = ""
    if sess:
        user = _main_mod.get_current_user(sess)
        if user:
            user_email = user.email

    try:
        registry = _main_mod.load_registry()
        proposal = registry.add_proposed_match(identity_id, target_id, note=note, author=user_email)
        _main_mod.save_registry(registry, changed_ids={identity_id})
    except KeyError:
        return _main_mod.toast("Identity not found.", "error")
    except Exception as e:
        return _main_mod.toast(f"Failed to propose match: {e}", "error")

    return _main_mod.toast("Match proposed!", "success")


@rt("/api/proposed-matches")
def get(request=None, community_slug: str = "", page: int = 1):
    """List all pending proposed matches, optionally filtered by community.

    Combines two data sources:
    1. registry.list_proposed_matches() — user-submitted proposals
    2. proposals.json — ML clustering proposals (from cluster_new_faces + cross-batch)
    """
    from urllib.parse import quote

    from app.discoveries_routes import confidence_tier_label, confidence_tier_style

    try:
        registry = _main_mod.load_registry()
    except Exception:
        registry = None

    # Source 1: User-submitted proposals from registry
    user_proposals = []
    if registry and hasattr(registry, "list_proposed_matches"):
        user_proposals = registry.list_proposed_matches()

    # Source 2: ML proposals from proposals.json (clustering + cross-batch)
    ml_proposals = []
    try:
        proposals_data = _main_mod._load_proposals()
        for p in proposals_data.get("proposals", []):
            ml_proposals.append(
                {
                    "source_id": p.get("source_identity_id", ""),
                    "target_id": p.get("target_identity_id", ""),
                    "source_name": p.get("source_identity_name", ""),
                    "target_name": p.get("target_identity_name", ""),
                    "distance": p.get("distance", 0),
                    "confidence_tier": p.get("confidence_tier", ""),
                    "match_type": p.get("match_type", "clustering"),
                    "id": f"ml_{p.get('source_identity_id', '')[:8]}_{p.get('target_identity_id', '')[:8]}",
                    "author": "ML pipeline",
                    "note": "",
                    "timestamp": proposals_data.get("generated_at", ""),
                }
            )
    except Exception:
        pass

    # Combine both sources
    proposals = user_proposals + ml_proposals

    # Community filtering
    if community_slug:
        from app.supabase_data import get_community_by_slug

        community = get_community_by_slug(community_slug)
        community_identity_ids = _main_mod._get_community_identity_ids(community)
        if community_identity_ids is not None:
            proposals = [
                p
                for p in proposals
                if p.get("source_id") in community_identity_ids or p.get("target_id") in community_identity_ids
            ]

    # Sort by distance (lowest first = best matches)
    proposals.sort(key=lambda p: p.get("distance", 999))

    # Deduplicate by source identity — group proposals, keep best match per source
    seen_sources = {}
    deduped = []
    for p in proposals:
        src = p.get("source_id", "")
        if src not in seen_sources:
            seen_sources[src] = True
            deduped.append(p)
    proposals = deduped

    if not proposals:
        return Div(P("No pending proposals.", cls="text-slate-400 italic text-sm"), cls="text-center py-8")

    # Paginate — show 30 per page (cards are larger now)
    page_size = 30
    total = len(proposals)
    start = (page - 1) * page_size
    end = start + page_size
    page_proposals = proposals[start:end]

    _community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(_community_slug)

    crop_files = _main_mod.get_crop_files()
    items = []
    for p in page_proposals:
        source_id = p.get("source_id", "")
        target_id = p.get("target_id", "")
        source_name = ensure_utf8_display(p.get("source_name")) or f"Person {source_id[:8]}..."
        target_name = ensure_utf8_display(p.get("target_name")) or f"Person {target_id[:8]}..."
        distance = p.get("distance", 999)
        proposal_id = p.get("id", "")

        # Use discovery-style confidence display
        tier_label = confidence_tier_label(distance)
        badge_cls, ring_cls = confidence_tier_style(distance)

        # Resolve face thumbnails via identity best face
        source_identity = _main_mod._safe_get_identity(registry, source_id) if registry else None
        target_identity = _main_mod._safe_get_identity(registry, target_id) if registry else None

        source_face_ids = []
        if source_identity:
            source_face_ids = source_identity.get("anchor_ids", []) + source_identity.get("candidate_ids", [])
        source_best = _main_mod.get_best_face_id(source_face_ids) if source_face_ids else None
        source_crop = _main_mod.resolve_face_image_url(source_best, crop_files) if source_best else None

        target_face_ids = []
        if target_identity:
            target_face_ids = target_identity.get("anchor_ids", []) + target_identity.get("candidate_ids", [])
        target_best = _main_mod.get_best_face_id(target_face_ids) if target_face_ids else None
        target_crop = _main_mod.resolve_face_image_url(target_best, crop_files) if target_best else None

        # Face count info
        source_face_count = len(source_face_ids)
        target_face_count = len(target_face_ids)

        # Face images — matching discovery card style
        source_img_el = (
            Img(
                src=source_crop,
                alt=source_name,
                cls=f"w-24 h-24 rounded-lg object-cover {ring_cls}",
                loading="lazy",
            )
            if source_crop
            else Div(
                Span("?", cls="text-2xl text-slate-500"),
                cls=f"w-24 h-24 rounded-lg bg-slate-700 flex items-center justify-center {ring_cls}",
            )
        )
        source_img = A(
            source_img_el,
            href=f"{nav_prefix}/person/{source_id}",
            cls="block cursor-pointer hover:opacity-80 transition-opacity",
            title=f"View {source_name}",
        )

        target_img_el = (
            Img(
                src=target_crop,
                alt=target_name,
                cls="w-24 h-24 rounded-lg object-cover ring-2 ring-green-400/50",
                loading="lazy",
            )
            if target_crop
            else Div(
                Span("?", cls="text-2xl text-slate-500"),
                cls="w-24 h-24 rounded-lg bg-slate-700 flex items-center justify-center ring-2 ring-green-400/50",
            )
        )
        target_img = A(
            target_img_el,
            href=f"{nav_prefix}/person/{target_id}",
            cls="block cursor-pointer hover:opacity-80 transition-opacity",
            title=f"View {target_name}",
        )

        # Encode face ID for compare link
        face_id_for_compare = quote(source_best, safe="") if source_best else ""

        # Compare link
        compare_link = (
            A(
                Span("Compare"),
                href=f"{nav_prefix}/compare?face_id={face_id_for_compare}&person_id={target_id}",
                cls="flex items-center gap-1 text-xs text-slate-400 hover:text-blue-300 transition-colors",
                title="Compare side-by-side",
                data_testid="proposal-compare-link",
            )
            if face_id_for_compare
            else None
        )

        # Action buttons: Confirm (merge), Not a match (reject)
        action_buttons = Div(
            Button(
                Span(f"Confirm as {target_name}", cls="truncate max-w-[180px]"),
                hx_post=f"{nav_prefix}/api/proposed-matches/{source_id}/{proposal_id}/accept",
                hx_target=f"#proposal-card-{source_id[:12]}",
                hx_swap="outerHTML",
                cls="flex items-center gap-1.5 px-4 py-2 bg-emerald-600 text-white text-sm font-medium rounded-lg hover:bg-emerald-500 transition-colors min-h-[44px] max-w-full",
                title=f"Merge into {target_name}",
                data_testid="proposal-accept-btn",
            ),
            Button(
                Span("Not a match"),
                hx_post=f"{nav_prefix}/api/proposed-matches/{source_id}/{proposal_id}/reject",
                hx_target=f"#proposal-card-{source_id[:12]}",
                hx_swap="outerHTML",
                cls="flex items-center gap-1.5 px-4 py-2 bg-slate-600 text-slate-200 text-sm font-medium rounded-lg hover:bg-slate-500 transition-colors min-h-[44px]",
                data_testid="proposal-reject-btn",
            ),
            cls="flex items-center justify-center gap-3 pb-4 px-4",
        )

        # Build the card — matching discovery card layout
        card = Div(
            # Face pair row: source -> confidence -> target
            Div(
                # Source face + name
                Div(
                    source_img,
                    Div(
                        A(
                            source_name,
                            href=f"{nav_prefix}/person/{source_id}",
                            cls="text-sm font-medium text-white hover:text-blue-300 truncate max-w-[150px] block",
                            title=source_name,
                        ),
                        Span(
                            f"{source_face_count} face{'s' if source_face_count != 1 else ''}",
                            cls="text-xs text-slate-400",
                        ),
                        cls="mt-1.5 text-center",
                    ),
                    cls="flex flex-col items-center",
                ),
                # Confidence indicator + compare
                Div(
                    Svg(
                        Path(
                            stroke_linecap="round",
                            stroke_linejoin="round",
                            stroke_width="2",
                            d="M14 5l7 7m0 0l-7 7m7-7H3",
                        ),
                        cls="w-6 h-6 text-slate-400",
                        fill="none",
                        stroke="currentColor",
                        viewBox="0 0 24 24",
                    ),
                    Span(
                        tier_label,
                        cls=f"text-sm font-semibold px-3 py-1.5 rounded-full border {badge_cls}",
                        data_testid="proposal-confidence-label",
                    ),
                    compare_link,
                    cls="flex flex-col items-center gap-1.5 px-4",
                ),
                # Target face + name
                Div(
                    target_img,
                    Div(
                        A(
                            target_name,
                            href=f"{nav_prefix}/person/{target_id}",
                            cls="text-sm font-medium text-white hover:text-blue-300 truncate max-w-[150px] block",
                            title=target_name,
                        ),
                        Span(
                            f"{target_face_count} face{'s' if target_face_count != 1 else ''}",
                            cls="text-xs text-slate-400",
                        ),
                        cls="mt-1.5 text-center",
                    ),
                    cls="flex flex-col items-center",
                ),
                cls="flex items-center justify-center gap-2 py-4",
            ),
            # Action buttons
            action_buttons,
            id=f"proposal-card-{source_id[:12]}",
            cls="bg-slate-800/80 border border-slate-700/50 rounded-xl hover:border-slate-600/50 transition-colors border-l-2 border-l-indigo-500 mb-3",
        )
        items.append(card)

    # Pagination controls
    pagination = None
    if total > page_size:
        pages = (total + page_size - 1) // page_size
        page_links = []
        for pg in range(1, pages + 1):
            if pg == page:
                page_links.append(Span(str(pg), cls="px-3 py-1.5 bg-indigo-600 text-white rounded text-xs"))
            else:
                page_links.append(
                    A(
                        str(pg),
                        href=f"?page={pg}",
                        cls="px-3 py-1.5 bg-slate-700 text-slate-300 rounded text-xs hover:bg-slate-600",
                        hx_get=f"/api/proposed-matches?community_slug={community_slug}&page={pg}",
                        hx_target="#proposed-matches-list",
                        hx_swap="innerHTML",
                    )
                )
        pagination = Div(
            P(f"Showing {start + 1}-{min(end, total)} of {total} proposals", cls="text-xs text-slate-400 mb-2"),
            Div(*page_links, cls="flex gap-1 flex-wrap"),
            cls="mt-4 text-center",
        )

    result_items = items + ([pagination] if pagination else [])
    return Div(*result_items, id="proposed-matches-list")


@rt("/api/proposed-matches/{source_id}/{proposal_id}/accept")
def post(source_id: str, proposal_id: str, sess=None, request=None):
    """Accept a proposed match — execute the merge.

    Handles both user-submitted proposals (in registry) and ML proposals
    (proposal_id starts with 'ml_', target extracted from ID).
    """
    denied = _main_mod._check_admin(sess)
    if denied:
        return denied

    _community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(_community_slug)
    community_slug_param = _community_slug if _community_slug != "rhodes" else ""

    try:
        registry = _main_mod.load_registry()
        photo_registry = _main_mod.load_photo_registry()

        target_id = None
        is_ml_proposal = proposal_id.startswith("ml_")

        if is_ml_proposal:
            # ML proposal: extract target from proposals data
            try:
                proposals_data = _main_mod._load_proposals()
                for p in proposals_data.get("proposals", []):
                    if p.get("source_identity_id", "") == source_id:
                        target_id = p.get("target_identity_id", "")
                        break
            except Exception:
                pass
            if not target_id:
                # Try extracting target from proposal_id: ml_{source8}_{target8}
                parts = proposal_id.split("_")
                if len(parts) >= 3:
                    target_prefix = parts[2]
                    # Search registry for identity starting with this prefix
                    for ident in registry.list_identities():
                        if ident["identity_id"].startswith(target_prefix):
                            target_id = ident["identity_id"]
                            break
            if not target_id:
                return (
                    Div(id=f"proposal-card-{source_id[:12]}"),
                    Div(
                        _main_mod.toast("Could not find target identity for this proposal.", "error"),
                        hx_swap_oob="beforeend:#toast-container",
                    ),
                )
        else:
            # User-submitted proposal: look up in registry
            identity = registry.get_identity(source_id)
            proposal = None
            for pm in identity.get("proposed_matches", []):
                if pm["id"] == proposal_id:
                    proposal = pm
                    break
            if not proposal:
                return (
                    Div(id=f"proposal-card-{source_id[:12]}"),
                    Div(
                        _main_mod.toast("Proposal not found.", "error"),
                        hx_swap_oob="beforeend:#toast-container",
                    ),
                )
            target_id = proposal["target_id"]

        # Execute the merge
        result = registry.merge_identities(
            source_id=source_id,
            target_id=target_id,
            user_source="proposed_match",
            photo_registry=photo_registry,
        )

        if result["success"]:
            if not is_ml_proposal:
                try:
                    registry.resolve_proposed_match(source_id, proposal_id, "accepted")
                except Exception:
                    pass
            _main_mod.save_registry(registry, changed_ids={source_id, target_id})
            target_name = result.get("target_name", "")
            if not target_name:
                target_identity = _main_mod._safe_get_identity(registry, target_id)
                target_name = target_identity.get("name", target_id[:8]) if target_identity else target_id[:8]
            oob_toast = Div(
                _main_mod.toast(
                    f"Merged into {target_name}! {_main_mod._pl(result['faces_merged'], 'face')} combined.", "success"
                ),
                hx_swap_oob="beforeend:#toast-container",
            )
        else:
            oob_toast = Div(
                _main_mod.toast(f"Cannot merge: {result['reason']}", "warning"),
                hx_swap_oob="beforeend:#toast-container",
            )
    except Exception as e:
        oob_toast = Div(
            _main_mod.toast(f"Error: {e}", "error"),
            hx_swap_oob="beforeend:#toast-container",
        )

    # Remove the card and show toast (card disappears on accept)
    return (
        Div(id=f"proposal-card-{source_id[:12]}"),
        oob_toast,
    )


@rt("/api/proposed-matches/{source_id}/{proposal_id}/reject")
def post(source_id: str, proposal_id: str, sess=None, request=None):
    """Reject a proposed match."""
    denied = _main_mod._check_admin(sess)
    if denied:
        return denied

    is_ml_proposal = proposal_id.startswith("ml_")

    try:
        registry = _main_mod.load_registry()
        if not is_ml_proposal:
            registry.resolve_proposed_match(source_id, proposal_id, "rejected")
            _main_mod.save_registry(registry, changed_ids={source_id})
        # For ML proposals: just remove the card (no persistent reject yet)
    except Exception as e:
        return (
            Div(id=f"proposal-card-{source_id[:12]}"),
            Div(
                _main_mod.toast(f"Error: {e}", "error"),
                hx_swap_oob="beforeend:#toast-container",
            ),
        )

    # Remove the card with a dismissal toast
    return (
        Div(id=f"proposal-card-{source_id[:12]}"),
        Div(
            _main_mod.toast("Proposal dismissed.", "info"),
            hx_swap_oob="beforeend:#toast-container",
        ),
    )


# =============================================================================
# Auth routes moved to auth_routes.py


# --- Admin Data Export Endpoints ---


_annotations_cache = None
_annotations_cache_ts: float = 0.0
_ANNOTATIONS_CACHE_TTL: float = 600.0  # Unscoped callers only


def _load_annotations() -> dict:
    """Read the current review decision for every scoped request.

    _read_annotations enforces AD-232. Postgres has no JSON fallback.
    Explicit JSON mode is the rollback escape hatch only.
    """
    global _annotations_cache, _annotations_cache_ts
    import time as _time

    # A different worker can reject, retarget or remove a proposal without
    # touching this process. Never borrow or publish a shared snapshot here.
    scope = archive_scope.current_scope()
    if scope is not None and scope.mode != "open":
        return _read_annotations()

    now = _time.time()
    if _annotations_cache is not None and (now - _annotations_cache_ts) < _ANNOTATIONS_CACHE_TTL:
        return _annotations_cache

    result = _read_annotations()
    if isinstance(result, dict) and not result.get("unavailable"):
        _annotations_cache = result
        _annotations_cache_ts = now
    return result


def _read_annotations() -> dict:
    """Load a fresh snapshot from the configured source."""
    default = {"schema_version": 1, "annotations": {}}

    if _main_mod.DATA_SOURCE == "postgres":
        try:
            from app.supabase_data import load_annotations_from_supabase

            result = load_annotations_from_supabase()
            if result is not None:
                logging.info(f"Loaded {len(result.get('annotations', {}))} annotations from Postgres")
                return result
            logging.warning("Postgres annotations: Supabase returned None, returning empty (no JSON fallback — AD-232)")
        except Exception:
            logging.error("Postgres annotations load failed, returning empty (no JSON fallback — AD-232)")
        # An unavailable snapshot cannot be used to decide whether to insert or confirm.
        return {**default, "unavailable": True}

    # JSON mode (DATA_SOURCE=json) — rollback escape hatch only
    ann_path = _main_mod.data_path / "annotations.json"
    if ann_path.exists():
        import json as _json

        try:
            with open(ann_path) as f:
                return _json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logging.error(f"Failed to load annotations from {ann_path}: {e}")
    return default


class _PendingBackup(NamedTuple):
    changed_id: str
    ann: dict
    previous: dict | None


def _write_annotations_json(data: dict | _PendingBackup):
    """Serialize both full saves and scoped edits on a stable sibling of the replaced file."""
    import fcntl

    path = _main_mod.data_path / "annotations.json"
    with path.with_suffix(".json.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if isinstance(data, _PendingBackup):
            return _merge_pending_backup(path, *data)
        _replace_annotations_json(path, data)


def _replace_annotations_json(ann_path, data):
    import json as _json
    import tempfile

    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(ann_path.parent), suffix=".json")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            _json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, str(ann_path))
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _record_pending_backup(changed_id, ann, previous=None):
    return _write_annotations_json(_PendingBackup(changed_id, ann, previous))


def _merge_pending_backup(path, changed_id, ann, previous):
    """Check and apply only the verified row while the backup lock is held."""
    global _annotations_cache
    try:
        backup = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        backup = {"schema_version": 1, "annotations": {}}
    if not isinstance(backup, dict) or backup.get("schema_version") != 1:
        return False
    if not isinstance(backup.get("annotations"), dict):
        return False
    rows = backup["annotations"]
    if changed_id in rows:
        existing = rows[changed_id]
        if not isinstance(existing, dict) or any(
            existing.get(k) != ann[k] for k in ("target_type", "target_id", "community_id", "community_slug")
        ):
            return False
        if existing == ann:
            return True
        if _main_mod.DATA_SOURCE == "json" and existing != previous:
            return False
    rows[changed_id] = ann
    _replace_annotations_json(path, backup)
    if _main_mod.DATA_SOURCE == "json":
        _annotations_cache = backup
    return True


def _save_annotations(data: dict, *, changed_id=None, previous=None):
    """Scoped proposals publish only their confirmed key into the current backup."""
    global _annotations_cache
    if changed_id is not None:
        from app import supabase_data

        ann = data["annotations"][changed_id]
        if ann.get("annotation_id") != changed_id or ann.get("status") not in ("pending", "pending_unverified"):
            return False
        if _main_mod.DATA_SOURCE == "postgres":
            try:
                if supabase_data.save_pending_annotation(ann, previous) is not True:
                    return False
            finally:
                # A failed transport may still have committed. Never serve a
                # speculative confirmation or use the backup as a database cache.
                _invalidate_annotations_cache()
        elif _main_mod.DATA_SOURCE == "json":
            if supabase_data.sync_annotations({changed_id: ann}) is False:
                return False
        else:
            return False

        return _record_pending_backup(changed_id, ann, previous)

    _write_annotations_json(data)
    _annotations_cache = data
    # Sync annotations to Supabase (non-blocking on failure)
    try:
        from app.supabase_data import sync_annotations

        sync_annotations(data.get("annotations", {}))
    except Exception as e:
        logging.warning(f"Supabase annotation sync failed (degraded mode): {e}")


def _invalidate_annotations_cache():
    """Clear annotations cache after write."""
    global _annotations_cache, _annotations_cache_ts
    _annotations_cache = None
    _annotations_cache_ts = 0.0


def _create_merge_suggestion(
    target_id: str, source_id: str, submitted_by: str, confidence: str = "likely", reason: str = ""
) -> str:
    """Create a merge_suggestion annotation. Returns the annotation ID."""

    ann_id = str(uuid.uuid4())
    annotations = _main_mod._load_annotations()
    annotations["annotations"][ann_id] = {
        "annotation_id": ann_id,
        "type": "merge_suggestion",
        "target_type": "identity",
        "target_id": target_id,
        "value": json.dumps({"source_id": source_id, "target_id": target_id}),
        "confidence": confidence,
        "reason": reason,
        "submitted_by": submitted_by,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "reviewed_by": None,
        "reviewed_at": None,
    }
    _main_mod._save_annotations(annotations)
    return ann_id


def _photo_metadata_display(photo: dict):
    """Display stored photo metadata fields (BE-012)."""
    from core.photo_dates import date_taken_kind, device_timestamp

    metadata_fields = {
        "date_taken": "Date",
        "location": "Location",
        "caption": "Caption",
        "occasion": "Occasion",
        "donor": "Donor",
        "camera": "Camera",
    }
    items = []
    for key, label in metadata_fields.items():
        value = photo.get(key)
        if key == "date_taken" and date_taken_kind(value, photo) != "documented":
            continue  # a scan/file timestamp is not the photo's date; shown separately below
        if value:
            items.append(
                P(
                    Span(f"{label}: ", cls="text-slate-500"),
                    Span(str(value), cls="text-slate-300"),
                    cls="text-xs",
                    data_testid=f"photo-meta-{key.replace('_', '-')}",
                )
            )
    if date_taken_kind(photo.get("date_taken"), photo) == "unverified":
        items.append(
            P(
                Span("Recorded date: ", cls="text-slate-500"),
                Span(str(photo.get("date_taken")), cls="text-slate-400"),
                Span(" (source not recorded; could be a scanner or camera date)", cls="text-slate-500"),
                cls="text-xs",
                data_testid="photo-unverified-date",
            )
        )
    scanned = device_timestamp(photo)
    if scanned:
        items.append(
            P(
                Span("File timestamp: ", cls="text-slate-500"),
                Span(str(scanned)[:10], cls="text-slate-400"),
                Span(" (scanner or camera clock; for a scanned print, when it was scanned)", cls="text-slate-500"),
                cls="text-xs",
                data_testid="photo-digitized-date",
            )
        )
    if not items:
        return Span()
    return Div(*items, cls="mt-2 space-y-0.5")


def _photo_annotations_section(photo_id: str, is_admin: bool = False, *, expanded: bool = False):
    """
    AN-002–AN-006: Show approved photo annotations and a form to add new ones.
    Displays captions, dates, locations, stories, source attributions.
    """
    try:
        annotations = _main_mod._load_annotations()
    except Exception:
        annotations = {"annotations": {}}

    rows = _contributions.visible_rows(annotations, target_type="photo", target_id=photo_id)
    photo_anns = [ann for ann in rows if _contributions.approved(ann)]
    pending_count = sum(ann.get("status") in ("pending", "pending_unverified") for ann in rows)

    # Display approved annotations grouped by type
    type_labels = {
        "caption": "Caption",
        "date": "Date",
        "location": "Location",
        "story": "Story",
        "source": "Source",
    }
    ann_items = []
    for ann in sorted(photo_anns, key=lambda a: str(a.get("submitted_at") or "")):
        value = _main_mod.storage.project_media_urls(ann["value"])
        if not value:
            continue
        label = type_labels[ann["type"]]
        ann_items.append(
            Div(
                Span(f"{label}: ", cls="text-slate-400 text-xs font-medium"),
                Span(value, cls="text-slate-300 text-xs"),
                cls="py-1",
            )
        )

    action = f"{_contributions.prefix()}/api/annotations/submit"
    form = Div(
        Details(
            Summary(
                "Share what you know about this photo" if expanded else "Add annotation",
                cls="text-sm text-indigo-300 hover:text-indigo-200 cursor-pointer",
            ),
            P("Share a detail or story about this photo for review.", cls="mt-2 text-sm text-slate-300"),
            Form(
                Input(type="hidden", name="target_type", value="photo"),
                Input(type="hidden", name="target_id", value=photo_id),
                Div(
                    Select(
                        Option("Caption", value="caption"),
                        Option("Date", value="date"),
                        Option("Location", value="location"),
                        Option("Story", value="story"),
                        Option("Source/Donor", value="source"),
                        name="annotation_type",
                        aria_label="Type of contribution",
                        cls="bg-slate-700 text-white text-sm rounded px-2 py-2 w-full",
                    ),
                    cls="mt-2",
                ),
                Div(
                    Textarea(
                        name="value",
                        aria_label="Photo detail or story",
                        placeholder="What do you remember about this photo?",
                        cls="bg-slate-700 text-white text-sm rounded px-2 py-2 w-full h-24",
                        required=True,
                    ),
                    cls="mt-1",
                ),
                Div(
                    Select(
                        Option("Certain", value="certain"),
                        Option("Likely", value="likely", selected=True),
                        Option("Guess", value="guess"),
                        name="confidence",
                        aria_label="How certain are you?",
                        cls="bg-slate-700 text-white text-sm rounded px-2 py-2",
                    ),
                    Button(
                        "Send for review",
                        type="submit",
                        cls="bg-indigo-600 hover:bg-indigo-500 text-white text-sm min-h-[44px] px-3 py-2 rounded",
                    ),
                    cls="mt-1 flex gap-2 items-center",
                ),
                action=action,
                method="post",
                hx_post=action,
                hx_target="this",
                hx_disabled_elt="find button",
                hx_swap="outerHTML",
                cls="mt-2",
            ),
            open=expanded,
            cls="mt-2",
        ),
        cls="mt-2",
    )

    pending_badge = (
        Span(f" ({pending_count} pending)", cls="text-amber-400 text-xs") if pending_count and is_admin else None
    )

    return Div(
        *ann_items,
        form,
        pending_badge,
        id=f"photo-annotations-{photo_id}",
        cls="mt-3 border-t border-slate-700 pt-2" if ann_items else "mt-2",
    )


# --- Person Comments ---

_person_comments_cache = None


def _load_person_comments() -> dict:
    """Load person comments from data file."""
    global _person_comments_cache
    if _person_comments_cache is not None:
        return _person_comments_cache
    path = _main_mod.data_path / "person_comments.json"
    default = {"schema_version": 1, "comments": {}}
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                _person_comments_cache = json.load(f)
        except (json.JSONDecodeError, OSError):
            _person_comments_cache = default
    else:
        _person_comments_cache = default
    return _person_comments_cache


def _save_person_comments(data: dict):
    """Save person comments atomically."""
    global _person_comments_cache
    path = _main_mod.data_path / "person_comments.json"
    import tempfile

    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(_main_mod.data_path), suffix=".json")
    try:
        with os.fdopen(tmp_fd, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, str(path))
        _person_comments_cache = data
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _identity_metadata_display(identity: dict, is_admin: bool = False):
    """AN-012: Display identity metadata fields (bio, birth/death, relationships)."""
    identity_id = identity.get("identity_id", "")

    # Build compact summary line: "~1890–1944 · Rhodes → Auschwitz"
    summary_parts = []
    # Check metadata first, then ML estimates for birth year
    birth_year, by_source, _by_conf = _main_mod._get_birth_year(identity_id, identity)
    death_year = identity.get("death_year")
    if birth_year and death_year:
        prefix = "~" if by_source == "ml_inferred" else ""
        summary_parts.append(f"{prefix}{birth_year}–{death_year}")
    elif birth_year:
        prefix = "~" if by_source == "ml_inferred" else ""
        summary_parts.append(f"b. {prefix}{birth_year}")
    elif death_year:
        summary_parts.append(f"d. {death_year}")

    birth_place = identity.get("birth_place")
    death_place = identity.get("death_place")
    if birth_place and death_place:
        summary_parts.append(f"{birth_place} \u2192 {death_place}")
    elif birth_place:
        summary_parts.append(birth_place)
    elif death_place:
        summary_parts.append(death_place)

    maiden_name = identity.get("maiden_name")
    if maiden_name:
        summary_parts.append(f"n\u00e9e {maiden_name}")

    items = []
    if summary_parts:
        items.append(P(" \u00b7 ".join(summary_parts), cls="text-xs text-slate-400 italic"))

    # Additional fields shown below the summary
    detail_fields = {
        "relationship_notes": "Relationships",
        "bio": "Bio",
    }
    for key, label in detail_fields.items():
        value = identity.get(key)
        if value:
            items.append(
                P(Span(f"{label}: ", cls="text-slate-500"), Span(str(value), cls="text-slate-300"), cls="text-xs")
            )

    # Edit button for admins
    edit_btn = None
    if is_admin and identity_id:
        edit_btn = Button(
            "Edit Details" if not items else "Edit",
            cls="text-xs text-indigo-400 hover:text-indigo-300 underline",
            hx_get=f"/api/identity/{identity_id}/metadata-form",
            hx_target=f"#metadata-{identity_id}",
            hx_swap="innerHTML",
            type="button",
        )

    if not items and not edit_btn:
        return Span()

    return Div(
        Div(*items, cls="space-y-0.5") if items else None,
        edit_btn,
        id=f"metadata-{identity_id}",
        cls="mt-2",
    )


def _identity_annotations_section(identity_id: str, is_admin: bool = False):
    """
    AN-013/AN-014: Show approved identity annotations and submission form.
    Displays bio, relationship, story, and other identity-level annotations.
    """
    try:
        annotations = _main_mod._load_annotations()
    except Exception:
        annotations = {"annotations": {}}

    rows = _contributions.visible_rows(annotations, target_type="identity", target_id=identity_id)
    scoped = archive_scope.current_scope() is not None
    identity_anns = [
        ann
        for ann in rows
        if ann.get("status") == "approved" and (not scoped or _contributions.approved(ann))
    ]
    pending_count = sum(ann.get("status") in ("pending", "pending_unverified") for ann in rows)

    # Display approved annotations grouped by type
    type_labels = {
        "bio": "Bio",
        "relationship": "Relationship",
        "story": "Story",
        "name_suggestion": "Name Suggestion",
        "caption": "Caption",
    }
    ann_items = []
    for ann in sorted(identity_anns, key=lambda a: str(a.get("submitted_at") or "")):
        label = type_labels.get(ann["type"], ann["type"].title())
        ann_items.append(
            Div(
                Span(f"{label}: ", cls="text-slate-400 text-xs font-medium"),
                Span(ann["value"], cls="text-slate-300 text-xs"),
                cls="py-1",
            )
        )

    # Annotation submission form
    form = Div(
        Details(
            Summary("Add annotation", cls="text-xs text-indigo-400 hover:text-indigo-300 cursor-pointer"),
            Form(
                Input(type="hidden", name="target_type", value="identity"),
                Input(type="hidden", name="target_id", value=identity_id),
                Div(
                    Select(
                        Option("Bio", value="bio"),
                        Option("Relationship", value="relationship"),
                        Option("Story", value="story"),
                        Option("Caption", value="caption"),
                        name="annotation_type",
                        cls="bg-slate-700 text-white text-xs rounded px-2 py-1 w-full",
                    ),
                    cls="mt-2",
                ),
                Div(
                    Textarea(
                        name="value",
                        placeholder="Enter annotation...",
                        cls="bg-slate-700 text-white text-xs rounded px-2 py-1 w-full h-16 resize-none",
                        required=True,
                    ),
                    cls="mt-1",
                ),
                Div(
                    Select(
                        Option("Certain", value="certain"),
                        Option("Likely", value="likely", selected=True),
                        Option("Guess", value="guess"),
                        name="confidence",
                        cls="bg-slate-700 text-white text-xs rounded px-2 py-1",
                    ),
                    Button(
                        "Submit",
                        type="submit",
                        cls="bg-indigo-600 hover:bg-indigo-500 text-white text-xs px-3 py-1 rounded",
                    ),
                    cls="mt-1 flex gap-2 items-center",
                ),
                hx_post=f"{_contributions.prefix()}/api/annotations/submit",
                hx_target="this",
                hx_swap="outerHTML",
                cls="mt-2",
            ),
            cls="mt-2",
        ),
        cls="mt-2",
    )

    pending_badge = (
        Span(f" ({pending_count} pending)", cls="text-amber-400 text-xs") if pending_count and is_admin else None
    )

    return Div(
        *ann_items,
        form,
        pending_badge,
        id=f"identity-annotations-{identity_id}",
        cls="mt-3 border-t border-slate-700 pt-2" if ann_items else "mt-2",
    )


def _merge_annotations(source_id: str, target_id: str):
    """
    BE-006: When identities merge, retarget annotations from source to target.
    Annotations that targeted the source identity are updated to point at the target.
    This preserves contributor work across merges.
    """
    try:
        annotations = _main_mod._load_annotations()
        changed = False
        for ann in annotations.get("annotations", {}).values():
            if ann.get("target_type") == "identity" and ann.get("target_id") == source_id:
                ann["target_id"] = target_id
                changed = True
        if changed:
            _main_mod._save_annotations(annotations)
    except Exception:
        # Non-critical — don't block the merge
        pass


def _fire_recalibration_hook(action: str, id_a: str, id_b: str = None, anchor_face_ids: list = None):
    """Fire recalibration hook after merge/reject/confirm (AD-150).

    Best-effort: never blocks the primary action. Uses asyncio.run()
    because route handlers are sync but hooks are async.
    Production behavior is write-only: pair lineage is recorded, but fitting stays local.
    """
    import asyncio

    try:
        from app.supabase_data import get_supabase_client

        sb = get_supabase_client()
        if not sb:
            return

        from rhodesli_ml.recalibration_hooks import (
            on_face_merge,
            on_identity_confirm,
            on_match_reject,
        )

        if action == "merge" and id_b:
            asyncio.run(
                on_face_merge(
                    id_a,
                    id_b,
                    supabase_client=sb,
                    source_surface="app.engagement_routes._fire_recalibration_hook",
                )
            )
        elif action == "reject" and id_b:
            asyncio.run(
                on_match_reject(
                    id_a,
                    id_b,
                    supabase_client=sb,
                    source_surface="app.engagement_routes._fire_recalibration_hook",
                )
            )
        elif action == "confirm" and anchor_face_ids:
            asyncio.run(
                on_identity_confirm(
                    id_a,
                    anchor_face_ids,
                    supabase_client=sb,
                    source_surface="app.engagement_routes._fire_recalibration_hook",
                )
            )
    except Exception as e:
        logger.warning(f"Recalibration hook ({action}) non-critical failure: {e}")


@rt("/api/annotations/submit")
def post(
    target_type: str,
    target_id: str,
    annotation_type: str,
    value: str,
    confidence: str = "likely",
    reason: str = "",
    sess=None,
    request=None,
):
    """
    Submit an annotation. Saves directly for all users — no modal interruption.
    Anonymous users save as pending_unverified; logged-in users save as pending.
    Types: name_suggestion, caption, date, location, story, relationship
    """
    # Validate value BEFORE auth check — empty input is always 400
    if not value or not value.strip():
        return Response(
            to_xml(_main_mod.toast("Please provide a value.", "warning")),
            status_code=400,
            headers={"HX-Reswap": "beforeend", "HX-Retarget": "#toast-container"},
        )

    scoped = archive_scope.current_scope() is not None
    auth_enabled = _main_mod.is_auth_enabled()
    user = _main_mod.get_current_user(sess) if sess is not None and (auth_enabled or not scoped) else None

    ann_id = str(uuid.uuid4())

    # Local preview privileges never verify an anonymous archive visitor.
    if user:
        submitted_by = user.email
        status = "pending"
    elif auth_enabled or scoped:
        submitted_by = "anonymous"
        status = "pending_unverified"
    else:
        submitted_by = "local_dev"
        status = "pending"

    proposal = {
        **_contributions.provenance(),
        "annotation_id": ann_id,
        "type": annotation_type,
        "target_type": target_type,
        "target_id": target_id,
        "value": value.strip(),
        "confidence": confidence,
        "reason": reason.strip() if reason else "",
        "submitted_by": submitted_by,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "reviewed_by": None,
        "reviewed_at": None,
        "confirmations": [],
    }
    if not _save_proposal(request, proposal, deduplicate=True):
        return _submission_failure(request)

    if scoped:
        # Standalone pages and modal fragments do not all have a toast container.
        return P("Thank you. Your contribution is pending review.", role="status", cls="text-sm text-emerald-300")

    # If submitted from face tag dropdown, return inline confirmation + OOB toast
    if reason and reason.startswith("face_tag:") and annotation_type == "name_suggestion":
        parts = reason.split(":")
        face_id_from_reason = parts[1] if len(parts) >= 2 else ""
        confirmation = Div(
            Div(
                Span("You suggested: ", cls="text-emerald-400 text-sm"),
                Span(value.strip(), cls="text-sm font-medium text-white"),
                cls="flex items-center gap-1",
            ),
            Span("Pending review", cls="text-xs text-slate-500"),
            cls="p-2 bg-emerald-900/20 border border-emerald-700/30 rounded-lg text-center",
        )
        oob_toast = Div(
            _main_mod.toast("Thanks! Your suggestion has been submitted for review.", "success"),
            id="toast-container",
            hx_swap_oob="beforeend",
        )
        return Response(to_xml(confirmation) + to_xml(oob_toast))

    return Response(
        to_xml(_main_mod.toast("Thanks! Your suggestion has been submitted for review.", "success")),
        headers={"HX-Reswap": "beforeend", "HX-Retarget": "#toast-container"},
    )


def _record_confirmation(rows, proposal):
    """Return the key of a matching pending row in this archive, if any."""
    for key, row in rows.items():
        if (
            not isinstance(row, dict)
            or row.get("status") not in ("pending", "pending_unverified")
            or row.get("annotation_id") != key
            or not all(row.get(k) == proposal[k] for k in ("target_type", "target_id", "type"))
            or any(row.get(k) != proposal.get(k) for k in ("community_id", "community_slug"))
            or not isinstance(row.get("value"), str)
            or row["value"].strip().lower() != proposal["value"].lower()
        ):
            continue
        confirmations = row.get("confirmations", [])
        if not isinstance(confirmations, list) or not all(isinstance(c, dict) for c in confirmations):
            continue
        author = proposal["submitted_by"]
        if row.get("submitted_by") != author and not any(c.get("by") == author for c in confirmations):
            extra = {"by": author, "timestamp": proposal["submitted_at"]}
            rows[key] = {**row, "confirmations": [*confirmations, extra]}
        return key
    return None


def _saved_retry():
    return Response(
        "Your story was saved. The backup is incomplete. Retry to finish the backup.",
        status_code=503, headers={"Cache-Control": "private, no-store"}, media_type="text/plain",
    )


def _submission_failure(request):
    if request is not None and getattr(request.state, "story_saved", False):
        return _saved_retry()
    if request is not None and getattr(request.state, "story_unavailable", False):
        return Response(
            "Story submission is temporarily unavailable.", status_code=503,
            headers={"Cache-Control": "private, no-store"}, media_type="text/plain",
        )
    return denied()


def _save_proposal(request, proposal, *, deduplicate=False, scope=None):
    """Recheck after the potentially slow read and before touching even a cached row."""
    scope = scope or archive_scope.current_scope()
    snapshot = _main_mod._load_annotations()
    if not isinstance(snapshot, dict) or snapshot.get("unavailable"):
        return False
    if not isinstance(snapshot.get("annotations"), dict):
        return False
    if _main_mod.DATA_SOURCE == "postgres" and (scope is None or scope.mode != "scoped"):
        return False
    with archive_scope.mutation_scope(request, target_scope=scope) as authorized:
        if not authorized or proposal.get("status") not in ("pending", "pending_unverified"):
            return False
        # Confirmation edits replace their row and list in this private mapping.
        annotations = {**snapshot, "annotations": snapshot["annotations"].copy()}
        if scope is not None and scope.mode != "open":
            if not _contributions.pending_allowed(scope, {**proposal, "annotation_type": proposal["type"]}):
                return False
            if proposal["type"] == "story":
                from app import supabase_data
                from app.person_routes import _comment_limited, _save_pending_story

                if _comment_limited(request, scope.community["id"]):
                    return False
                viewer = getattr(scope, "viewer", None)
                story = {k: v for k, v in proposal.items() if k not in {"confidence", "reason", "confirmations"}}
                story["author"] = "Anonymous"
                if story["status"] == "pending":
                    if not viewer or viewer.email != story["submitted_by"]:
                        return False
                    story["user_id"] = viewer.id
                try:
                    db = supabase_data.get_supabase_client()
                    if db is None:
                        request.state.story_unavailable = True
                        return False
                    session = request.scope.get("session", {})
                    retry_key = session.get("story_backup")
                    if retry_key and not getattr(request.state, "from_draft", False):
                        # Match the entire attributed submission, never just its text.
                        previous = db.table("annotations").select("*").eq("annotation_id", retry_key).execute()
                        if getattr(previous, "error", None) or len(previous.data) != 1:
                            request.state.story_unavailable = True
                            return False
                        prior = previous.data[0]["data"]
                        candidate = dict(story, annotation_id=retry_key, submitted_at=prior["submitted_at"])
                        # Moderation may have changed since the insert. Never resubmit
                        # the same contribution under a fresh key in that case.
                        if all(prior.get(k) == story.get(k) for k in (
                            "community_id", "community_slug", "target_type", "target_id",
                            "type", "value", "submitted_by", "user_id",
                        )):
                            if prior != candidate:
                                request.state.story_saved = True
                                return False
                            story = candidate
                    key = story["annotation_id"]
                    confirmed = key in (retry_key, session.get("completed_draft"))
                    if not _save_pending_story(db, story, scope, confirmed_retry=confirmed):
                        archive_scope.retire_membership(scope)
                        return False
                    if story["target_type"] == "photo" or _main_mod.DATA_SOURCE == "json":
                        try:
                            if not _record_pending_backup(key, story):
                                raise ValueError("Backup conflict")
                            if _main_mod.DATA_SOURCE == "json":
                                snapshot["annotations"][key] = story
                        except Exception:
                            logger.warning("Confirmed story needs backup repair: %s", key)
                            request.state.story_saved = True
                            session["story_backup"] = key
                            return False
                        if retry_key == key:
                            session.pop("story_backup", None)
                    return True
                except Exception as exc:
                    if isinstance(exc, (AttributeError, NotImplementedError)) or getattr(exc, "code", None) in {
                        "PGRST202", "42883"
                    }:
                        request.state.story_unavailable = True
                    logging.warning("Could not verify pending story submission")
                    return False
        rows = annotations["annotations"]
        ann_id = _record_confirmation(rows, proposal) if deduplicate else None
        if ann_id is None:
            ann_id = proposal["annotation_id"]
            rows[ann_id] = proposal
        if "community_id" in proposal:
            try:
                if not _main_mod._save_annotations(
                    annotations, changed_id=ann_id, previous=snapshot["annotations"].get(ann_id)
                ):
                    return False
            except Exception:
                logging.warning("Could not verify pending annotation persistence")
                return False
            if _main_mod.DATA_SOURCE == "json":
                snapshot["annotations"][ann_id] = rows[ann_id]
        else:
            _main_mod._save_annotations(annotations)
        return True


def _submit_pending_annotation(sess, user, request=None) -> Response | None:
    """Keep a verified login even when the separate draft submission fails."""
    from types import SimpleNamespace

    from app.archive_account import has_account
    from app.archive_visibility import visible
    from app.supabase_data import get_community_by_slug

    pending = annotation_drafts.load(sess)
    email = user.get("email") if isinstance(user, dict) else getattr(user, "email", None)
    if not isinstance(pending, dict) or not pending or not isinstance(email, str) or not email.strip():
        return denied()
    viewer = _main_mod.User.from_session(user) if isinstance(user, dict) else user
    if not has_account(viewer):
        return denied()
    sess["auth"] = {"id": viewer.id, "email": viewer.email}

    # OAuth is unprefixed and the password request's scope predates sign-in.
    # Check visibility before resolving membership or looking up the target.
    slug = pending.get("community_slug")
    if slug:
        community = get_community_by_slug(slug)
        if (
            not visible(community, viewer, "")
            or community.get("slug") != slug
            or community.get("id") != pending.get("community_id")
        ):
            return denied()
        archive_scope.observe_visibility(slug, community)
        state = SimpleNamespace(community=community, community_slug=slug)
        scope = archive_scope.scope_for(SimpleNamespace(state=state))
        scope.viewer = viewer
        if scope.mode != "scoped" or not _contributions.pending_allowed(scope, pending):
            return denied()
    else:
        scope = _contributions.original_scope(request, pending)
        if scope is None or scope.mode != "open":
            return denied()

    # The insert can commit before its reply is lost. Reuse its key on retry.
    ann_id = pending["annotation_id"]

    proposal = {
        **_contributions.provenance(scope),
        "annotation_id": ann_id,
        "type": pending.get("annotation_type", "name_suggestion"),
        "target_type": pending.get("target_type", "identity"),
        "target_id": pending.get("target_id", ""),
        "value": pending.get("value", "").strip(),
        "confidence": pending.get("confidence", "likely"),
        "reason": pending.get("reason", "").strip(),
        "submitted_by": email,
        "submitted_at": pending["submitted_at"],
        "status": "pending",
        "reviewed_by": None,
        "reviewed_at": None,
    }
    try:
        request.state.from_draft = True
        saved = _save_proposal(request, proposal, scope=scope)
    except Exception:
        logger.warning("Could not confirm contribution after sign-in")
        saved = False
    if saved is not True:
        if getattr(request.state, "story_saved", False):
            return _saved_retry()
        return Response(
            "We couldn't confirm your submission. Your draft is still in this session.",
            status_code=503,
            media_type="text/plain",
            headers={"Cache-Control": "private, no-store"},
        )
    sess["completed_draft"] = sess.pop("pending_annotation")
    return None


@rt("/api/annotations/guest-submit")
def post(
    target_type: str,
    target_id: str,
    annotation_type: str,
    value: str,
    confidence: str = "likely",
    reason: str = "",
    request=None,
):
    """Save an annotation as anonymous guest. No auth required."""
    if not value or not value.strip():
        return Response(
            to_xml(_main_mod.toast("Please provide a value.", "warning")),
            status_code=400,
            headers={"HX-Reswap": "beforeend", "HX-Retarget": "#toast-container"},
        )

    ann_id = str(uuid.uuid4())

    proposal = {
        **_contributions.provenance(),
        "annotation_id": ann_id,
        "type": annotation_type,
        "target_type": target_type,
        "target_id": target_id,
        "value": value.strip(),
        "confidence": confidence,
        "reason": reason.strip() if reason else "",
        "submitted_by": "anonymous",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending_unverified",
        "reviewed_by": None,
        "reviewed_at": None,
    }
    session = request.scope.get("session", {})
    key = session.get("pending_annotation") or session.get("completed_draft")
    draft = annotation_drafts.load(session if "pending_annotation" in session else {"pending_annotation": key})
    if key and draft is None:
        return Response("Draft storage is unavailable.", status_code=503)
    if draft and all(draft.get(k) == v for k, v in {
        **_contributions.provenance(), "target_type": target_type, "target_id": target_id,
        "annotation_type": annotation_type, "value": value, "reason": reason, "confidence": confidence,
    }.items()):
        proposal.update(annotation_id=draft["annotation_id"], submitted_at=draft["submitted_at"])
        request.state.from_draft = True
    if not _save_proposal(request, proposal):
        return _submission_failure(request)

    if draft and draft["annotation_id"] == proposal["annotation_id"]:
        session["completed_draft"] = draft["annotation_id"]
        session.pop("pending_annotation", None)

    # Clear the modal and show toast
    return Response(
        to_xml(
            Div(
                _main_mod.toast("Thanks! Your suggestion is pending admin review.", "success"),
                id="guest-or-login-modal",
                hx_swap_oob="true",
            )
        ),
        headers={"HX-Retarget": "#guest-or-login-modal", "HX-Reswap": "innerHTML"},
    )


@rt("/api/annotations/stash-and-login")
def post(
    target_type: str,
    target_id: str,
    annotation_type: str,
    value: str,
    confidence: str = "likely",
    reason: str = "",
    sess=None,
):
    """Show login only after confirming a durable draft."""
    if sess is None or not annotation_drafts.stash(
        sess, {
            **_contributions.provenance(),
            "target_type": target_type,
            "target_id": target_id,
            "annotation_type": annotation_type,
            "value": value,
            "confidence": confidence,
            "reason": reason,
        }
    ):
        return Response("Draft storage is unavailable. Keep your text and retry.", status_code=503,
                        headers={"Cache-Control": "private, no-store"})

    google_url = _main_mod.get_oauth_url("google")

    return Div(
        Div(
            H2("Sign in to save", cls="text-xl font-bold text-white"),
            Button(
                "X",
                cls="text-slate-400 hover:text-white text-xl font-bold",
                **{"_": "on click set #guest-or-login-modal's innerHTML to ''"},
                type="button",
                aria_label="Close",
            ),
            cls="flex justify-between items-center mb-4 pb-2 border-b border-slate-700",
        ),
        Div(
            P("Your suggestion:", cls="text-slate-500 text-xs"),
            P(f'"{value}"', cls="text-slate-300 text-sm font-medium"),
            cls="bg-slate-700/50 rounded p-3 mb-4",
        ),
        Form(
            Div(
                Label("Email", fr="guest-email", cls="block text-sm mb-1 text-slate-300"),
                Input(
                    type="email",
                    name="email",
                    id="guest-email",
                    required=True,
                    cls="w-full p-2 rounded bg-slate-700 text-white border border-slate-600",
                ),
                cls="mb-4",
            ),
            Div(
                Label("Password", fr="guest-password", cls="block text-sm mb-1 text-slate-300"),
                Input(
                    type="password",
                    name="password",
                    id="guest-password",
                    required=True,
                    cls="w-full p-2 rounded bg-slate-700 text-white border border-slate-600",
                ),
                cls="mb-4",
            ),
            Button(
                "Sign in & submit",
                type="submit",
                cls="w-full p-2 bg-blue-600 hover:bg-blue-700 rounded text-white font-medium",
            ),
            Div(id="guest-login-error", cls="text-red-400 text-sm mt-2"),
            hx_post=f"{_contributions.prefix()}/api/annotations/login-and-submit",
            hx_target="#guest-login-error",
            hx_swap="innerHTML",
        ),
        # Google OAuth divider + button
        Div(
            Div(cls="flex-grow border-t border-slate-600"),
            Span("or", cls="px-4 text-slate-500 text-sm"),
            Div(cls="flex-grow border-t border-slate-600"),
            cls="flex items-center my-4",
        )
        if google_url
        else None,
        A(
            NotStr(
                '<svg viewBox="0 0 24 24" width="18" height="18" xmlns="http://www.w3.org/2000/svg"><path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z" fill="#4285F4"/><path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/><path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/><path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/></svg>'
            ),
            Span("Sign in with Google"),
            href=google_url or "#",
            style="display: flex; align-items: center; gap: 12px; padding: 0 16px; height: 40px; "
            "background: white; border: 1px solid #dadce0; border-radius: 4px; cursor: pointer; "
            "font-family: 'Roboto', Arial, sans-serif; font-size: 14px; color: #3c4043; "
            "font-weight: 500; text-decoration: none; justify-content: center; width: 100%;",
        )
        if google_url
        else None,
        Div(
            P(
                "No account? ",
                A("Sign up with invite code", href="/signup", cls="text-blue-400 hover:underline"),
                cls="text-sm text-slate-400",
            ),
            cls="mt-4 text-center",
        ),
        cls="bg-slate-800 rounded-lg shadow-2xl max-w-md w-full p-4 sm:p-8 relative border border-slate-700",
    )


@rt("/api/annotations/login-and-submit")
async def post(email: str, password: str, sess, request=None):
    """Authenticate and submit the stashed annotation."""
    user, error = await _main_mod.login_with_supabase(email, password)
    if error:
        return error
    failure = _main_mod._submit_pending_annotation(sess, user, request=request)
    if failure is not None:
        return failure
    return Response("", headers={"HX-Refresh": "true"})


@rt("/my-contributions")
def get(request=None, sess=None):
    """User's contribution history — annotations AND uploads."""
    from app.archive_account import account_scope, has_account, owns_annotation, owns_upload

    denied = _main_mod._check_login(sess)
    if denied:
        return RedirectResponse("/login", status_code=303)

    user = _main_mod.get_current_user(sess)
    scope = account_scope()
    if not user or (scope and (not _main_mod.is_auth_enabled() or not has_account(user))):
        return RedirectResponse("/login", status_code=303)

    community_slug = getattr(request.state, "community_slug", "rhodes") if request else "rhodes"
    nav_prefix = _main_mod.community_url_prefix(community_slug)

    # --- Annotation contributions ---
    annotations = _main_mod._load_annotations()["annotations"].values()
    if scope:
        my_anns = [
            a for a in annotations
            if owns_annotation(scope, user, a)
            and (a.get("target_type") != "photo" or _contributions.belongs(scope, a))
        ]
        my_anns = _contributions.filter_photo_origins(scope, my_anns)
    else:
        my_anns = [a for a in annotations if a.get("submitted_by") == user.email]
    my_anns.sort(key=lambda a: a.get("submitted_at", ""), reverse=True)

    ann_rows = []
    ann_stats = {"pending": 0, "approved": 0, "rejected": 0}
    for a in my_anns:
        status = a.get("status")
        if status not in ("pending", "pending_unverified", "approved", "rejected"):
            continue
        if status in ann_stats:
            ann_stats[status] += 1
        status_cls = {
            "pending": "text-amber-400 bg-amber-900/30",
            "pending_unverified": "text-amber-400 bg-amber-900/30",
            "approved": "text-emerald-400 bg-emerald-900/30",
            "rejected": "text-red-400 bg-red-900/30",
        }.get(status, "text-slate-400 bg-slate-800")

        ann_rows.append(
            Div(
                Div(
                    Span(a["type"].replace("_", " ").title(), cls="text-sm font-medium text-white"),
                    Span(status.upper(), cls=f"text-xs px-3 py-1 rounded ml-2 {status_cls}"),
                    cls="flex items-center",
                ),
                P(f'"{a["value"]}"', cls="text-sm text-slate-300 mt-1"),
                P(f"Submitted {a.get('submitted_at', '')[:10]}", cls="text-xs text-slate-500"),
                cls="bg-slate-800 rounded-lg p-4 border border-slate-700",
            )
        )

    # --- Upload contributions ---
    uploads = _main_mod._load_pending_uploads().get("uploads", {}).values()
    if scope:
        my_uploads = [u for u in uploads if owns_upload(scope, user, u)]
    else:
        my_uploads = [
            u for u in uploads if u.get("uploader_email") == user.email or u.get("uploaded_by") == user.email
        ]
    my_uploads.sort(key=lambda u: u.get("submitted_at", ""), reverse=True)

    upload_rows = []
    upload_stats = {"pending": 0, "approved": 0, "rejected": 0, "staged": 0, "processed": 0}
    for u in my_uploads:
        status = u.get("status", "pending")
        if status in upload_stats:
            upload_stats[status] += 1
        status_cls = {
            "pending": "text-amber-400 bg-amber-900/30",
            "staged": "text-amber-400 bg-amber-900/30",
            "approved": "text-emerald-400 bg-emerald-900/30",
            "processed": "text-emerald-400 bg-emerald-900/30",
            "rejected": "text-red-400 bg-red-900/30",
        }.get(status, "text-slate-400 bg-slate-800")

        file_count = u.get("file_count", len(u.get("files", [])))
        source = u.get("source", "Upload")
        upload_rows.append(
            Div(
                Div(
                    Span(f"{file_count} photo{'s' if file_count != 1 else ''}", cls="text-sm font-medium text-white"),
                    Span(status.upper(), cls=f"text-xs px-3 py-1 rounded ml-2 {status_cls}"),
                    cls="flex items-center",
                ),
                P(f"Source: {source}", cls="text-sm text-slate-300 mt-1") if source else None,
                P(f"Submitted {u.get('submitted_at', '')[:19].replace('T', ' ')}", cls="text-xs text-slate-500"),
                cls="bg-slate-800 rounded-lg p-4 border border-slate-700",
            )
        )

    # --- Summary stats ---
    total_anns = len(my_anns)
    total_uploads = len(my_uploads)
    summary = Div(
        Div(
            Div(
                P(str(total_anns), cls="text-2xl font-bold text-white"),
                P("Name Suggestions", cls="text-xs text-slate-400"),
                cls="text-center",
            ),
            Div(
                P(str(ann_stats["approved"]), cls="text-2xl font-bold text-emerald-400"),
                P("Approved", cls="text-xs text-slate-400"),
                cls="text-center",
            ),
            Div(
                P(str(ann_stats["pending"]), cls="text-2xl font-bold text-amber-400"),
                P("Pending", cls="text-xs text-slate-400"),
                cls="text-center",
            ),
            Div(
                P(str(total_uploads), cls="text-2xl font-bold text-white"),
                P("Photos Uploaded", cls="text-xs text-slate-400"),
                cls="text-center",
            ),
            cls="grid grid-cols-4 gap-4 mb-6",
        ),
        cls="bg-slate-800/50 rounded-lg p-4 border border-slate-700 mb-6",
    )

    # --- Sections ---
    sections = [summary]

    if ann_rows:
        sections.append(H2("Name Suggestions", cls="text-lg font-semibold text-white mb-3"))
        sections.append(Div(*ann_rows, cls="space-y-3 mb-6"))

    if upload_rows:
        sections.append(H2("Photo Uploads", cls="text-lg font-semibold text-white mb-3"))
        sections.append(Div(*upload_rows, cls="space-y-3 mb-6"))

    if not ann_rows and not upload_rows:
        sections.append(
            Div(
                P("No contributions yet.", cls="text-slate-400 text-lg"),
                P(
                    "Here's how to get started:",
                    cls="text-sm text-slate-500 mt-2 mb-4",
                ),
                Div(
                    A(
                        "Browse Photos",
                        href=f"{nav_prefix}/?section=photos",
                        cls="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-500 text-sm",
                    ),
                    A(
                        "Compare Faces",
                        href=f"{nav_prefix}/tools/compare" if scope else "/tools/compare",
                        cls="px-4 py-2 bg-slate-700 text-white rounded-lg hover:bg-slate-600 text-sm",
                    ),
                    A(
                        "Help Identify",
                        href=f"{nav_prefix}/?section=skipped",
                        cls="px-4 py-2 bg-amber-700 text-white rounded-lg hover:bg-amber-600 text-sm",
                    ),
                    cls="flex gap-3 justify-center",
                ),
                cls="text-center py-12",
            )
        )

    return Title("My Contributions — Rhodesli"), Div(
        Div(
            H1("My Contributions", cls="text-2xl font-bold text-white"),
            cls="mb-6",
        ),
        *sections,
        cls="max-w-3xl mx-auto p-6",
    )


@rt("/activity")
def get(sess=None):
    """
    Public activity feed showing recent identifications and contributions.
    Shows what's happening in the archive — motivates contributors.
    """
    actions = _contributions.public_activity() if archive_scope.current_scope() else _main_mod._load_activity_feed(limit=50)

    rows = []
    for a in actions:
        action_type = a.get("type") or "unknown"
        description = a.get("description") or "Activity updated"
        timestamp = a.get("timestamp") or ""
        icon = {
            "MERGE": "🔗",
            "CONFIRM": "✓",
            "RENAME": "✏️",
            "SKIP": "⏭",
            "annotation_approved": "📝",
        }.get(action_type, "•")

        rows.append(
            Div(
                Span(icon, cls="text-lg mr-2"),
                Span(description, cls="text-sm text-slate-300"),
                Span(timestamp[:10], cls="text-xs text-slate-500 ml-auto"),
                cls="flex items-center gap-2 py-2 border-b border-slate-800",
            )
        )

    if not rows:
        rows = [
            Div(
                P("No activity yet. Be the first to identify someone!", cls="text-slate-400 text-center py-12"),
            )
        ]

    return Title("Activity — Rhodesli"), Div(
        Div(
            H1("Recent Activity", cls="text-2xl font-bold text-white"),
            A("Back to Archive", href=f"{_contributions.prefix()}/", cls="text-sm text-indigo-400 hover:text-indigo-300"),
            cls="flex items-center justify-between mb-6",
        ),
        Div(*rows, cls="space-y-0"),
        cls="max-w-3xl mx-auto p-6",
    )
