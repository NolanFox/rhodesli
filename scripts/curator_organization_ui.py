"""Operator-only organization of related scans within a selected collection."""

from functools import lru_cache
from io import BytesIO
from threading import BoundedSemaphore
from urllib.parse import urlencode

from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from app.upload_staging import PIXEL_LIMIT
from scripts.curator_desk_ui import FILTERS, e, hidden, item_url, media_url, shell
from scripts.curator_organization import AlbumOrderConflict, FIELDS, latest_album_order_id, refile, set_album_positions
from scripts.curator_search import queue_matches

_PAGE_SIZE = 40
_PREVIEW_SIZE = (360, 280)
_PREVIEW_DECODERS = BoundedSemaphore(2)


def _query(item, **extra):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **extra})


def organize_link(item, side="", *, filters=None):
    previous = {"review_context": "1", **{f"return_{key}": filters[key] for key in FILTERS if filters.get(key)}} if filters is not None else {}
    return f'<a href="/organize?{e(_query(item, side=side, **previous))}">Organize scans</a>'


def _order_link(item, view):
    if not item.primary["album"] or item.is_companion:
        return ""
    href = "/organize/order?" + _query(item, **view)
    return f'<a class="button secondary" href="{e(href)}">Order this album</a>'


def _return_fields(values):
    if values.get("review_context") != "1":
        return {}
    return {"review_context": "1", **{
        f"return_{key}": values[f"return_{key}"][:400] for key in FILTERS if values.get(f"return_{key}")
    }}


def _view(values):
    raw_page = values.get("page", "0")
    return {
        "side": values.get("side", "")[:128],
        "search": values.get("search", "").strip()[:200],
        "page": int(raw_page) if len(raw_page) <= 9 and raw_page.isascii() and raw_page.isdecimal() else 0,
        **_return_fields(values),
    }


def _review_return(workspace, current, items, view):
    filters = {"collection": current.collection_ref}
    if view.get("review_context") == "1":
        remembered = {key: view.get(f"return_{key}", "") for key in FILTERS}
        relevant = [item for item in items if item.batch_id == current.batch_id and
                    (item.key == current.key or item.is_companion)]
        queue, _ = queue_matches(relevant, remembered, workspace)
        if any(item.key == current.key for item in queue):
            filters = remembered
    return item_url(current, filters, side=view["side"], anchor="#photo")


def _card(item, current, checked):
    detail = item_url(item, {"collection": current.collection_ref}, anchor="#photo")
    display_title = item.display_title
    summary = " · ".join([
        *([item.title] if display_title != item.title else []),
        *(item.primary[key] for key in FIELDS if item.primary.get(key)),
    ])
    return f"""<article class="filing-scan" data-filing-scan>
<label class="filing-pick">
<img class="filing-thumb" src="{e(media_url(item, "organize/preview"))}" alt="" loading="lazy" decoding="async">
<span class="filing-name"><input type="checkbox" name="selected" aria-label="Select {e(display_title)}"
value="{e(item.key)}|{item.filing_revision}"{" checked" if checked else ""}><span>{e(display_title)}</span></span>
</label>
{f'<p class="filing-summary">{e(summary)}</p>' if summary else ""}
<a class="filing-open" href="{e(detail)}" target="_blank" rel="noopener"
aria-label="Open full scan of {e(display_title)} in a new tab">Open full scan</a></article>"""


def page(desk, current, csrf, query):
    view = _view(query)
    side, search = view["side"], view["search"]
    items = desk.items()
    entries = [item for item in items if item.collection_ref == current.collection_ref and not item.is_companion]
    if search:
        entries = [item for item in entries if any(search.casefold() in (value or "").casefold() for value in
                   [item.display_title, item.title, *[item.primary.get(key, "") for key in FIELDS]])]
    # Keep scan positions stable when their filing labels change.
    entries.sort(key=lambda item: (not search and item.key != current.key, item.batch_id, item.title.casefold()))
    page_no = min(view["page"], max(0, (len(entries) - 1) // _PAGE_SIZE))
    visible = entries[page_no * _PAGE_SIZE:(page_no + 1) * _PAGE_SIZE]
    fields = (hidden("b", current.batch_id) + hidden("p", current.photo_id) + hidden("side", side)
              + "".join(hidden(key, value) for key, value in _return_fields(view).items()))
    saved = query.get("saved") == "1"
    selected = {current.key} if not saved and any(item.key == current.key for item in visible) else set()
    rows = "".join(_card(item, current, item.key in selected) for item in visible)
    pages = " ".join(f'<a class="button secondary" href="/organize?{e(_query(current, **{**view, "page": i}))}">{label}</a>'
                     for i, label in [(page_no - 1, "Previous scans"), (page_no + 1, "More scans")]
                     if 0 <= i and i * _PAGE_SIZE < len(entries))
    inputs = "".join(
        f'<label>{title}<input name="update_{field}" maxlength="400"></label>'
        for field, title in FIELDS.items() if field != "sequence"
    )
    clears = "".join(
        f'<label class="check"><input type="checkbox" name="clear" value="{field}">Clear {title.lower()}</label>'
        for field, title in FIELDS.items()
    )
    status = "Filing saved." if saved else ""
    back = _review_return(desk.workspace, current, items, view)
    if visible:
        view_fields = hidden("search", search) + hidden("page", page_no)
        layout = f"""
<form action="/organize" method="post" data-filing>{fields}{view_fields}{hidden("csrf", csrf)}
<div class="filing-layout">
<section id="filing-scans" aria-labelledby="filing-scan-title" tabindex="-1">
<h2 id="filing-scan-title">Choose scans</h2><div class="filing-grid">{rows}</div>
{f'<nav class="inline filing-pages" aria-label="More scans">{pages}</nav>' if pages else ""}</section>
<section class="panel filing-editor" id="filing-edits" aria-labelledby="filing-edit-title" tabindex="-1">
<a class="filing-return" href="#filing-scans">Return to scans</a>
<h2 id="filing-edit-title">Edit filing</h2>
<div class="stack">
<p class="compact" data-filing-count aria-live="polite">{len(selected)} selected</p>
<p class="muted compact filing-hint">Set details for all selected scans. Leave fields blank to keep their current values.</p>
<div class="filing-fields">{inputs}</div>
<details><summary>More filing options</summary><div class="stack">
<label>Album position<input name="update_sequence" inputmode="numeric" maxlength="6"></label>
<label>Curator<input name="editor" maxlength="150" value="{e(current.reviewer)}" required></label>
<fieldset><legend>Clear existing fields</legend>{clears}</fieldset>
</div></details>
<button class="button" name="action" value="save">Save filing</button>
<button class="button secondary" name="action" value="undo">Undo latest filing for selected scans</button>
</div></section></div>
<a class="button filing-edit-link" href="#filing-edits">Edit filing<span data-filing-count aria-hidden="true">{len(selected)} selected</span></a>
</form>"""
    else:
        layout = '<p class="panel">No scans match this search.</p>'
    return HTMLResponse(shell("Organize scans", f"""
<div class="page-heading filing-heading"><div>
<a href="{e(back)}">Return to this scan</a><h1>Organize scans</h1>
<p>{e(current.collection)} · {len(entries)} {"scan" if len(entries) == 1 else "scans"}</p></div>
{_order_link(current, view)}</div>
<form action="/organize" method="get" class="filing-search">{fields}
<label>Find scans<input type="search" name="search" maxlength="200" value="{e(search)}" placeholder="Source title, filename or filing"></label>
<button class="button secondary">Search collection</button></form>
{layout}""", message=status))


@lru_cache(maxsize=128)
def _preview_bytes(path, revision):
    # Cache only the small rendered derivative. The file stat invalidates it if the source changes.
    with _PREVIEW_DECODERS, Image.open(path) as source:
        if source.width * source.height > PIXEL_LIMIT:
            raise ValueError("Scan exceeds the preview size limit.")
        source.thumbnail(_PREVIEW_SIZE)
        image = ImageOps.exif_transpose(source).convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        with BytesIO() as output:
            background.save(output, "JPEG", quality=80)
            return output.getvalue()


def preview(request):
    from scripts.private_curator import requested_item

    item = requested_item(request.app.state.desk, request.path_params)
    path = item.image()
    if path and not item.is_companion:
        try:
            info = path.stat()
            content = _preview_bytes(path, (info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
        else:
            return Response(content, media_type="image/jpeg")
    raise HTTPException(404, "This scan preview is unavailable.")


def get(request):
    from scripts.private_curator import requested_item
    desk = request.app.state.desk
    item = requested_item(desk, request.query_params)
    return page(desk, item, request.app.state.csrf, request.query_params)


def _album_members(desk, current):
    album = current.primary["album"]
    if not album or current.is_companion:
        raise AlbumOrderConflict("Open a filed front scan to choose an album.")
    return [item for item in desk.items() if not item.is_companion and
            item.collection_ref == current.collection_ref and item.primary["album"] == album]


def _order_row(item):
    date = item.primary["date"]
    source = " · ".join(part for part in (item.title if item.display_title != item.title else "", date) if part)
    return f"""<li class="album-order-row">
<img src="{e(media_url(item, "organize/preview"))}" alt="" loading="lazy">
<div><strong>{e(item.display_title)}</strong>{f'<div class="muted">{e(source)}</div>' if source else ""}</div>
{hidden("item", f"{item.key}|{item.filing_revision}")}
<input name="position" inputmode="numeric" maxlength="6" pattern="[0-9]{{1,6}}"
 aria-label="Position for {e(item.title)}" placeholder="–" value="{e(item.primary.get("sequence", ""))}"></li>"""


def _album_order_page(desk, current, items, csrf, query):
    view = _view(query)
    sort_fields = {"b": current.batch_id, "p": current.photo_id, **view,
                   "album": current.primary["album"], "csrf": csrf}
    fields = "".join(hidden(name, value) for name, value in sort_fields.items())
    message = {"save": "Album order saved.", "undo": "Album order restored.",
               "unchanged": "No positions changed."}.get(query.get("saved"), "")
    back = "/organize?" + _query(current, **view)
    if len(items) > 200:
        body = '<p>This album has more than 200 scans. Edit individual positions in Organize scans.</p>'
    else:
        latest = latest_album_order_id(desk.workspace, current.collection_ref, current.primary["album"])
        undo = ""
        if latest is not None:
            undo = (hidden("undo_order", latest) + '<button class="button secondary" name="action" value="undo" '
                    'aria-label="Undo latest album order" formnovalidate>Undo latest order</button>')
        body = f"""<form class="stack" action="/organize/order" method="post">{fields}
<p>Set each scan's position. Scans may share a position. Leave a position blank to keep that scan after the numbered scans.</p>
<ol class="album-order-list">{"".join(_order_row(item) for item in items)}</ol>
<details {"" if current.reviewer.strip() else "open"}><summary>Curator</summary>
<label class="album-order-editor">Curator<input name="editor" maxlength="150" value="{e(current.reviewer)}" required></label></details>
<div class="inline album-order-actions"><button class="button" name="action" value="save">Save album order</button>{undo}</div></form>"""
    return HTMLResponse(shell("Order album", f"""
<style>
.album-order-panel {{ max-width: 54rem; margin: 1rem auto; }}
.album-order-panel h1 {{ font-size: clamp(2rem, 5vw, 3.3rem); margin-top: .6rem; }}
.album-order-list {{ list-style: none; margin: 0; padding: 0; }}
.album-order-row {{ display: grid; grid-template-columns: 4rem minmax(0, 1fr) minmax(4.5rem, 5rem);
  gap: .7rem; align-items: center; padding-block: .5rem; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }}
.album-order-row img {{ width: 4rem; height: 3.25rem; object-fit: contain; background: #26302a; border-radius: .25rem; }}
.album-order-row .muted {{ font-size: .8rem; }}
.album-order-editor {{ max-width: 18rem; }}
.album-order-actions {{ position: sticky; bottom: 0; background: var(--white); padding-block: .6rem;
  margin-inline: -.5rem; padding-inline: .5rem; border-top: 1px solid var(--line); }}
</style>
<section class="panel album-order-panel"><a href="{e(back)}">Return to Organize scans</a><h1>Order album</h1>
<p><strong>{e(current.primary["album"])}</strong> · {len(items)} {"scan" if len(items) == 1 else "scans"}</p>
{body}</section>""", message=message))


def get_order(request):
    from scripts.private_curator import requested_item

    desk = request.app.state.desk
    with desk.locked():
        current = requested_item(desk, request.query_params)
        try:
            items = _album_members(desk, current)
        except AlbumOrderConflict as problem:
            raise HTTPException(409, str(problem)) from problem
        return _album_order_page(desk, current, items, request.app.state.csrf, request.query_params)


def _save_order(desk, form):
    from scripts.private_curator import requested_item, value

    with desk.locked():
        current = requested_item(desk, form)
        album = current.primary["album"]
        if value(form, "album") != album:
            raise AlbumOrderConflict("This scan is now filed in a different album. Reload Organize scans.")
        items = _album_members(desk, current)
        raw_items, raw_positions = form.getlist("item"), form.getlist("position")
        if len(raw_items) != len(raw_positions):
            raise ValueError("Each scan needs a position field. Reload the album to try again.")
        revisions, positions = {}, {}
        for packed, position in zip(raw_items, raw_positions, strict=True):
            if not isinstance(packed, str) or not isinstance(position, str):
                raise ValueError("Choose valid position fields.")
            key, separator, revision = packed.rpartition("|")
            if not separator or not revision.isascii() or not revision.isdecimal() or len(revision) > 18 or key in revisions:
                raise ValueError("Choose each scan once.")
            revisions[key], positions[key] = int(revision), position
        action = value(form, "action")
        undo_order = None
        if action == "undo":
            target = value(form, "undo_order")
            if not target.isascii() or not target.isdecimal() or len(target) > 18:
                raise ValueError("Reload before choosing what to undo.")
            undo_order = int(target)
        elif action != "save":
            raise ValueError("Choose an album order action.")
        changed = set_album_positions(
            desk.workspace, collection_ref=current.collection_ref, album=album, items=items,
            revisions=revisions, positions=positions, editor=value(form, "editor"), undo_order=undo_order,
        )
    return RedirectResponse("/organize/order?" + _query(current, saved=action if changed else "unchanged", **_view(form)), 303)


async def post_order(request):
    from scripts.private_curator import CSRF, requested_item

    async with request.form(max_files=0, max_fields=420) as form:
        CSRF(request, form)
        desk = request.app.state.desk
        try:
            return await run_in_threadpool(_save_order, desk, form)
        except ValueError as problem:
            current = await run_in_threadpool(requested_item, desk, form)
            ordering = bool(current.primary["album"]) and not current.is_companion
            route, label = ("/organize/order", "Reload album order") if ordering else ("/organize", "Return to Organize scans")
            href = route + "?" + _query(current, **_view(form))
            return HTMLResponse(shell("Album order unavailable", f'<section class="panel narrow">'
                                      '<h1>Album order unavailable</h1>'
                                      f'<p><a href="{e(href)}">{label}</a></p></section>',
                                      message=str(problem)),
                                status_code=409 if isinstance(problem, AlbumOrderConflict) else 400)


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
        updates = None
        if action == "save" and "field" not in form:
            clears = set(form.getlist("clear"))
            if not clears <= FIELDS.keys():
                raise ValueError("Choose an organization field.")
            updates = {field: text for field in FIELDS if (text := value(form, f"update_{field}")).strip()}
            if clears & updates.keys():
                raise ValueError("To clear a field, leave its new value blank.")
            updates.update(dict.fromkeys(clears, ""))
        refile(desk.workspace, selected, field=value(form, "field"), text=value(form, "text"),
               editor=value(form, "editor"), updates=updates, undo=action == "undo")
    return RedirectResponse("/organize?" + _query(current, saved=1, **_view(form)), 303)


async def post(request):
    from scripts.private_curator import CSRF
    async with request.form(max_files=0, max_fields=225) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(save, request.app.state.desk, form)
        except ValueError as problem:
            return HTMLResponse(shell("Filing unavailable", f'<p>{e(problem)}</p>'
                                      '<a href="/">Return to the review queue</a>'), status_code=400)


def organization_routes():
    return [Route("/organize", get), Route("/organize", post, methods=["POST"]),
            Route("/organize/order", get_order), Route("/organize/order", post_order, methods=["POST"]),
            Route("/organize/preview/{b}/{p}", preview)]
