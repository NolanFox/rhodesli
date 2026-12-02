"""Operator-only local reading actions. Expensive work runs outside the request."""

import asyncio
from html import escape
import json
from secrets import token_hex
from urllib.parse import parse_qs, urlencode, urlsplit

from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from scripts import curator_reading as reading


def scan_options(item):
    intake = json.loads((item.bundle / "intake.json").read_text(encoding="utf-8"))
    own = {asset["asset_ref"] for asset in item.assets}
    pairs = {asset["pair_ref"] for asset in item.assets if asset.get("pair_ref")}
    return [asset for asset in intake["assets"] if asset["asset_ref"] in own or asset.get("pair_ref") in pairs]


def reading_panel(item, csrf, return_to):
    from scripts.curator_evidence_ui import _hidden, _operator_fields, _option

    fields = _operator_fields(item, csrf) + _hidden("return_to", return_to)
    scanned_side = parse_qs(urlsplit(return_to).query).get("side", [item.primary["asset_ref"]])[0]
    query = escape(urlencode({"b": item.batch_id, "p": item.photo_id, "source_ref": scanned_side, "return_to": return_to}), quote=True)
    manual = f'<p><a class="button secondary" href="/curator-reading/handwriting?{query}">Transcribe handwriting</a></p>'
    actions = []
    if reading.has_ocr():
        options = "".join(_option(row["asset_ref"], f"{row['path']} ({row['side']})",
                                  selected=row["asset_ref"] == scanned_side) for row in scan_options(item))
        languages = "".join(_option(tag, name, selected=tag == "en-US") for tag, name in reading.LANGUAGES.items())
        actions.append(f'<form method="post" action="/curator-reading/scan">{fields}'
                       f'<label>Scan to read<select name="source_ref">{options}</select></label>'
                       f'<label>Printed language<select name="language">{languages}</select></label>'
                       '<button class="button secondary">Read text on this scan</button></form>')
        actions.append(f'<p><a href="/curator-reading/area?{query}">Compare a printed area</a></p>')
    if reading.has_model():
        lines = reading.reviewed_inscriptions(item)
        if lines:
            options = "".join(_option(str(r["decision"]["revision"]), r["decision"]["reviewed_text"][:95])
                              for r in lines)
            actions.append(f'<form method="post" action="/curator-reading/questions">{fields}'
                           f'<label>Reviewed inscription<select name="revision">{options}</select></label>'
                           '<div class="inline"><button class="button secondary">Draft custodian questions</button>'
                           '<button class="button secondary" formaction="/curator-reading/translation">Translate to English</button></div></form>')
        elif actions:
            actions.append("<p>Accept a transcription to draft questions from its wording.</p>")
    if not actions:
        return manual
    return (manual + '<details class="reading-tools"><summary>Read text and find clues</summary>'
            + "".join(actions) + '</details>')


def _handwriting_source(request, values):
    from scripts.curator_evidence_ui import _item, _source_id

    item = _item(request, values)
    if item is None:
        raise ValueError("Scan unavailable.")
    ref = values.get("source_ref", "")
    asset = next((asset for asset in scan_options(item) if asset["asset_ref"] == ref), None)
    if asset is None:
        raise ValueError("Choose this scan or its paired side.")
    desk = request.app.state.desk
    source = desk.find(item.batch_id, _source_id(item, ref))
    original = desk.original(source, ref) if source else None
    if original is None:
        raise ValueError("The scan could not be verified against its intake digest.")
    return item, source, asset, original


def _pixel_values(values, fields):
    numbers = tuple(values.get(field, "") for field in fields)
    if not all(isinstance(part, str) and part.isascii() and part.isdecimal() and len(part) <= 8 for part in numbers):
        raise ValueError("Enter whole-number displayed pixel bounds.")
    return tuple(map(int, numbers))


def _handwriting_page(item, asset, size, csrf, return_to, *, draft=None, error=""):
    from scripts.curator_desk_ui import shell
    from scripts.curator_evidence_ui import _hidden, _operator_fields
    from scripts.curator_regions_ui import COORDINATES, box_picker

    draft = draft or {}

    def typed(field, fallback=""):
        value = draft.get(field, fallback)
        return escape(value if isinstance(value, str) else fallback, quote=True)

    asset_ref = asset["asset_ref"]
    preview_url = "/curator-reading/handwriting-image?" + urlencode({
        "b": item.batch_id, "p": item.photo_id, "source_ref": asset_ref, "digest": asset["sha256"],
    })
    fields = (_operator_fields(item, csrf) + _hidden("return_to", return_to) + _hidden("source_ref", asset_ref)
              + _hidden("digest", asset["sha256"]))
    coords = {key: draft.get(key, "") for key, _ in COORDINATES}
    picker = box_picker(size, preview_url, asset["path"], description="handwriting-bounds", prefilled=coords)
    alert = f'<p class="notice" role="alert">{escape(error)}</p>' if error else ""
    content = f'''
<link rel="stylesheet" href="/handwriting.css"><script src="/handwriting.js" defer></script>
<section class="panel region-pane handwriting-pane" aria-labelledby="handwriting-title">
<a href="{escape(return_to, quote=True)}">Return to this scan</a>
<h1 id="handwriting-title">Transcribe handwriting</h1><p>{escape(asset['path'])} · {escape(asset['side'].title())}</p>
{alert}<form method="post" action="/curator-reading/handwriting" class="stack handwriting-form" data-region-picker>
{fields}<div class="stack">
<h2>Select an area</h2><p id="handwriting-bounds">Drag around a line or enter its edges in displayed pixels. On the scan, the upper left is 0, 0.</p>
{picker}<button type="button" class="button secondary" data-inspect hidden>Preview selected area</button>
</div><div class="stack">
<h2>Read and record</h2><p data-preview-status role="status">Select and preview an area to inspect the writing.</p>
<div class="stack" data-inspection hidden>
<div class="handwriting-controls">
<label>Zoom<select data-zoom><option value="fit">Fit width</option><option value="fit2">2× fit width</option><option value="1">100% pixels</option>
<option value="1.5">150%</option><option value="2">200%</option></select></label>
<label>Contrast<select data-contrast><option value="1">Original</option><option value="1.45">High</option>
<option value="1.9">Very high</option></select></label>
<button type="button" class="button secondary" data-turn>Rotate 90° clockwise</button>
<button type="button" class="button secondary" data-reset>Reset view</button></div>
<div class="handwriting-preview" role="region" aria-label="Selected crop, scroll to inspect" tabindex="0">
<canvas data-crop role="img" aria-label="Enlarged area of the source scan"></canvas></div></div>
<label>Location on scan<input name="locator" required maxlength="400" placeholder="e.g. Lower right, two lines" value="{typed('locator')}"></label>
<label>Literal transcription<textarea name="verbatim" rows="5" maxlength="4000" dir="auto" required aria-describedby="literal-help">{typed('verbatim')}</textarea></label>
<p id="literal-help" class="muted">Keep line breaks. Use [a?] for an uncertain letter and [illegible] for an unreadable part.</p>
<div class="inline"><button type="button" class="button secondary" data-insert="[?]">Mark uncertain</button>
<button type="button" class="button secondary" data-insert="[illegible]">Mark illegible</button></div>
<label>Interpretation <span class="muted">Optional</span><textarea name="interpretation" rows="3" maxlength="4000" dir="auto">{typed('interpretation')}</textarea></label>
<label>Reader<input name="author" required maxlength="150" value="{typed('author', item.reviewer)}"></label>
<button class="button">Save transcription for review</button></div></form></section>'''
    return HTMLResponse(shell("Transcribe handwriting", content, page_assets="regions"), status_code=400 if error else 200)


def handwriting(request):
    from scripts.curator_evidence_ui import _return_path
    from scripts.curator_ocr_area import display_size

    query = request.query_params
    try:
        item, _, asset, original = _handwriting_source(request, query)
        size = display_size(original)
    except (ValueError, OSError):
        return PlainTextResponse("Choose an available still scan or its paired side.", status_code=404)
    return _handwriting_page(item, asset, size, request.app.state.csrf, _return_path(item, query.get("return_to", "")))


def handwriting_image(request):
    from scripts.curator_ocr_area import inspection_jpeg

    query = request.query_params
    try:
        _, _, asset, original = _handwriting_source(request, query)
        if query.get("digest") != asset["sha256"]:
            raise ValueError("Reopen this scan before reading its pixels.")
        names = ("x1", "y1", "x2", "y2")
        bounds = _pixel_values(query, names) if any(name in query for name in names) else None
        return Response(inspection_jpeg(original, bounds), media_type="image/jpeg")
    except (ValueError, OSError):
        return PlainTextResponse("This scan area is unavailable.", status_code=404)


def saved_crop_url(item, row):
    if reading.saved_handwriting_area(row) is None:
        return ""
    return "/curator-reading/handwriting-crop?" + urlencode({"b": item.batch_id, "p": item.photo_id, "proposal": row["id"]})


def handwriting_crop(request):
    from scripts.curator_evidence_ui import _item
    from scripts.curator_ocr_area import inspection_jpeg

    query = request.query_params
    item = _item(request, query)
    if item is not None:
        row = next((row for row in reading.evidence.list_proposals(item.bundle, item.photo_id)
                    if row["id"] == query.get("proposal")), None)
        if row is not None and (chosen := reading.saved_handwriting_area(row)):
            try:
                values = {"b": item.batch_id, "p": item.photo_id, "source_ref": row["source_asset_ref"]}
                _, source, asset, original = _handwriting_source(request, values)
                if source.photo_id == row["source_photo_id"] and asset["sha256"] == row["source_sha256"]:
                    bounds, size = chosen
                    return Response(inspection_jpeg(original, bounds, expected_size=size), media_type="image/jpeg")
            except (ValueError, OSError):
                pass
    return PlainTextResponse("The saved crop is unavailable. Return to the evidence card to open the source scan.", status_code=404)


async def save_handwriting(request):
    from scripts.curator_evidence_ui import _check_operator, _return_path, _text
    from scripts.curator_ocr_area import checked_area, display_size

    async with request.form(max_files=0, max_fields=16) as form:
        if not _check_operator(request, form):
            return PlainTextResponse("Reload the curator desk and try again.", status_code=403)
        try:
            item, source, asset, original = _handwriting_source(request, form)
            size = display_size(original)
        except (ValueError, OSError):
            return PlainTextResponse("The original scan is unavailable or has changed.", status_code=409)
        back = _return_path(item, _text(form, "return_to"))
        try:
            if _text(form, "digest") != asset["sha256"] or _pixel_values(form, ("width", "height")) != size:
                raise ValueError("The scan changed. Reopen this transcription and check its location.")
            bounds = checked_area(_pixel_values(form, ("x1", "y1", "x2", "y2")), size)
            reading.propose_handwriting(item, source, asset, bounds, size, **{
                name: _text(form, name) for name in ("locator", "verbatim", "interpretation", "author")
            })
        except ValueError as exc:
            return _handwriting_page(item, asset, size, request.app.state.csrf, back, draft=form, error=str(exc))
    return RedirectResponse(back, status_code=303)


def area(request):
    from scripts.curator_desk_ui import media_url, shell
    from scripts.curator_evidence_ui import _hidden, _item, _operator_fields, _option, _return_path, _source_id
    from scripts.curator_ocr_area import display_image
    from scripts.curator_regions_ui import box_picker

    query = request.query_params
    item = _item(request, query)
    if item is None:
        return PlainTextResponse("Scan unavailable.", status_code=404)
    ref = query.get("source_ref", "")
    asset = next((asset for asset in scan_options(item) if asset["asset_ref"] == ref), None)
    if asset is None:
        return PlainTextResponse("Choose this scan or its paired side.", status_code=400)
    desk = request.app.state.desk
    source = desk.find(item.batch_id, _source_id(item, ref))
    original = desk.original(source, ref) if source else None
    if original is None:
        return PlainTextResponse("The scan could not be verified against its intake digest.", status_code=404)
    try:
        with display_image(original) as image:
            size = image.size
    except (OSError, ValueError):
        return PlainTextResponse("This area tool requires a readable still scan.", status_code=400)
    return_to = _return_path(item, query.get("return_to", ""))
    fields = (_operator_fields(item, request.app.state.csrf) + _hidden("return_to", return_to) + _hidden("source_ref", ref))
    languages = "".join(_option(tag, name, selected=tag == "en-US") for tag, name in reading.LANGUAGES.items())
    return HTMLResponse(shell("Compare a printed area", f'''
<section class="panel region-pane">
<a href="{escape(return_to, quote=True)}">Return to this scan</a><h1>Compare a printed area</h1><p>{escape(asset['path'])}</p>
<form method="post" action="/curator-reading/area" class="stack" data-region-picker>
{fields}<p id="mark-help">Drag over a short inscription or enter its pixel bounds. Compare the whole-scan reading with a second reading enlarged from this area.</p>
{box_picker(size, media_url(source), asset["path"], description="mark-help")}
<label>Printed language<select name="language">{languages}</select></label>
<button class="button">Read both ways</button></form></section>''', page_assets="regions"))


async def start(request):
    from scripts.curator_evidence_ui import _check_operator, _item, _return_path, _source_id
    from scripts.private_curator import value

    async with request.form(max_files=0, max_fields=14) as fields:
        if not _check_operator(request, fields):
            return PlainTextResponse("Reload the curator desk and try again.", status_code=403)
        item = _item(request, fields)
        if item is None:
            return PlainTextResponse("Scan unavailable.", status_code=404)
        return_to = _return_path(item, value(fields, "return_to"))
        action = request.url.path.rsplit("/", 1)[-1]
        if action in {"scan", "area"}:
            ref = value(fields, "source_ref")
            if not any(asset["asset_ref"] == ref for asset in scan_options(item)):
                return PlainTextResponse("Choose this scan or its paired side.", status_code=400)
            source = request.app.state.desk.find(item.batch_id, _source_id(item, ref))
            if source is None:
                return PlainTextResponse("Scan unavailable.", status_code=404)
            language = value(fields, "language", "en-US")
            args = (item, source, ref, language)
            operation = (action, ref, language)
            function = reading.read_scan
            if action == "area":
                try:
                    dimensions = _pixel_values(fields, ("x1", "y1", "x2", "y2", "width", "height"))
                except ValueError as exc:
                    return PlainTextResponse(str(exc), status_code=400)
                bounds, size = dimensions[:4], dimensions[4:]
                function, args = reading.compare_scan_area, (*args, bounds, size)
                operation = (*operation, bounds, size)
        else:
            revision = value(fields, "revision")
            operation = (action, revision)
            function = reading.draft_translation if action == "translation" else reading.draft_questions
            args = (item, revision)

    previous = getattr(request.app.state, "reading_job", None)
    if previous and not previous["done"]:
        if previous["item"] != item.key or previous["operation"] != operation:
            return PlainTextResponse("A scan is being read. Try again after it finishes.", status_code=409)
        return RedirectResponse(f"/curator-reading/status/{previous['id']}", status_code=303)

    job = {"id": token_hex(16), "item": item.key, "operation": operation, "return_to": return_to, "done": False, "message": ""}
    request.app.state.reading_job = job

    async def run():
        try:
            job["message"] = await asyncio.to_thread(function, *args)
        except (ValueError, OSError) as exc:
            # Only the reading module's controlled messages may include operator-facing details.
            job["message"] = str(exc) if type(exc) is ValueError else "The local tool could not read this scan."
        except Exception:
            job["message"] = "Local reading stopped. Reopen the scan and try again."
        finally:
            job["done"] = True

    job["task"] = asyncio.create_task(run())
    return RedirectResponse(f"/curator-reading/status/{job['id']}", status_code=303)


def status(request):
    from scripts.curator_evidence_ui import _page

    job = getattr(request.app.state, "reading_job", None)
    if not job or job["id"] != request.path_params["key"]:
        return PlainTextResponse("This reading session has ended. Reopen the scan to see saved proposals.", status_code=404)
    message = job["message"] if job["done"] else "Reading on this computer…"
    back = escape(job["return_to"], quote=True)
    response = _page("Local reading", f'<p role="status">{escape(message)}</p><a href="{back}">Return to this scan</a>')
    if not job["done"]:
        response.headers["Refresh"] = "2"
    return response


def reading_routes():
    return [Route("/curator-reading/scan", start, methods=["POST"]),
            Route("/curator-reading/handwriting", handwriting),
            Route("/curator-reading/handwriting", save_handwriting, methods=["POST"]),
            Route("/curator-reading/handwriting-image", handwriting_image),
            Route("/curator-reading/handwriting-crop", handwriting_crop),
            Route("/handwriting.css", lambda request: FileResponse(reading.ASSETS / "handwriting.css", media_type="text/css")),
            Route("/handwriting.js", lambda request: FileResponse(reading.ASSETS / "handwriting.js", media_type="text/javascript")),
            Route("/curator-reading/area", area),
            Route("/curator-reading/area", start, methods=["POST"]),
            Route("/curator-reading/questions", start, methods=["POST"]),
            Route("/curator-reading/translation", start, methods=["POST"]),
            Route("/curator-reading/status/{key}", status)]
