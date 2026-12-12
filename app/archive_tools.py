"""Read-only views of archive tools. Private uploads and inference stay off."""

from urllib.parse import urlencode

from fasthtml.common import A, Div, H1, H2, Img, Main, Nav, P, Title
from starlette.responses import Response

from core.storage import get_photo_url


def _prefix(scope):
    from app import main

    return main.community_url_prefix((scope.community or {}).get("slug"))


def _page(scope, title, *children):
    prefix = _prefix(scope)
    return (
        Title(title),
        Div(
            Div(
                Nav(
                    A((scope.community or {}).get("name") or "Archive", href=prefix + "/", cls="font-bold"),
                    A("Photos", href=prefix + "/photos"),
                    A("Tools", href=prefix + "/tools"),
                    A("Search", href=prefix + "/tools/search"),
                    cls="flex flex-wrap items-center gap-6 py-5 text-amber-200",
                ),
                Main(
                    H1(title, cls="text-3xl font-serif mb-5"),
                    *children,
                    id="main-content",
                    tabindex="-1",
                ),
                cls="max-w-5xl mx-auto p-6",
            ),
            cls="min-h-screen bg-slate-900 text-slate-100",
        ),
    )


def _card(scope, pid, target, *, name=None):
    from app import main

    record = main._photo_cache[pid]
    filename = record.get("filename") or record.get("path", "")
    return A(
        Img(
            src=get_photo_url(filename),
            alt=f"Archive photo {filename}",
            loading="lazy",
            cls="block w-full object-contain max-h-96 rounded-lg",
        ),
        P(record.get("collection") or "Open photo", cls="py-3 text-sm"),
        href=_prefix(scope) + target,
        aria_label=name,
        cls="block rounded-xl bg-slate-800 p-3 focus-visible:ring-2",
    )


def _gallery(scope, page, tool):
    from app import main

    prefix = _prefix(scope)
    ids = [pid for pid in main._photo_cache if scope.photo(pid)]
    start = 24 * max(0, page)
    field = "photo" if tool == "estimate" else "photo_id"
    cards = []
    for position, pid in enumerate(ids[start : start + 24], start=start + 1):
        target = f"/tools/{tool}?" + urlencode({field: pid})
        cards.append(_card(scope, pid, target, name=f"Select photo {position} of {len(ids)}"))
    more = None
    if start + 24 < len(ids):
        endpoint = f"{prefix}/tools/{tool}?page={page + 1}"
        hx = (
            {"hx_get": f"{prefix}/api/estimate/photos?page={page + 1}", "hx_swap": "outerHTML"}
            if tool == "estimate"
            else {}
        )
        more = A("More photos", href=endpoint, cls="block py-4 text-amber-200", **hx)
    return Div(Div(*cards, cls="grid grid-cols-1 sm:grid-cols-3 gap-4"), more)


def estimate(scope, photo="", page=0, partial=False):
    from app import main
    from app.components.photo_analysis import _print_date

    if partial:
        return _gallery(scope, page, "estimate")
    if not photo:
        return _page(
            scope,
            "Date estimates",
            P("Choose a photograph to see its date and the source of that date.", cls="mb-6"),
            Div(_gallery(scope, page, "estimate"), id="estimate-photo-grid"),
        )
    if not scope.photo(photo):
        return Response(status_code=404)
    pid = scope.aliases.get(photo, photo)
    labels = main._load_date_labels() or {}
    date, _ = _print_date(pid, main._photo_cache[pid], labels)
    return _page(
        scope,
        "Date evidence",
        _card(scope, pid, f"/photo/{pid}"),
        H2(date.label.replace("-", "–") if date.is_estimate else date.label, cls="font-serif text-2xl mt-4"),
        P(date.source or "No documented date or estimate is available."),
        A("Choose another photo", href=_prefix(scope) + "/tools/estimate", cls="block py-4 text-amber-200"),
        Div(_gallery(scope, page, "estimate"), id="estimate-photo-grid"),
    )


def preview(scope, face_id, photo_id, person_id, page):
    from app import main
    from app.browse_routes import visible_face_entries, visible_photo_for_face

    cards = []
    if face_id and scope.face(face_id):
        photo_id = visible_photo_for_face(face_id, scope)
    if photo_id and scope.photo(photo_id):
        pid = scope.aliases.get(photo_id, photo_id)
        cards.append(_card(scope, pid, f"/photo/{pid}"))
    if person_id and scope.identity(person_id):
        record = main.load_registry().get_identity(person_id)
        if not record or record.get("merged_into"):
            return Response(status_code=404)
        entries = visible_face_entries(record, scope)
        if not entries:
            return Response(status_code=404)
        first = entries[0]
        pid = visible_photo_for_face(first if isinstance(first, str) else first["face_id"], scope)
        cards.append(
            Div(
                H2(record.get("name") or "Archive entry", cls="font-serif text-xl mb-3"),
                _card(scope, pid, f"/person/{person_id}"),
            )
        )
    return _page(
        scope,
        "Comparison workspace",
        P("Browse the original photographs. Automated comparisons and uploads are unavailable here.", cls="mb-6"),
        Div(*cards, cls="grid sm:grid-cols-2 gap-5") if cards else _gallery(scope, page, "compare"),
    )
