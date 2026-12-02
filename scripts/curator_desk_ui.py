"""Rendered pages for the local curator desk."""

from html import escape
from urllib.parse import quote, urlencode
from uuid import uuid4

from scripts.curator_workspace import SIDE_ORDER, asset_source_title

STATES = {
    "unknown": "Identification not reviewed", "proposed": "Proposed regions", "partial": "Review in progress",
    "unresolved": "Reviewed · unresolved", "confirmed": "Human confirmed",
}
FILTERS = ("collection", "album", "branch", "state", "q")
TITLE = "Curator desk"


def e(value):
    return escape(str(value), quote=True)


def options(values, selected=""):
    return "".join(
        f'<option value="{e(key)}"{" selected" if key == selected else ""}>{e(text)}</option>'
        for key, text in values
    )


def hidden(name, value):
    return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'


def item_url(item=None, filters=None, *, side="", anchor=""):
    query = {key: value for key, value in (filters or {}).items() if value}
    if item:
        query.update(b=item.batch_id, p=item.photo_id)
    if side:
        query["side"] = side
    return "/" + ("?" + urlencode(query) if query else "") + anchor


def media_url(item, kind="image", value=""):
    result = f"/{kind}/{quote(item.batch_id)}/{quote(item.photo_id)}"
    return result + ("/" + quote(value, safe="") if value else "")


def shell(title, content, *, tab="", locked=False, message="", page_assets=""):
    nav = ""
    if not locked:
        def link(url, name, target):
            active = ' aria-current="page"' if tab == target else ""
            return f'<a href="{url}"{active}>{name}</a>'

        nav = f'<nav aria-label="Desk">{link("/", "Review", "review")}{link("/import", "Import scans", "import")}</nav>'
    status = f'<p class="notice" role="status" tabindex="0">{e(message)}</p>' if message else ""
    assets = (f'<link rel="stylesheet" href="/{e(page_assets)}.css">'
              f'<script src="/{e(page_assets)}.js" defer></script>') if page_assets else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · {TITLE}</title><link rel="stylesheet" href="/desk.css"><script src="/desk.js" defer></script>{assets}
</head><body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="top-inner"><a class="brand" href="/" aria-label="Curator desk home">
<span class="brand-icon" aria-hidden="true">▧</span><span>Curator desk<span class="brand-caption">Local archive</span></span></a>
{nav}</div></header>
<main id="main" tabindex="-1">{status}{content}</main></body></html>"""


def unlock_page(error=""):
    return shell("Unlock", """<section class="panel narrow">
<h1>Unlock the curator desk</h1><p>Enter the access key printed in the terminal that started this desk.</p>
<form action="/unlock" method="post" class="stack"><label>Access key<input name="key" type="password" required autocomplete="off"></label>
<button class="button">Unlock</button></form></section>""", message=error, locked=True)


def import_page(collections, csrf, message=""):
    choices = options([("", "New collection"), *collections])
    return shell("Import scans", f"""
<div class="page-heading"><div><p class="eyebrow">Intake</p><h1>Import scans</h1>
<p>Keep the original files, collection details and review permission together.</p></div></div>
<div class="import-grid"><section class="panel"><h2>From original files</h2>
<form action="/import" method="post" enctype="multipart/form-data" class="stack" data-new-import>
{hidden("csrf", csrf)}
{hidden("draft", uuid4().hex)}
<p class="muted">Up to 200 files per batch, 50 MiB and 40 megapixels per image, 500 MiB total.</p>
<label>Images<input type="file" name="scans" accept="image/jpeg,image/png,image/webp,image/gif,image/bmp,image/tiff,.tif,.tiff" multiple required></label>
<label class="check"><input type="checkbox" name="pair_sides" value="yes" checked> Pair files ending in -front and -back (or -recto and -verso)</label>
<div class="field-grid"><label>Collection<select name="collection_ref">{choices}</select></label>
<label>New collection name<input name="collection" maxlength="400" data-new-collection required></label>
<label>Album<input name="album" maxlength="400" placeholder="e.g. Summer album"></label>
<label>Family branch<input name="branch" maxlength="400"></label>
<label>Source<input name="source" maxlength="400" required></label>
<label>Custodian<input name="custodian" maxlength="400" required></label>
<label>Date or range<input name="date" maxlength="400" placeholder="e.g. circa 1935"></label>
<label>Rights or permission reference<input name="rights" maxlength="400" value="Private review only" required></label>
<label>Reviewer<input name="review_approved_by" maxlength="400" required></label></div>
<button class="button">Import originals</button>
<p class="muted" data-import-status role="status" hidden>Verifying scans and retaining originals…</p>
</form></section>
<section class="panel"><h2>From an approved manifest</h2>
<p>Choose the JSON manifest and its matching original files. SHA-256 checksums are verified before intake.</p>
<form action="/import" method="post" enctype="multipart/form-data" class="stack" data-manifest-import>
{hidden("csrf", csrf)}
<label>Approved manifest<input type="file" name="manifest" accept=".json,application/json" required></label>
<label>Original images<input type="file" name="scans" accept="image/jpeg,image/png,image/webp,image/gif,image/bmp,image/tiff,.tif,.tiff" multiple required></label>
<button class="button secondary">Validate and import</button>
<p class="muted" data-import-status role="status" hidden>Verifying scans and retaining originals…</p>
</form></section></div>""", tab="import", message=message)


def queue_filters(items, filtered, active):
    collections = sorted({(item.collection_ref, item.collection) for item in items}, key=lambda pair: pair[1].casefold())
    scoped = [item for item in items if not active["collection"] or active["collection"] == item.collection_ref]
    sections = []
    for field, title in (("album", "Album"), ("branch", "Family branch")):
        labels = sorted({asset[field] for item in scoped for asset in item.assets if asset[field]}, key=str.casefold)
        sections.append(filter_select(field, title, [("", "Any"), *((v, v) for v in labels)], active[field]))
    count = sum(bool(active[key]) for key in ("album", "branch", "state", "q"))
    button_name = f"Filters · {count} active" if count else "Filters"
    return f"""<form class="filters" method="get" action="/" data-filters>
{filter_select("collection", "Collection", [("", "All collections"), *collections], active["collection"])}
<button hidden type="button" class="button secondary filter-toggle" aria-expanded="false" aria-controls="filter-options">{button_name}</button>
<div id="filter-options" class="filter-options">
{"".join(sections)}
{filter_select("state", "Review status", [("", "Any"), *STATES.items()], active["state"])}
</div>
<div class="desk-search"><label>Search scans<input type="search" name="q" maxlength="200" placeholder="Name, place, date or words from a note" value="{e(active["q"])}"></label>
<button class="button secondary" type="submit">Search</button></div>
</form>
<p class="muted compact">{len(filtered)} {'item' if len(filtered) == 1 else 'items'} in this view</p>"""


def filter_select(name, title, choices, selected):
    key = f"filter-{name}"
    return (f'<div class="filter-control"><label for="{e(key)}">{e(title)}</label>'
            f'<select id="{e(key)}" name="{e(name)}">{options(choices, selected)}</select></div>')


def queue_list(queue, item, filters, csrf, duplicates, matches=None):
    matches = matches or {}
    page_size = 40
    index = next(i for i, entry in enumerate(queue) if entry.key == item.key)
    offset = index // page_size * page_size
    entries = []
    for entry in queue[offset:offset + page_size]:
        selected = ' aria-current="true"' if entry.key == item.key else ""
        checkbox = ""
        if entry.state in {"unknown", "proposed"}:
            checkbox = (f'<label class="queue-check"><input type="checkbox" name="items" value="{e(entry.key)}" '
                        f'aria-label="Select {e(entry.display_title)} for batch review"></label>')
        details = " · exact copy" if entry.key in duplicates else ""
        reason = "".join(f'<span class="queue-match">{e(kind)} · {e(excerpt)}</span>'
                         for kind, excerpt in matches.get(entry.key, [])[:2])
        entries.append(f"""<li>{checkbox}<a href="{e(item_url(entry, filters))}"{selected}>
<span class="queue-title">{e(entry.display_title)}</span><span class="queue-status">{STATES[entry.state]}{details}</span>{reason}</a></li>""")
    view_fields = "".join(hidden(key, value) for key, value in filters.items())
    navigation = ""
    if len(queue) > page_size:
        links = []
        for position, title in ((offset - page_size, "Previous group"), (offset + page_size, "Next group")):
            if 0 <= position < len(queue):
                links.append(f'<a href="{e(item_url(queue[position], filters, anchor="#queue"))}">{title}</a>')
        navigation = (f'<nav class="quick-actions" aria-label="Queue groups">'
                      f'<span>{offset + 1}–{min(offset + page_size, len(queue))} of {len(queue)}</span>'
                      + "".join(links) + "</nav>")
    return f"""<aside id="queue" class="queue panel" aria-label="Scan queue">
<div class="queue-heading"><h2>Queue</h2><a href="#photo">Go to selected scan</a></div>
<form action="/bulk" method="post" data-bulk>
{hidden("csrf", csrf)}{view_fields}{hidden("b", item.batch_id)}{hidden("p", item.photo_id)}
<ol class="queue-list" start="{offset + 1}">{"".join(entries)}</ol>{navigation}
<details class="bulk"><summary>Batch review</summary><div class="stack">
<label>Reviewer<input name="reviewer" value="{e(item.reviewer)}" required></label>
<label>Shared review note<textarea name="evidence" rows="2" required></textarea></label>
<button class="button secondary">Mark selected unresolved</button></div></details>
</form></aside>"""


def review_controls(item, csrf, filters, side_ref, person_selection, person_records):
    from scripts.curator_face_comparisons_ui import comparison_link
    from scripts.curator_genealogy_ui import lookup_link, person_research_link

    controls = []
    view_fields = "".join(hidden(key, value) for key, value in filters.items())
    return_to = item_url(item, filters, side=side_ref, anchor="#review")
    for region in item.regions:
        head = item.head(region)
        chosen = person_selection if person_selection and person_selection["region"] == region else None
        selected_note = (
            f'<p class="status">Selected {e(chosen["name"])} from {e(chosen["filename"])} ({e(chosen["xref"])}).</p>'
            if chosen else ""
        )
        name = "Whole scan" if region == "photo" else f"Region {item.regions.index(region)}"
        if head and head["state"] != "retracted":
            state = "Human confirmed" if head["state"] == "human_confirmed" else "Reviewed · unresolved"
            person = head.get("vault_person_ref")
            metadata = f'<p class="status">{state}</p><p>{e(head["evidence"])}</p>'
            if known := person_records.get(region):
                metadata += (
                    f'<p><strong>{e(known["name"])}</strong> · {e(known["filename"])} ({e(known["xref"])})</p>'
                    f'<details><summary>Person record reference</summary><p><code>{e(person)}</code></p></details>'
                )
                metadata += person_research_link(item, region, return_to, known["id"])
            elif person:
                metadata += f'<p>Person record <code>{e(person)}</code></p>'
            metadata += f'<p class="muted">Reviewed by {e(head["reviewer"])}</p>'
        else:
            metadata = '<p class="muted">No current human decision.</p>'
        has_crop = region in item.manual_region_ids or item.crop(region)
        preview = f'<img class="region-photo" src="{e(media_url(item, "crop", region))}" alt="{name} crop">' if has_crop else ""
        compare = comparison_link(item, region, return_to) if has_crop and not item.is_companion else ""
        fields = (
            hidden("csrf", csrf) + hidden("b", item.batch_id) + hidden("p", item.photo_id)
            + hidden("region", region) + hidden("revision", head["revision"] if head else "")
            + hidden("side", side_ref) + view_fields
        )
        undo = ""
        if head and head["state"] != "retracted":
            undo = f"""<form action="/review" method="post">{fields}
{hidden("reviewer", item.reviewer)}<button class="button text-button" name="action" value="undo">Undo latest decision</button></form>"""
        controls.append(f"""<div class="review-region" id="review-{e(region)}" tabindex="-1"><h3>{name}</h3>{preview}{metadata}{compare}
<details{" open" if chosen else ""}><summary>{"Revise decision" if head and head["state"] != "retracted" else "Record review"}</summary>
<form action="/review" method="post" class="stack">
{fields}{lookup_link(item, region, return_to)}
<label>Reviewer<input name="reviewer" value="{e(item.reviewer)}" required maxlength="400"></label>
<label>Evidence or review note<textarea name="evidence" rows="2" required maxlength="2000"></textarea></label>
{selected_note}<label>Person record reference (for confirmation)
<input name="person_ref" value="{e(chosen["id"] if chosen else "")}" maxlength="128"></label>
<div class="inline"><button class="button secondary" name="action" value="unresolved">Keep unresolved</button>
<button class="button" name="action" value="human_confirmed">Confirm with evidence</button></div></form></details>{undo}</div>""")
    progress = region_progress(item)
    details = (
        f'<p class="muted compact">{progress}. A whole-scan decision can complete the item.</p>' if progress else ""
    )
    return f'<section id="review" class="panel"><h2>Human review</h2>{details}{"".join(controls)}</section>'


def region_progress(item):
    states = item.region_states
    return f"{sum(bool(state) for state in states)} of {len(states)} regions reviewed" if states else ""


def scan_panel(queue, item, side, current, required, filters, duplicates, match_reasons=()):
    from scripts.curator_similar_ui import comparison_link
    from scripts.curator_regions_ui import mark_link

    from scripts.curator_organization_ui import organize_link

    index = next(i for i, entry in enumerate(queue) if entry.key == item.key)
    previous = item_url(queue[index - 1], filters, anchor="#photo") if index else ""
    following = item_url(queue[index + 1], filters, anchor="#photo") if index + 1 < len(queue) else ""
    buttons = [
        f'<a class="button secondary" data-{name} href="{e(url)}">{text}</a>' if url
        else f'<span class="button disabled" aria-disabled="true">{text}</span>'
        for name, text, url in (("previous", "‹ Previous", previous), ("next", "Next ›", following))
    ]
    pair_refs = {asset["pair_ref"] for asset in item.assets if asset["pair_ref"]}
    side_current = ' aria-current="true"'
    paired_assets = sorted(
        (asset for entry in required for asset in entry.assets if asset["pair_ref"] in pair_refs),
        key=lambda asset: (SIDE_ORDER[asset["side"]], asset["path"].casefold()),
    )
    sides = "".join(
        f'<a class="side-tab" href="{e(item_url(item, filters, side=asset["asset_ref"], anchor="#photo"))}"'
        f'{side_current if current["asset_ref"] == asset["asset_ref"] else ""}>{e(asset["side"].title())}'
        f'{" · " + e(asset["path"]) if asset["side"] == "attachment" else ""}</a>'
        for asset in paired_assets
    )
    marker = "<p class=\"notice\">Exact image already present in this collection. This intake retains its own provenance.</p>" if item.key in duplicates else ""
    fields = [
        (title, current[field]) for field, title in (
            ("source", "Source"), ("custodian", "Custodian"), ("rights", "Rights"),
            ("date", "Date"), ("album", "Album"), ("branch", "Family branch"), ("event", "Event"), ("sequence", "Album position")
        ) if current.get(field)
    ]
    metadata = "".join(f"<div><dt>{e(title)}</dt><dd>{e(value)}</dd></div>" for title, value in fields)
    exact = ' <span class="muted">· exact copy</span>'
    originals = "".join(
        f'<li><a href="{e(media_url(side, "original", alias["asset_ref"]))}">{e(alias["path"])}</a>'
        f'{exact if alias["outcome"] == "exact_duplicate" else ""}</li>'
        for alias in side.assets
    )
    breadcrumb = [item.collection, item.primary["album"], item.primary["branch"]]
    scope = " / ".join(e(value) for value in breadcrumb if value)
    source_title = asset_source_title(current)
    scan_title = source_title or current["path"]
    source_label = (
        f'<p class="muted compact">Source title · {e(current["custodian"])}<br>Original file · {e(current["path"])}</p>'
        if source_title and source_title != current["path"] else ""
    )
    image = (
        f'<a href="{e(media_url(side))}" target="_blank" rel="noopener" '
        f'aria-label="Open larger scan of {e(current["path"])} in a new tab">'
        f'<img src="{e(media_url(side))}" alt="{e(current["side"].title())} scan of {e(current["path"])}"></a>'
        if side.image() else '<p class="placeholder">Scan file is missing from this bundle.</p>'
    )
    progress = region_progress(item)
    match = ""
    if match_reasons:
        excerpts = "".join(f"<li><strong>{e(label)}</strong> · {e(words)}</li>" for label, words in match_reasons)
        match = f'<div class="scan-match"><strong>Why this scan matched</strong><ul>{excerpts}</ul></div>'
    return f"""<section id="photo" class="panel scan" aria-labelledby="scan-title">
<div class="scan-head"><div><p class="eyebrow">{scope}</p>
<h2 id="scan-title">{e(scan_title)}</h2>{source_label}<span class="status">{STATES[item.state]}</span>
{f'<span class="muted region-progress">{progress}</span>' if progress else ""}</div>
<nav class="stepper" aria-label="Review controls">{"".join(buttons)}<span class="muted">{index + 1} of {len(queue)}</span>
<a class="review-jump" href="#review">Human review</a></nav></div>
{f'<nav class="sides" aria-label="Scan sides">{sides}</nav>' if sides else ""}
{match}<figure class="image-well">{image}</figure>
<nav class="quick-actions" aria-label="Selected scan"><a href="#context">Context and sharing</a>
{mark_link(item, current, filters)}{organize_link(item, current["asset_ref"], filters=filters)}<a class="queue-jump" href="#queue">Queue</a></nav>
{marker}
<details class="provenance"><summary>Provenance and originals</summary>
<dl>{metadata}</dl><h3>Original files</h3><ul>{originals}</ul>
{f'<p>{comparison_link(item, item_url(item, filters, side=current["asset_ref"]))}</p>' if current["side"] in {"front", "single"} else ""}
<p><a href="/manifest/{e(item.batch_id)}" download>Download intake manifest</a></p></details>
</section>"""


def review_page(
    items, queue, item, selected_side, side_asset, companions, filters, csrf, duplicate_keys, context, message="",
    *, person_selection=None, person_records=None, matches=None, family_replies="",
):
    progress = sum(entry.is_reviewed for entry in queue)
    if not items:
        body = """<section class="panel empty"><h2>Bring in your first scans</h2>
<p>Start with a folder of images or an approved intake manifest.</p><a class="button" href="/import">Import scans</a></section>"""
    elif not queue:
        body = '<section class="panel empty"><h2>No scans match these filters</h2><a class="button secondary" href="/">Clear filters</a></section>'
    else:
        body = (
            '<div class="review-grid">' + queue_list(queue, item, filters, csrf, duplicate_keys, matches or {})
            + '<div class="review-body">' + scan_panel(queue, item, selected_side, side_asset, companions, filters, duplicate_keys, (matches or {}).get(item.key, ()))
            + review_controls(item, csrf, filters, side_asset["asset_ref"], person_selection, person_records or {})
            + context + "</div></div>"
        )
    return shell("Review", f"""<div class="page-heading review-heading"><h1>Review scans</h1>
{f'<div class="progress"><span>Identification review · {progress} of {len(queue)} reviewed</span><progress value="{progress}" max="{max(len(queue), 1)}" aria-label="Identification review progress"></progress></div>' if items else ""}
</div>{family_replies}{queue_filters(items, queue, filters) if items else ""}{body}""", tab="review", message=message)
