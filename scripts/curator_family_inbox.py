"""Operator-only review of replies to the copies a family member actually received."""

from html import escape
from urllib.parse import urlencode

from starlette.responses import Response
from starlette.routing import Route

from scripts import curator_evidence as evidence
from scripts import curator_exchange as exchange
from scripts.curator_desk_ui import item_url

PATH = "/curator-evidence/family-replies"
PAGE_SIZE = 12
_JOIN = (
    " FROM feedback f JOIN approval a ON a.id = f.approval_id "
    "JOIN invite i ON i.id = f.invite_id AND i.collection_ref = a.collection_ref "
)


def url(scope, *, reviewed=False, page=1):
    params = {"collection": scope}
    if reviewed:
        params["view"] = "reviewed"
    if page > 1:
        params["page"] = page
    return PATH + "?" + urlencode(params)


def pending_links(workspace, scope, items):
    names = {item.collection_ref: item.collection for item in items}
    with exchange._db(workspace) as connection:
        if connection is None:
            return ""
        counts = connection.execute(
            "SELECT a.collection_ref, count(*)" + _JOIN +
            "WHERE f.outcome IS NULL AND (? = '' OR a.collection_ref = ?) GROUP BY a.collection_ref", (scope, scope)
        )
        links = [
            f'<a href="{escape(url(ref))}">{escape(names[ref])} · {count} pending</a>'
            for ref, count in counts if ref in names
        ]
    return '<nav class="quick-actions" aria-label="Family replies"><strong>Family replies</strong>' + "".join(links) + "</nav>" if links else ""


def inbox(request):
    from scripts.curator_evidence_ui import _feedback_cards, _hidden, _not_found, _operator_fields, _page

    desk = request.app.state.desk
    scope = request.query_params.get("collection", "")
    items = {(item.batch_id, item.photo_id): item for item in desk.items() if item.collection_ref == scope}
    if not items:
        return _not_found()
    reviewed = request.query_params.get("view") == "reviewed"
    raw_page = request.query_params.get("page", "1")
    page = int(raw_page) if raw_page.isascii() and raw_page.isdigit() and len(raw_page) < 8 else 1
    page = max(page, 1)
    totals = {False: 0, True: 0}
    rows = []
    with exchange._db(desk.workspace) as connection:
        if connection:
            totals.update(connection.execute(
                "SELECT f.outcome IS NOT NULL, count(*)" + _JOIN + "WHERE a.collection_ref = ? GROUP BY 1", (scope,)
            ).fetchall())
            page = min(page, max(1, (totals[reviewed] + PAGE_SIZE - 1) // PAGE_SIZE))
            rows = connection.execute(
                "SELECT f.*, i.recipient, a.batch_id, a.photo_id, a.caption, a.credit, a.variant, a.revoked_at" + _JOIN +
                "WHERE a.collection_ref = ? AND (f.outcome IS NOT NULL) = ? "
                "ORDER BY f.submitted_at DESC, f.id LIMIT ? OFFSET ?",
                (scope, reviewed, PAGE_SIZE, (page - 1) * PAGE_SIZE)
            ).fetchall()
    title = escape(next(iter(items.values())).collection)
    back = item_url(filters={"collection": scope})
    body = [f'<a class="back" href="{escape(back)}">Return to collection</a><h2>{title}</h2><nav aria-label="Reply status">']
    for mode, label in ((False, "Awaiting review"), (True, "Reviewed")):
        current = ' aria-current="page"' if mode == reviewed else ""
        body.append(f'<a href="{escape(url(scope, reviewed=mode))}"{current}>{label} ({totals[mode]})</a> ')
    body.append("</nav>")
    if not rows:
        body.append("<p>No reviewed replies yet.</p>" if reviewed else "<p>All family replies have been reviewed.</p>")
    for row in rows:
        item = items.get((row["batch_id"], row["photo_id"]))
        if not item:
            body.append("<p>The original scan for this reply is unavailable.</p>")
            continue
        return_to = item_url(item, {"collection": scope}, anchor="#context")
        fields = _operator_fields(item, request.app.state.csrf) + _hidden("inbox_scope", scope) + _hidden("inbox_page", str(page))
        promoted = {p["feedback_ref"] for p in evidence.list_proposals(item.bundle, item.photo_id)
                    if p["feedback_ref"]} if reviewed else set()
        copy = ""
        if row["variant"] and row["revoked_at"] is None:
            src = PATH + "/image?" + urlencode({"collection": scope, "reply": row["id"]})
            copy = f'<img loading="lazy" src="{escape(src)}" alt="Approved copy of {escape(item.display_title)}">'
        body.append(f'<section><h2><a href="{escape(return_to)}">{escape(item.display_title)}</a></h2>{copy}')
        if row["caption"]:
            body.append(f'<p><strong>Shared caption</strong> · {escape(row["caption"])}</p>')
        body.append(f'<p class="muted">{escape(row["credit"])}</p>')
        body.append(_feedback_cards([row], fields, promoted, return_to, embedded=True) + "</section>")
    for offset, label in ((page - 1, "Previous replies"), (page + 1, "More replies")):
        if 0 < offset <= (totals[reviewed] + PAGE_SIZE - 1) // PAGE_SIZE:
            body.append(f'<a href="{escape(url(scope, reviewed=reviewed, page=offset))}">{label}</a> ')
    return _page("Family replies", "".join(body))


def image(request):
    from scripts.curator_evidence_ui import _not_found, _PRIVATE

    with exchange._db(request.app.state.desk.workspace) as connection:
        row = connection.execute(
            "SELECT a.image" + _JOIN +
            "WHERE a.collection_ref = ? AND f.id = ? AND a.revoked_at IS NULL AND a.variant != ''",
            (request.query_params.get("collection", ""), request.query_params.get("reply", ""))
        ).fetchone() if connection else None
    return Response(row[0], media_type="image/jpeg", headers=_PRIVATE) if row else _not_found()


def routes():
    return [Route(PATH, inbox), Route(PATH + "/image", image)]
