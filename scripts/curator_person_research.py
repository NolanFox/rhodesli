"""Private, read-only person research across explicitly confirmed scans and their sources."""

from urllib.parse import urlencode, urlsplit

from starlette.responses import HTMLResponse, PlainTextResponse

from scripts import curator_genealogy as genealogy
from scripts.curator_desk_ui import e, item_url, media_url, shell
from scripts.curator_evidence import list_proposals
from scripts.curator_evidence_ui import _item

PATH = "/curator-genealogy/person"
PAGE_SIZE = 12


def research_url(item, region, return_to, person_ref, **params):
    return (
        PATH
        + "?"
        + urlencode(
            {
                "b": item.batch_id,
                "p": item.photo_id,
                "region": region,
                "return_to": return_to,
                "ref": person_ref,
                **params,
            }
        )
    )


def confirmed_scans(desk, collection_ref, person_ref):
    matches = []
    for scan in desk.items():
        if scan.collection_ref != collection_ref:
            continue
        reviews = [
            (region, head)
            for region in scan.regions
            if (head := scan.head(region))
            and head["state"] == "human_confirmed"
            and head["vault_person_ref"] == person_ref
        ]
        if reviews:
            matches.append((scan, reviews))
    return matches


def _scan(scan, reviews):
    url = item_url(scan, {"collection": scan.collection_ref}, side=scan.primary["asset_ref"], anchor="#context")
    notes = []
    for region, review in reviews:
        where = "Whole scan" if region == "photo" else f"Region {scan.regions.index(region)}"
        notes.append(f"<li><strong>{e(where)}</strong> · {e(review['reviewer'])}<p>{e(review['evidence'])}</p></li>")
    evidence = [r for r in list_proposals(scan.bundle, scan.photo_id) if r["state"] == "accepted" and r["citation"]]
    references = ""
    if evidence:
        rows = "".join(
            f"<li>{e(r['locator'])} · {e(r['citation'])}<p>{e(r['decision']['reviewed_text'])}</p></li>"
            for r in evidence
        )
        references = (
            f"<details><summary>Reviewed sources on this scan ({len(evidence)})</summary><ul>{rows}</ul></details>"
        )
    original = scan.primary
    return (
        f'<article class="panel"><img src="{e(media_url(scan, "organize/preview"))}" alt="" width="280" height="224" loading="lazy">'
        f'<h3>{e(scan.display_title)}</h3><p>{e(original["source"])}</p><p class="muted">Original file · {e(scan.title)}</p>'
        f"<h4>Identification evidence</h4><ul>{''.join(notes)}</ul>{references}"
        f'<a class="button secondary" href="{e(url)}" target="_blank" rel="noopener">Open scan and evidence in a new tab</a></article>'
    )


def _family(desk, item, person, href):
    groups = genealogy.related_records(desk.workspace, item.collection_ref, person)
    if not groups:
        return '<p class="muted">This record lists no named family links.</p>'
    entries = []
    for label, people in groups.items():
        links = []
        for relative in people:
            text = f"{e(relative['name'])} ({e(relative['xref'])})"
            links.append(
                f'<li><a class="button secondary" href="{e(href(relative["ref"]))}">{text}</a></li>'
                if relative["ref"]
                else f"<li>{text} · record unavailable</li>"
            )
        entries.append(f"<h3>{e(label)}</h3><ul>{''.join(links)}</ul>")
    return "".join(entries)


def _sources(person, load_url):
    if not person["research_indexed"]:
        return f'<p><a href="{e(load_url)}#load-reference">Load this exact GEDCOM again</a> to read its source citations.</p>'
    if not person["citations"]:
        return '<p class="muted">No source citations were recorded on this person, their names or their individual events.</p>'
    rows = []
    for citation in person["citations"]:
        where = " · ".join(e(v) for v in (citation["xref"], citation["page"]) if v)
        url = genealogy.web_citation(citation.get("url"))
        link = (
            f'<br><a href="{e(url)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">'
            f"Open source at {e(urlsplit(url).hostname)} (new tab)</a>"
            if url
            else ""
        )
        rows.append(
            f"<li><strong>{e(citation['title'] or 'Referenced source')}</strong> · {e(citation['fact'])}"
            f"{f'<br>{where}' if where else ''}{link}</li>"
        )
    return "<ul>" + "".join(rows) + "</ul>"


def person_page(request):
    from scripts.curator_genealogy_ui import _back, _lookup_url, _source_label

    values = request.query_params
    item = _item(request, values)
    region = values.get("region", "")
    if not item or region not in item.regions:
        return PlainTextResponse("This scan or region is unavailable.", status_code=404)
    desk = request.app.state.desk
    person = genealogy.lookup_person(desk.workspace, item.collection_ref, values.get("ref", ""))
    if not person:
        return PlainTextResponse("This person record is unavailable in this collection.", status_code=404)
    back = _back(item, values.get("return_to", ""))

    def href(ref, **params):
        return research_url(item, region, back, ref, **params)

    sources = genealogy.list_sources(desk.workspace, item.collection_ref)
    latest = sources[0]["digest"]
    version = "Latest loaded reference" if person["digest"] == latest else "Earlier loaded reference"
    versions = genealogy.same_pointer_versions(desk.workspace, item.collection_ref, person)
    compare = ""
    if versions:
        links = "".join(
            f'<li><a href="{e(href(v["id"]))}">{e(v["name"])} · {e(_source_label(v))}</a>'
            f"{' · latest loaded' if latest == v['digest'] else ' · earlier import'}</li>"
            for v in versions
        )
        compare = (
            f"<details><summary>Compare this pointer across imports ({len(versions)})</summary>"
            f"<p>Different exports can reuse {e(person['xref'])}. Each record keeps its own photograph confirmations.</p>"
            f"<ul>{links}</ul></details>"
        )
    matches = confirmed_scans(desk, item.collection_ref, person["id"])
    raw = values.get("page", "1")
    page = int(raw) if raw.isascii() and raw.isdecimal() and len(raw) < 9 else 1
    pages = max(1, (len(matches) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(pages, page))
    cards = "".join(_scan(*row) for row in matches[(page - 1) * PAGE_SIZE : page * PAGE_SIZE])
    pagination = ""
    if pages > 1:
        pagination += f"<p>Page {page} of {pages}</p>"
        for n, label in ((page - 1, "Previous photos"), (page + 1, "More photos")):
            if 1 <= n <= pages:
                pagination += f'<a class="button secondary" href="{e(href(person["id"], page=n))}#photos">{label}</a>'
    if not cards:
        cards = "<p>No current human confirmation links a scan in this collection to this exact record.</p>"
    years = " · ".join(
        e(f"{label} {person[key]}") for label, key in (("Born", "birth"), ("Died", "death")) if person[key]
    )
    scan_label = f"Return to {item.display_title}"
    title = (
        f'<a class="record-return" href="{e(back)}" aria-label="{e(scan_label)}">Return to scan</a><h1>{e(person["name"])}</h1>'
        f"<p>{e(item.collection)}</p><p>{version} · {e(_source_label(person))} · {e(person['xref'])}</p>"
        f"{f'<p>{years}</p>' if years else ''}{compare}"
    )
    search = _lookup_url(item, region, back, source=person["digest"], name=person["name"])
    body = (
        '<link rel="stylesheet" href="/curator-person-research.css"><div class="person-research">'
        f'<header>{title}<nav class="quick-actions" aria-label="Person research">'
        '<a href="#photos">Photographs</a><a href="#relatives">Family records</a><a href="#citations">GEDCOM sources</a>'
        f'<a href="{e(search)}">Find another record</a></nav></header>'
        f'<section id="photos"><h2>Confirmed photographs ({len(matches)})</h2><div class="scan-cards">{cards}</div>{pagination}</section>'
        f'<div class="supporting-records"><section class="panel" id="relatives"><h2>Family records in this GEDCOM</h2>{_family(desk, item, person, href)}</section>'
        f'<section class="panel" id="citations"><h2>GEDCOM sources</h2>{_sources(person, search)}</section></div></div>'
    )
    return HTMLResponse(shell("Person research", body, tab="review"))
