"""Optional local review of scans with similar whole-image signatures."""

from urllib.parse import urlencode

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden, item_url, media_url, shell
from scripts.curator_similar import eligible, record, reviews, search

_PATH = "/scan-comparisons"
_STATES = {"same_scan": "Same scan", "distinct": "Distinct scans", "pending": "Unreviewed"}


def _query(item, **extra):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **extra})


def comparison_link(item):
    return f'<a href="{_PATH}?{e(_query(item))}">Find possible copies</a>'


def _picture(item, loading):
    url = e(media_url(item))
    return f'''<figure class="compare-scan">
<a href="{url}" target="_blank" rel="noopener"><img src="{url}" loading="{loading}" alt="{e(item.title)}"></a>
<figcaption><a href="{e(item_url(item, {"collection": item.collection_ref}, anchor="#photo"))}">{e(item.title)}</a></figcaption>
</figure>'''


def _card(item, candidate, head, csrf, offset, loading):
    state = _STATES[head["decision"]] if head else "Unreviewed"
    reviewer = head["reviewer"] if head and head["decision"] != "pending" else item.reviewer
    note = head["note"] if head and head["decision"] != "pending" else ""
    fields = {
        "b": item.batch_id, "p": item.photo_id, "target_batch": candidate.batch_id, "target_photo": candidate.photo_id,
        "csrf": csrf, "revision": head["revision"] if head else "", "offset": offset,
    }
    shared = "".join(hidden(key, value) for key, value in fields.items())
    undo = ('<button class="button secondary" name="action" value="undo" formnovalidate>Undo latest decision</button>'
            if head and head["decision"] != "pending" else "")
    return f'''<section class="panel"><h2>Compare scans</h2>
<div class="compare-pair">{_picture(item, loading)}{_picture(candidate, loading)}</div>
<p class="status">{state}</p>
<form action="{_PATH}" method="post" class="stack">
{shared}
<div class="inline"><button class="button" name="action" value="same_scan">Same scan</button>
<button class="button secondary" name="action" value="distinct">Distinct scans</button>{undo}</div>
<details><summary>Reviewer and note</summary><div class="stack">
<label>Reviewer<input name="reviewer" value="{e(reviewer)}" required maxlength="150"></label>
<label>Review note<textarea name="note" rows="2" maxlength="2000">{e(note)}</textarea></label></div></details>
</form></section>'''


def _offset(values):
    value = values.get("offset", "0")
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 9:
        raise HTTPException(400, "Choose a valid comparison page.")
    return int(value)


def get(request):
    from scripts.private_curator import requested_item

    desk = request.app.state.desk
    item = requested_item(desk, request.query_params)
    if item.is_companion:
        raise HTTPException(404, "Choose a photographic front from the review queue.")
    offset = _offset(request.query_params)
    matches, scanned, next_offset, suitable = search(desk, item, offset)
    heads = reviews(desk, item, [candidate for _, candidate in matches])
    cards = "".join(
        _card(item, candidate, heads.get(candidate.key), request.app.state.csrf, offset, "eager" if index == 0 else "lazy")
        for index, (_, candidate) in enumerate(matches)
    )
    if not suitable:
        empty = "<p>This scan has too little detail or could not be read for comparison.</p>"
    else:
        empty = "<p>No possible copies in this group of scans.</p>"
    more = (f'<a class="button secondary" href="{_PATH}?{e(_query(item, offset=next_offset))}">Search more scans</a>'
            if next_offset is not None else "")
    back = item_url(item, {"collection": item.collection_ref}, anchor="#photo")
    status = "Comparison review saved." if request.query_params.get("saved") == "1" else ""
    return HTMLResponse(shell("Possible copies", f'''
<style>
.compare-heading {{ padding-block: 1rem .8rem; }}
.compare-heading h1 {{ font-size: clamp(1.9rem, 4vw, 3rem); }}
.compare-pair {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }}
.compare-scan {{ min-width: 0; margin: 0; overflow-wrap: anywhere; }}
.compare-scan img {{ display: block; width: 100%; height: clamp(8rem, 27vw, 18rem); object-fit: contain; background: #26302a; }}
.compare-scan figcaption a {{ display: flex; align-items: center; min-height: 44px; }}
</style>
<div class="page-heading compare-heading"><div><a href="{e(back)}">Return to this scan</a><h1>Possible copies</h1>
<p>{e(item.title)} · {e(item.collection)}</p>
<p>Record whether the scans reproduce the same photograph.</p>
<p class="muted">Scans checked on this page: {scanned}</p></div></div>
<div class="stack">{cards or empty}{more}</div>''', message=status))


def _save(desk, form):
    from scripts.private_curator import requested_item, value

    offset = _offset(form)
    revision = value(form, "revision")
    if revision and (not revision.isascii() or not revision.isdecimal() or len(revision) > 18):
        raise ValueError("Reload the comparison before saving.")
    action = value(form, "action")
    with desk.locked():
        item = requested_item(desk, form)
        candidate = requested_item(desk, form, batch="target_batch", photo="target_photo")
        if not eligible(item, candidate):
            raise HTTPException(404, "This comparison is unavailable.")
        record(desk, item, candidate, action=action, expected=int(revision) if revision else None,
               reviewer=value(form, "reviewer") or (item.reviewer if action == "undo" else ""),
               note=value(form, "note"))
    return RedirectResponse(f"{_PATH}?{_query(item, offset=offset, saved=1)}", 303)


async def post(request):
    from scripts.private_curator import CSRF

    async with request.form(max_files=0, max_fields=12) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(_save, request.app.state.desk, form)
        except ValueError as error:
            return HTMLResponse(shell("Comparison unavailable",
                                      f'<p class="notice" role="alert">{e(str(error))}</p><a href="/">Return to review</a>'),
                                status_code=400)


def similar_routes():
    return [Route(_PATH, get), Route(_PATH, post, methods=["POST"])]
