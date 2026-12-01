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
from scripts.curator_desk_ui import e, hidden, item_url, media_url, shell
from scripts.curator_organization import FIELDS, refile

_PAGE_SIZE = 40
_PREVIEW_SIZE = (360, 280)
_PREVIEW_DECODERS = BoundedSemaphore(2)


def _query(item, **extra):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **extra})


def organize_link(item, side=""):
    return f'<a href="/organize?{e(_query(item, side=side))}">Organize scans</a>'


def _view(values):
    raw_page = values.get("page", "0")
    return {
        "side": values.get("side", "")[:128],
        "search": values.get("search", "").strip()[:200],
        "page": int(raw_page) if len(raw_page) <= 9 and raw_page.isascii() and raw_page.isdecimal() else 0,
    }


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
    entries = [item for item in desk.items() if item.collection_ref == current.collection_ref and not item.is_companion]
    if search:
        entries = [item for item in entries if any(search.casefold() in (value or "").casefold() for value in
                   [item.display_title, item.title, *[item.primary.get(key, "") for key in FIELDS]])]
    # Keep scan positions stable when their filing labels change.
    entries.sort(key=lambda item: (not search and item.key != current.key, item.batch_id, item.title.casefold()))
    page_no = min(view["page"], max(0, (len(entries) - 1) // _PAGE_SIZE))
    visible = entries[page_no * _PAGE_SIZE:(page_no + 1) * _PAGE_SIZE]
    fields = hidden("b", current.batch_id) + hidden("p", current.photo_id) + hidden("side", side)
    saved = query.get("saved") == "1"
    selected = {current.key} if not saved and any(item.key == current.key for item in visible) else set()
    rows = "".join(_card(item, current, item.key in selected) for item in visible)
    pages = " ".join(f'<a class="button secondary" href="/organize?{e(_query(current, page=i, search=search, side=side))}">{label}</a>'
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
    back = item_url(current, {"collection": current.collection_ref}, side=side, anchor="#photo")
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
<p>{e(current.collection)} · {len(entries)} {"scan" if len(entries) == 1 else "scans"}</p></div></div>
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
    async with request.form(max_files=0, max_fields=210) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(save, request.app.state.desk, form)
        except ValueError as problem:
            return HTMLResponse(shell("Filing unavailable", f'<p>{e(problem)}</p>'
                                      '<a href="/">Return to the review queue</a>'), status_code=400)


def organization_routes():
    return [Route("/organize", get), Route("/organize", post, methods=["POST"]),
            Route("/organize/preview/{b}/{p}", preview)]
