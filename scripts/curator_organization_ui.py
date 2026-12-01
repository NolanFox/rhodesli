"""Operator-only organization of related scans within a selected collection."""

from html import escape
from urllib.parse import urlencode

from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden, item_url, options, shell
from scripts.curator_organization import FIELDS, refile


def _query(item, **extra):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **extra})


def organize_link(item, side=""):
    return f'<a href="/organize?{e(_query(item, side=side))}">Organize scans</a>'


def page(desk, current, csrf, query):
    side = query.get("side", "")[:128]
    search = query.get("search", "").strip()[:200]
    try:
        page_no = max(0, int(query.get("page", 0)))
    except ValueError:
        page_no = 0
    entries = [item for item in desk.items() if item.collection_ref == current.collection_ref and not item.is_companion]
    if search:
        entries = [item for item in entries if any(search.casefold() in (value or "").casefold() for value in
                   [item.title, *[item.primary.get(key, "") for key in FIELDS]])]
    # Put the current scan first only on arrival, so the curator can refile it in one step.
    if not search:
        entries.sort(key=lambda item: item.key != current.key)
    size = 40
    page_no = min(page_no, max(0, (len(entries) - 1) // size))
    visible = entries[page_no * size:(page_no + 1) * size]
    fields = hidden("b", current.batch_id) + hidden("p", current.photo_id) + hidden("side", side)
    rows = []
    for item in visible:
        summary = " · ".join(item.primary.get(key, "") for key in FIELDS if item.primary.get(key))
        checked = " checked" if item.key == current.key else ""
        rows.append(f'<label class="check"><input type="checkbox" name="selected" '
                    f'value="{e(item.key)}|{item.filing_revision}"{checked}><span>{e(item.title)}'
                    f'{"<br><small>" + e(summary) + "</small>" if summary else ""}</span></label>')
    pages = " ".join(f'<a class="button secondary" href="/organize?{e(_query(current, page=i, search=search, side=side))}">{label}</a>'
                     for i, label in [(page_no - 1, "Previous scans"), (page_no + 1, "More scans")]
                     if 0 <= i and i * size < len(entries))
    choices = options(FIELDS.items())
    edited = '<p role="status">Filing saved.</p>' if query.get("saved") == "1" else ""
    back = item_url(current, {"collection": current.collection_ref}, side=side, anchor="#photo")
    return HTMLResponse(shell("Organize scans", f"""
<section class="panel narrow"><a href="{e(back)}">Return to this scan</a><h1>Organize scans</h1>
<p>{e(current.collection)}</p>{edited}
<form action="/organize" method="get" class="stack">{fields}
<label>Find scans<input type="search" name="search" value="{e(search)}" placeholder="Filename, album, branch or event"></label>
<button class="button secondary">Search collection</button></form>
<form action="/organize" method="post" class="stack">{fields}{hidden("csrf", csrf)}
<fieldset><legend>Choose scans</legend>{''.join(rows) or '<p>No scans match.</p>'}</fieldset>
<nav aria-label="More scans">{pages}</nav>
<label>Filing field<select name="field">{choices}</select></label>
<label>New value<input name="text" maxlength="400"></label><p class="muted">Leave blank to clear this field.</p>
<label>Curator<input name="editor" maxlength="150" value="{e(current.reviewer)}" required></label>
<div class="inline"><button class="button" name="action" value="save">Save filing</button>
<button class="button secondary" name="action" value="undo">Undo latest filing for selected scans</button></div></form></section>"""))


def get(request):
    from scripts.private_curator import requested_item
    desk = request.app.state.desk
    item = requested_item(desk, request.query_params)
    return page(desk, item, request.app.state.csrf, request.query_params)


def save(desk, form):
    from scripts.private_curator import requested_item, value

    with desk.locked():
        current = requested_item(desk, form)
        allowed = {i.key for i in desk.items() if i.collection_ref == current.collection_ref and not i.is_companion}
        selected = {}
        for packed in form.getlist("selected"):
            key, separator, rev = packed.rpartition("|") if isinstance(packed, str) else ("", "", "")
            if not separator or not rev.isdecimal() or len(rev) > 18 or key not in allowed or key in selected:
                raise ValueError("Choose scans in the current collection.")
            selected[key] = int(rev)
        action = value(form, "action")
        if action not in {"undo", "save"}:
            raise ValueError("Choose a filing action.")
        refile(desk.workspace, selected, field=value(form, "field"), text=value(form, "text"),
               editor=value(form, "editor"), undo=action == "undo")
    return RedirectResponse("/organize?" + _query(current, saved=1, side=value(form, "side")[:128]), 303)


async def post(request):
    from scripts.private_curator import CSRF
    async with request.form(max_files=0, max_fields=210) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(save, request.app.state.desk, form)
        except ValueError as problem:
            return HTMLResponse(shell("Filing unavailable", f'<p>{escape(str(problem))}</p>'
                                      '<a href="/">Return to the review queue</a>'), status_code=400)


def organization_routes():
    return [Route("/organize", get), Route("/organize", post, methods=["POST"])]
