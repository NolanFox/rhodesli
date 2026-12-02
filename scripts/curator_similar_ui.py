"""Optional local review of scans with similar whole-image signatures."""

from hashlib import sha256
from importlib.util import find_spec
from urllib.parse import urlencode

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden, item_url, media_url, shell
from scripts.curator_evidence_ui import _return_path
from scripts.curator_similar import eligible, record, reviews, search

_PATH = "/scan-comparisons"
_STATES = {"same_scan": "Same scan", "distinct": "Distinct scans", "pending": "Unreviewed"}


def _query(item, **extra):
    return urlencode({"b": item.batch_id, "p": item.photo_id, **extra})


def comparison_link(item, back):
    return f'<a href="{_PATH}?{e(_query(item, back=back))}">Find possible copies</a>'


def _picture(item, loading):
    url = e(media_url(item))
    source = " · ".join(filter(None, (item.primary.get("custodian"), item.primary.get("date"))))
    return f'''<figure class="compare-scan">
<a href="{url}" target="_blank" rel="noopener"><img src="{url}" loading="{loading}" alt="{e(item.title)}"></a>
<figcaption><a href="{e(item_url(item, {"collection": item.collection_ref}, anchor="#photo"))}" target="_blank" rel="noopener">{e(item.display_title)}</a>
{f'<p>{e(item.title)}</p>' if item.display_title != item.title else ''}
<p>{e(source)}</p><p>{e(item.primary.get("source", ""))}</p></figcaption>
</figure>'''


def _card(item, candidate, head, csrf, offset, loading, back, manual, framed):
    state = _STATES[head["decision"]] if head else "Unreviewed"
    reviewer = head["reviewer"] if head and head["decision"] != "pending" else item.reviewer
    note = head["note"] if head and head["decision"] != "pending" else ""
    fields = {
        "b": item.batch_id, "p": item.photo_id, "target_batch": candidate.batch_id, "target_photo": candidate.photo_id,
        "csrf": csrf, "revision": head["revision"] if head else "", "offset": offset, "back": back,
    }
    if framed:
        fields["framed"] = "1"
    if manual:
        fields["manual"] = "1"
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


def _choose(desk, item, values, back):
    term = values.get("find", "").strip()[:200]
    fields = {"b": item.batch_id, "p": item.photo_id, "choose": "1", "back": back}
    search_form = f'''<form method="get" action="{_PATH}" class="stack">
{"".join(hidden(key, value) for key, value in fields.items())}
<label>Find a scan in this collection<input type="search" name="find" maxlength="200" value="{e(term)}"
placeholder="Title, filename, museum or accession"></label><button class="button">Find scans</button></form>'''
    tokens = term.casefold().split()
    def matches(other):
        haystack = " ".join((other.display_title, other.title, other.primary["asset_ref"],
                             other.primary.get("source", ""), other.primary.get("custodian", ""))).casefold()
        return all(token in haystack for token in tokens)

    candidates = sorted((other for other in desk.items() if eligible(item, other) and matches(other)),
                        key=lambda other: (other.display_title.casefold(), other.key))
    offset = _offset(values)
    rows = []
    for other in candidates[offset:offset + 30]:
        href = _query(item, target_batch=other.batch_id, target_photo=other.photo_id, back=back)
        rows.append(f'<li><a href="{_PATH}?{e(href)}">{e(other.display_title)}</a>'
                    f'<p class="muted">{e(other.title)} · {e(other.primary["asset_ref"])}</p></li>')
    pages = []
    for next_offset, label in ((offset - 30, "Previous scans"), (offset + 30, "More scans")):
        if 0 <= next_offset < len(candidates):
            query = urlencode({**fields, "find": term, "offset": next_offset})
            pages.append(f'<a href="{_PATH}?{e(query)}">{label}</a>')
    results = f'<ul>{"".join(rows)}</ul>' if rows else '<p>No other scans match this search.</p>'
    return HTMLResponse(shell("Choose another scan", f'''<section class="panel stack">
<a href="{e(back)}">Return to this scan</a><h1>Choose another scan</h1><p>Compare with {e(item.display_title)}</p>
{search_form}{results}<nav class="quick-actions">{"".join(pages)}</nav></section>'''))


def get(request):
    from scripts.private_curator import requested_item

    desk = request.app.state.desk
    item = requested_item(desk, request.query_params)
    if item.is_companion:
        raise HTTPException(404, "Choose a photographic front from the review queue.")
    values = request.query_params
    back = _return_path(item, values.get("back", "")).split("#", 1)[0] + "#photo"
    if values.get("choose") == "1":
        return _choose(desk, item, values, back)
    offset = _offset(values)
    manual = "target_batch" in values or "target_photo" in values
    framed = values.get("framed") == "1" and not manual
    detail_available = find_spec("cv2") is not None
    if framed and not detail_available:
        raise HTTPException(400, "The local print-detail matcher is unavailable. Use the ordinary scan search.")
    next_offset = None
    progress = ""
    catalog = ""
    method = {"framed": "1"} if framed else {}
    if manual:
        candidate = requested_item(desk, values, batch="target_batch", photo="target_photo")
        if not eligible(item, candidate):
            raise HTTPException(404, "Choose another front or single scan with different bytes in this collection.")
        matches = [(None, candidate)]
        description = "You selected these two scans."
        empty = ""
    else:
        candidates = [other for other in desk.items() if eligible(item, other)]
        inventory = [f'{other.key} {other.primary["sha256"]}' for other in candidates]
        catalog = sha256("\n".join(inventory).encode()).hexdigest()
        if values.get("catalog", catalog) != catalog:
            restart = _query(item, back=back, **method)
            return HTMLResponse(shell("Collection changed", f'<p>The collection changed during this search.</p>'
                                      f'<a href="{_PATH}?{e(restart)}">Restart the scan search</a>'), status_code=409)
        matches, scanned, next_offset, suitable = search(desk, item, offset, framed=framed, candidates=candidates)
        progress = (f'<p class="muted" data-scan-progress data-checked="{offset + scanned}" '
                    f'data-total="{len(candidates)}" aria-live="polite">Checked {offset + scanned} of '
                    f'{len(candidates)} scans in this collection.</p>') if suitable else ""
        description = f"Scans checked on this page: {scanned}"
        if framed:
            description += " · Comparing printed details across crops and mounts"
        empty = ("<p>No possible copies in this group of scans.</p>" if suitable else
                 "<p>This scan has too little detail or could not be read for comparison.</p>")
    heads = reviews(desk, item, [candidate for _, candidate in matches])
    cards = "".join(
        _card(item, candidate, heads.get(candidate.key), request.app.state.csrf, offset,
              "eager" if index == 0 else "lazy", back, manual, framed)
        for index, (_, candidate) in enumerate(matches)
    )
    more = (f'<a class="button secondary" data-scan-next href="{_PATH}?'
            f'{e(_query(item, offset=next_offset, back=back, catalog=catalog, **method))}">Search more scans</a>'
            '<button class="button secondary" type="button" data-scan-continue hidden>Search remaining scans</button>'
            if next_offset is not None else "")
    wider = ""
    if not manual and detail_available:
        other = _query(item, back=back) if framed else _query(item, back=back, framed="1")
        label = "Find similarly framed scans" if framed else "Search for cropped or mounted prints"
        wider = f'<a class="button secondary" href="{_PATH}?{e(other)}">{label}</a>'
    chooser = _query(item, choose="1", back=back)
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
<p class="muted">{description}</p><a class="button secondary" href="{_PATH}?{e(chooser)}">Choose another scan</a> {wider}</div></div>
{progress}<div class="stack" data-scan-results>{cards or empty}</div>
<div class="inline">{more}</div>''', message=status))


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
        manual = value(form, "manual") == "1"
        framed = value(form, "framed") == "1" and not manual
        record(desk, item, candidate, action=action, expected=int(revision) if revision else None,
               reviewer=value(form, "reviewer") or (item.reviewer if action == "undo" else ""),
               note=value(form, "note"), manually_selected=manual, framed=framed)
    target = {"target_batch": candidate.batch_id, "target_photo": candidate.photo_id} if manual else {}
    if framed:
        target["framed"] = "1"
    return RedirectResponse(f"{_PATH}?{_query(item, offset=offset, saved=1, back=value(form, 'back')[:3000], **target)}", 303)


async def post(request):
    from scripts.private_curator import CSRF

    async with request.form(max_files=0, max_fields=14) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(_save, request.app.state.desk, form)
        except ValueError as error:
            return HTMLResponse(shell("Comparison unavailable",
                                      f'<p class="notice" role="alert">{e(str(error))}</p><a href="/">Return to review</a>'),
                                status_code=400)


def similar_routes():
    return [Route(_PATH, get), Route(_PATH, post, methods=["POST"])]
