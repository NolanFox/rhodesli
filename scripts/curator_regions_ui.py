"""Local-only curator controls for manually marking person regions."""

from pathlib import Path
from urllib.parse import urlencode

from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden, item_url, media_url, shell
from scripts.curator_regions import displayed_size, latest_revision, source_asset, update_regions


_ASSETS = Path(__file__).resolve().with_name("curator_assets")
COORDINATES = (("x1", "Left"), ("y1", "Top"), ("x2", "Right"), ("y2", "Bottom"))


def mark_link(item, asset, filters):
    if asset["side"] not in {"front", "single"}:
        return ""
    query = urlencode({**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset["asset_ref"]})
    return f'<a href="/regions?{e(query)}">Mark a person</a>'


def _position(region, size):
    width, height = size
    return (f'left:{100 * region["x1"] / width:.7f}%;top:{100 * region["y1"] / height:.7f}%;'
            f'width:{100 * (region["x2"] - region["x1"]) / width:.7f}%;'
            f'height:{100 * (region["y2"] - region["y1"]) / height:.7f}%')


def box_picker(size, image_url, label, *, description, prefilled=None, outlines=""):
    width, height = size
    prefilled = prefilled or {}
    fields = "".join(
        f'<label>{title}<input type="number" inputmode="numeric" step="1" min="0" '
        f'max="{width if key.startswith("x") else height}" name="{key}" value="{e(prefilled.get(key, ""))}" required></label>'
        for key, title in COORDINATES
    )
    return f'''{hidden("width", width)}{hidden("height", height)}
<figure class="region-figure">
<div class="region-surface" style="width:min(100%, {60 * width / height:.7f}vh)">
<img class="region-scan" src="{e(image_url)}" alt="Scan of {e(label)}" width="{width}" height="{height}" draggable="false">
{outlines}<span class="region-box region-draft" data-region-draft hidden aria-hidden="true"></span>
</div></figure>
<fieldset class="field-grid" aria-describedby="{e(description)}"><legend>Region bounds ({width} × {height} pixels)</legend>{fields}</fieldset>'''


def page(item, asset, filters, csrf, *, edit="", saved="", hint=""):
    size = displayed_size(item)
    if edit:
        candidate = item.manual_regions.get(edit)
        if not candidate or candidate["action"] == "withdrawn" or candidate["source_sha256"] != asset["sha256"]:
            raise ValueError("Choose an active mark on this scan to edit.")
        if (review := item.head(edit)) and review["state"] != "retracted":
            raise ValueError("Undo the current human review before changing this mark.")
    else:
        candidate = {}
    hints, selected = "", None
    if not edit:
        from scripts.curator_region_hints_ui import suggestions
        hints, selected = suggestions(item, asset, size, filters, csrf, hint)
        if selected:
            candidate = selected
    back = item_url(item, filters, side=asset["asset_ref"], anchor="#photo")
    pinned_fields = {
        **filters, "b": item.batch_id, "p": item.photo_id, "asset": asset["asset_ref"], "csrf": csrf,
        "digest": asset["sha256"], "revision": latest_revision(item.manual_regions),
    }
    fields = "".join(hidden(k, v) for k, v in pinned_fields.items())
    hint_fields = (hidden("hint", selected["id"]) + hidden("hint_revision", selected["revision"])) if selected else ""
    outlines, rows = [], []
    for index, region in enumerate(item.manual_regions.values(), 1):
        if region["source_sha256"] != asset["sha256"]:
            continue
        active = region["action"] != "withdrawn"
        review = item.head(region["id"])
        state = "Marked" if active else "Withdrawn"
        name = f"Mark {index}"
        if active:
            outlines.append(f'<span class="region-box" aria-hidden="true" style="{_position(region, size)}"></span>')
        if active and review and review["state"] != "retracted":
            action = '<p class="muted">Undo the current human review before withdrawing this mark.</p>'
        else:
            edit_link = (f'<a href="/regions?{e(urlencode({**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset["asset_ref"], "edit": region["id"]}))}">Edit bounds</a>' if active else "")
            action = edit_link + f'''<form action="/regions" method="post" class="stack">
{fields}{hidden("region", region["id"])}{hidden("width", size[0])}{hidden("height", size[1])}
<label>Curator<input name="operator" value="{e(item.reviewer)}" required maxlength="150"></label>
<button class="button secondary" name="action" value="{'withdraw' if active else 'restore'}">{'Withdraw mark' if active else 'Restore mark'}</button></form>'''
        coords = f'{region["x1"]}, {region["y1"]} to {region["x2"]}, {region["y2"]}'
        rows.append(f'<li><details><summary>{name} · {state}</summary><p>Pixel bounds {coords}</p>{action}</details></li>')

    message = ("Region withdrawn. The history was kept." if saved == "withdraw" else
               "Region restored. You can review it again." if saved == "restore" else "")
    title = "Edit region bounds" if edit else "Mark a person"
    submit = "Save replacement region" if edit else "Save region for review"
    curator_field = f'<label>Curator<input name="operator" value="{e(item.reviewer)}" required maxlength="150"></label>'
    save_button = f'<button class="button" name="action" value="{"replace" if edit else "propose"}">{submit}</button>'
    controls = curator_field + save_button
    detail = ('<figure id="hint-detail" class="hint-detail"><canvas width="144" height="144" data-hint-detail aria-label="Selected rectangle detail"></canvas>'
              '<figcaption>Selected area</figcaption></figure>' if selected else "")
    if selected:
        detail += curator_field + f'<div class="inline">{save_button}<a class="button secondary" href="#mark-help">Adjust rectangle</a></div>'
        controls = '<a class="button secondary" href="#hint-detail">Review adjusted area</a>'
    return HTMLResponse(shell(title, f'''
<section class="panel region-pane" aria-labelledby="mark-title">
<a href="{e(back)}">Return to this scan</a><h1 id="mark-title">{title}</h1><p>{e(asset["path"])}</p>
{hints}
<form action="/regions" method="post" class="stack" data-region-picker>
{fields}{hint_fields}{hidden("region", edit)}{detail}
<p id="mark-help">Drag over one person, or enter the edges in displayed pixels. The top-left corner is 0, 0.
{'Changing the bounds creates a replacement and keeps the prior mark in the history.' if edit else 'This creates a region for human review.'}</p>
{box_picker(size, media_url(item), asset["path"], description="mark-help", prefilled=candidate, outlines="".join(outlines))}
{controls}</form>
{f'<details class="prior-regions"><summary>Manage marked regions ({len(rows)})</summary><ul>{"".join(rows)}</ul></details>' if rows else ''}
</section>''', message=message, page_assets="regions"))


def get(request):
    from scripts.private_curator import filters_from, requested_item, value

    query = request.query_params
    item = requested_item(request.app.state.desk, query)
    try:
        asset = source_asset(item, value(query, "asset"))
        if query.get("hint_status") == "1":
            from scripts.curator_hint_jobs import progress

            return JSONResponse(progress(item, asset, value(query, "digest")))
        return page(item, asset, filters_from(query), request.app.state.csrf,
                    edit=value(query, "edit"), saved=value(query, "saved"), hint=value(query, "hint"))
    except (OSError, ValueError) as problem:
        raise HTTPException(400, str(problem) if isinstance(problem, ValueError) else "The scan is unavailable.") from None


def save(desk, form):
    from scripts.private_curator import filters_from, requested_item, value

    filters = filters_from(form)
    action, asset_ref = value(form, "action"), value(form, "asset")
    with desk.locked():
        item = requested_item(desk, form)
        asset = source_asset(item, asset_ref)
        if action == "prepare_hints":
            from scripts.curator_hint_jobs import start_locked

            start_locked(desk, item, asset, value(form, "digest"))
            query = urlencode({**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset_ref})
            return RedirectResponse(f"/regions?{query}#hint-review", 303)
        hint = value(form, "hint")
        if hint:
            from scripts.curator_region_hints import prepared, set_visibility

            if value(form, "digest") != asset["sha256"]:
                raise ValueError("Reload this scan before reviewing its suggestions.")
            displayed = displayed_size(item)
            if action in {"hide_hint", "show_hint"}:
                set_visibility(
                    item,
                    asset,
                    displayed,
                    hint,
                    hide=action == "hide_hint",
                    reviewer=value(form, "operator"),
                    revision=value(form, "hint_revision"),
                )
                query = urlencode({**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset_ref})
                return RedirectResponse(f"/regions?{query}", 303)
            current = next((r for r in prepared(item, asset, displayed) or [] if r["id"] == hint), None)
            if (
                action != "propose"
                or not current
                or current["hidden"]
                or str(current["revision"]) != value(form, "hint_revision")
            ):
                raise ValueError("This suggestion changed. Reload the scan before saving.")
        size = tuple(value(form, key) for key in ("width", "height"))
        if not all(part.isascii() and part.isdecimal() and len(part) <= 8 for part in size):
            raise ValueError("Reload this scan before editing its regions.")
        try:
            marked = update_regions(
                item, asset_ref=asset_ref, digest=value(form, "digest"), revision=value(form, "revision"),
                action=action, operator=value(form, "operator"), region_id=value(form, "region"),
                bounds=tuple(value(form, key) for key, _ in COORDINATES), size=tuple(map(int, size)), hint=hint,
            )
        except OSError:
            raise ValueError("The scan or regions ledger could not be read safely.") from None
    if action in {"propose", "replace"}:
        updated = desk.find(item.batch_id, item.photo_id)
        if updated.state != filters["state"]:
            filters["state"] = ""
        return RedirectResponse(item_url(item, {**filters, "saved": "region"}, side=asset_ref, anchor=f"#review-{marked}"), 303)
    query = urlencode({**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset_ref, "saved": action})
    return RedirectResponse(f"/regions?{query}", 303)


async def post(request):
    from scripts.private_curator import with_form

    return await with_form(request, save)


def region_routes():
    return [
        Route("/regions", get), Route("/regions", post, methods=["POST"]),
        Route("/regions.css", lambda request: FileResponse(_ASSETS / "regions.css", media_type="text/css")),
        Route("/regions.js", lambda request: FileResponse(_ASSETS / "regions.js", media_type="text/javascript")),
    ]
