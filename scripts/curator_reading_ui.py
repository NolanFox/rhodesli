"""Operator-only local reading actions. Expensive work runs outside the request."""

import asyncio
from html import escape
import json
from secrets import token_hex
from urllib.parse import parse_qs, urlencode, urlsplit

from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse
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
    actions = []
    if reading.has_ocr():
        scanned_side = parse_qs(urlsplit(return_to).query).get("side", [item.primary["asset_ref"]])[0]
        options = "".join(_option(row["asset_ref"], f"{row['path']} ({row['side']})",
                                  selected=row["asset_ref"] == scanned_side) for row in scan_options(item))
        languages = "".join(_option(tag, name, selected=tag == "en-US") for tag, name in reading.LANGUAGES.items())
        actions.append(f'<form method="post" action="/curator-reading/scan">{fields}'
                       f'<label>Scan to read<select name="source_ref">{options}</select></label>'
                       f'<label>Printed language<select name="language">{languages}</select></label>'
                       '<p>Use manual transcription for Greek, Hebrew, Solitreo, or uncertain handwriting.</p>'
                       '<button class="button secondary">Read text on this scan</button></form>')
        query = urlencode({"b": item.batch_id, "p": item.photo_id, "source_ref": scanned_side, "return_to": return_to})
        actions.append(f'<p><a href="/curator-reading/area?{escape(query, quote=True)}">Compare a printed area</a></p>')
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
        return ""
    return ('<details class="reading-tools"><summary>Read text and find clues</summary>'
            + "".join(actions) + '</details>')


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
                dimensions = tuple(value(fields, key) for key in ("x1", "y1", "x2", "y2", "width", "height"))
                if not all(part.isascii() and part.isdecimal() and len(part) <= 8 for part in dimensions):
                    return PlainTextResponse("Enter whole-number displayed pixel bounds.", status_code=400)
                bounds = tuple(map(int, dimensions[:4]))
                size = tuple(map(int, dimensions[4:]))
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
            Route("/curator-reading/area", area),
            Route("/curator-reading/area", start, methods=["POST"]),
            Route("/curator-reading/questions", start, methods=["POST"]),
            Route("/curator-reading/translation", start, methods=["POST"]),
            Route("/curator-reading/status/{key}", status)]
