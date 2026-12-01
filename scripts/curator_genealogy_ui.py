"""People lookup and explicit selection in the private curator desk."""

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

from scripts import curator_genealogy as genealogy
from scripts.curator_person_research import PATH as PERSON_PATH, person_page, research_url
from scripts.curator_desk_ui import e, hidden, options, shell
from scripts.curator_evidence_ui import _check_operator, _item, _return_path, _text


PATH = "/curator-genealogy"
LOAD_PATH = PATH + "/load"


def _back(item, candidate):
    return _return_path(item, candidate).split("#", 1)[0] + "#review"


def lookup_link(item, region, return_to):
    args = {"b": item.batch_id, "p": item.photo_id, "region": region, "return_to": _back(item, return_to)}
    return f'<a class="button secondary" href="{PATH}?{e(urlencode(args))}">Find person in GEDCOM</a>'


def person_research_link(item, region, return_to, reference):
    url = research_url(item, region, _back(item, return_to), reference)
    return f'<a class="button secondary" href="{e(url)}">Photographs and family records</a>'


def selected_record(desk, item, values):
    region, reference = values.get("person_region", ""), values.get("person_choice", "")
    if region not in item.regions or not reference:
        return None
    person = genealogy.lookup_person(desk.workspace, item.collection_ref, reference)
    return {**person, "region": region} if person else None


def confirmed_records(desk, item):
    records = {}
    for region in item.regions:
        head = item.head(region)
        if head and head["state"] == "human_confirmed":
            person = genealogy.lookup_person(desk.workspace, item.collection_ref, head["vault_person_ref"])
            if person:
                records[region] = person
    return records


def _selection_link(return_to, region, reference):
    pairs = parse_qsl(urlsplit(return_to).query)
    args = dict(pairs) | {"person_region": region, "person_choice": reference}
    return "/?" + urlencode(args) + "#review"


def _source_label(source):
    when = f" · {source['header_date']}" if source["header_date"] else ""
    return f"{source['filename']}{when} · {source['digest'][:12]}"


def _relationship(label, records):
    if not records:
        return ""
    linked = "; ".join(f"{person['name']} ({person['xref']})" for person in records[:8])
    if len(records) > 8:
        linked += " · additional links in source"
    return f"<dt>{label}</dt><dd>{e(linked)}</dd>"


def _result(item, row, return_to, region):
    facts = []
    if row["birth"]:
        facts.append(f"<dt>Birth</dt><dd>{e(row['birth'])}</dd>")
    if row["death"]:
        facts.append(f"<dt>Death</dt><dd>{e(row['death'])}</dd>")
    if row["alternate_names"]:
        facts.append(f"<dt>Other names</dt><dd>{e(', '.join(row['alternate_names'][:6]))}</dd>")
    facts.extend((_relationship("Parents listed", row["parents"]), _relationship("Partners listed", row["partners"])))
    context = (
        f"<dl>{''.join(facts)}</dl>"
        if any(facts)
        else '<p class="muted">The source lists no dates or named relatives for this record.</p>'
    )
    target = _selection_link(return_to, region, row["id"])
    return (
        f'<article class="panel"><h3>{e(row["name"])}</h3><p class="muted">{e(_source_label(row))} · {e(row["xref"])}</p>'
        f'{context}<a class="button" href="{e(target)}">Use this record</a>'
        f"{person_research_link(item, region, return_to, row['id'])}"
        f"<details><summary>Record reference</summary><p><code>{e(row['id'])}</code></p></details></article>"
    )


def _fields(item, region, return_to):
    return (
        hidden("b", item.batch_id)
        + hidden("p", item.photo_id)
        + hidden("region", region)
        + hidden("return_to", return_to)
    )


def _lookup_url(item, region, return_to, **params):
    query = {"b": item.batch_id, "p": item.photo_id, "region": region, "return_to": return_to, **params}
    return f"{PATH}?{urlencode(query)}"


def _region_name(item, region):
    return "Whole scan" if region == "photo" else f"Region {item.regions.index(region)}"


def _page(request, item, region, return_to, *, query="", digest="", status="", error=False):
    sources = genealogy.list_sources(request.app.state.desk.workspace, item.collection_ref)
    fields = _fields(item, region, return_to)
    if digest:
        source = next((entry for entry in sources if entry["digest"] == digest), None)
    else:
        source = sources[0] if sources else None
    results, overflow = [], False
    if digest and source is None:
        status, error = "This reference version is unavailable in the selected collection.", True
    if query and source:
        try:
            results, overflow = genealogy.search(
                request.app.state.desk.workspace, item.collection_ref, source["digest"], query
            )
        except ValueError as exc:
            status, error = str(exc), True
    search_form = ""
    if source:
        source_options = options([(entry["digest"], _source_label(entry)) for entry in sources], source["digest"])
        omitted = f" · {source['omitted_count']} without searchable names" if source["omitted_count"] else ""
        search_form = (
            f'<form action="{PATH}" method="get" class="stack">{fields}'
            f'<label>Reference version<select name="source">{source_options}</select></label>'
            f'<label>Person name<input name="name" value="{e(query)}" maxlength="120" required type="search"></label>'
            '<button class="button">Find people</button></form>'
            f"<details><summary>Reference details</summary><p>{source['person_count']} searchable people{omitted}. "
            f"<span>SHA-256 <code>{e(source['digest'])}</code></span></p></details>"
        )
    empty = ""
    if query and source and not error and not results:
        empty = '<p class="muted">No names match in this version. Try another spelling or enter a private vault reference.</p>'
    result_markup = ""
    if results:
        notices = (
            f"Showing {genealogy.MAX_RESULTS} matches. Add more of the name to narrow the results."
            if overflow
            else f"{len(results)} {'match' if len(results) == 1 else 'matches'}."
        )
        result_markup = f'<section class="stack"><h2>Matches</h2><p role="status">{notices}</p>'
        result_markup += "".join(_result(item, row, return_to, region) for row in results) + "</section>"
    upload = (
        f'<details id="load-reference"{" open" if not source or not source["research_indexed"] else ""}><summary>Load a GEDCOM reference</summary>'
        "<p>Choose a UTF-8 .ged export up to 8 MB for this collection. Search shows names, recorded dates and family links.</p>"
        f'<form method="post" action="{LOAD_PATH}" enctype="multipart/form-data" class="stack">{fields}'
        f'{hidden("csrf", request.app.state.csrf)}<label>GEDCOM file <input type="file" name="gedcom" '
        'accept=".ged" required></label><button class="button secondary">Load reference</button></form></details>'
    )
    edit_link = f'<a class="button secondary" href="{e(return_to)}">Return to the scan</a>'
    body = (
        f'<section class="panel narrow"><h1>Find a person</h1><p>{e(item.collection)} · {e(item.title)} · {e(_region_name(item, region))}</p>'
        f'<p>{edit_link}</p><p class="muted">Choose a record after comparing details. The photo review still needs evidence for the identification.</p>'
        f"{search_form}{empty}{upload}</section>{result_markup}"
    )
    return HTMLResponse(shell("People lookup", body, tab="review", message=status), status_code=400 if error else 200)


def lookup(request):
    values = request.query_params
    item = _item(request, values)
    region = values.get("region", "")
    if item is None or region not in item.regions:
        return PlainTextResponse("This scan or region is unavailable.", status_code=404)
    return _page(
        request,
        item,
        region,
        _back(item, values.get("return_to", "")),
        query=values.get("name", "")[:121],
        digest=values.get("source", "")[:65],
    )


async def load(request):
    async with request.form(max_fields=5, max_files=1) as form:
        if not _check_operator(request, form):
            return PlainTextResponse("Reload before loading a reference.", status_code=403)
        item = _item(request, form)
        region = _text(form, "region")
        if item is None or region not in item.regions:
            return PlainTextResponse("This scan or region is unavailable.", status_code=404)
        return_to = _back(item, _text(form, "return_to"))
        try:
            gedcom = form.get("gedcom")
            if not isinstance(gedcom, UploadFile):
                raise ValueError("Choose a local .ged export.")
            source = await run_in_threadpool(
                genealogy.import_reference,
                request.app.state.desk.workspace,
                item.collection_ref,
                gedcom.filename,
                await gedcom.read(genealogy.MAX_GEDCOM_BYTES + 1),
            )
        except (OSError, ValueError) as exc:
            message = str(exc) if isinstance(exc, ValueError) else "The reference could not be read in this workspace."
            return await run_in_threadpool(_page, request, item, region, return_to, status=message, error=True)
    return RedirectResponse(_lookup_url(item, region, return_to, source=source["digest"]), status_code=303)


def _research_styles(request):
    return FileResponse(Path(__file__).parent / "curator_assets/person-research.css", media_type="text/css")


def genealogy_routes():
    return [
        Route(PATH, lookup),
        Route(PERSON_PATH, person_page),
        Route("/curator-person-research.css", _research_styles),
        Route(LOAD_PATH, load, methods=["POST"]),
    ]
