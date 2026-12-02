"""Compare an unknown region with the confirmed source crop for each candidate."""

from urllib.parse import parse_qsl, urlencode, urlsplit

from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden, item_url, media_url, shell
from scripts.curator_evidence_ui import _return_path
from scripts.curator_face_comparisons import comparison, set_dismissed
from scripts.curator_scan_vectors_ui import preparation_panel
from scripts.curator_genealogy import lookup_person

PATH = "/face-comparisons"
PAGE_SIZE = 6


def _url(item, region, back, **params):
    return PATH + "?" + urlencode({"b": item.batch_id, "p": item.photo_id, "region": region, "return_to": back, **params})


def comparison_link(item, region, back):
    return f'<a class="button secondary" href="{e(_url(item, region, back))}">Compare with confirmed faces</a>'


def _back(item, region, params, *, saved=False):
    path = _return_path(item, params.get("return_to", "")).split("#", 1)[0]
    if saved:
        filters = dict(parse_qsl(urlsplit(path).query))
        filters.update(state="", saved="review")
        return item_url(item, filters, anchor="#review-" + region)
    return path + "#review-" + region


def _picture(item, region, label):
    src = media_url(item, "crop", region)
    return (f'<figure><a href="{e(src)}" target="_blank" rel="noopener" '
            f'aria-label="Open full-size crop of {e(label.lower())} (new tab)">'
            f'<img src="{e(src)}" alt="{e(label)} crop" loading="lazy">'
            f'<span>{e(label)} <span aria-hidden="true">↗</span></span></a></figure>')


def _source_credit(credit):
    caption, separator, url = credit.rpartition(" · ")
    if url.startswith("https://") and not any(char.isspace() for char in url):
        try:
            host = urlsplit(url).hostname
        except ValueError:
            host = None
        if host:
            return (f'{e(caption + separator)}<a class="face-source-link" href="{e(url)}" '
                    f'target="_blank" rel="noopener noreferrer">Open source at {e(host)}</a>')
    return e(credit)


def _reference_source(item, anchor):
    source = item_url(anchor.item, {"collection": item.collection_ref}, anchor="#review-" + anchor.region)
    return (f'<p><a class="face-source-link" href="{e(source)}" target="_blank" rel="noopener">'
            f'Open reference photo · {e(anchor.item.display_title)}</a></p>'
            f'<p>{e(anchor.head["evidence"])}</p><p class="muted">Confirmed by {e(anchor.head["reviewer"])}'
            f' · {_source_credit(anchor.item.primary["source"])}</p>')


def _print_sources(item, card):
    if not card.other_prints:
        return ""
    records = "".join(_reference_source(item, row) for row in card.other_prints)
    label = "record" if len(card.other_prints) == 1 else "records"
    return (f'<details><summary>See {len(card.other_prints)} more source {label} for this photograph</summary>'
            f'{records}</details>')


def _other_photos(item, region, card):
    if not card.other_photos:
        return ""
    pictures = "".join(
        f'<div class="reference-photo"><div class="face-pair">{_picture(item, region, "Region under review")}'
        f'{_picture(anchor.item, anchor.region, "Other confirmed reference")}</div>'
        f'{_reference_source(item, anchor)}{_print_sources(item, anchor)}</div>' for anchor in card.other_photos
    )
    label = "reference" if len(card.other_photos) == 1 else "references"
    return f'<details><summary>View {len(card.other_photos)} other {label} for this person</summary>{pictures}</details>'


def _comparison_history(card):
    if not card.review_history:
        return ""
    items = []
    for event in reversed(card.review_history):
        verb = "Ruled out" if event["dismissed"] else "Restored"
        note = f'<p>{e(event["note"])}</p>' if event["note"] else ""
        items.append(f'<li>{verb} by {e(event["reviewer"])} · {e(event["at"][:10])}{note}</li>')
    opened = " open" if card.dismissed else ""
    return f'<details{opened}><summary>Comparison history</summary><ol>{"".join(items)}</ol></details>'


def _card(desk, item, region, card, csrf, back, mode):
    person = lookup_person(desk.workspace, item.collection_ref, card.reference)
    name = person["name"] if person else card.reference
    head = item.head(region)
    fields = {"b": item.batch_id, "p": item.photo_id, "region": region, "revision": head["revision"] if head else "",
              "reference": card.reference, "anchor_b": card.item.batch_id, "anchor_p": card.item.photo_id,
              "anchor_region": card.region, "anchor_revision": card.head["revision"], "decision_revision": card.decision_revision or "",
              "csrf": csrf, "return_to": back, "mode": mode}
    fields["other_sources"] = card.other_sources_token
    info = (f'Visual distance {card.distance:.3f} · lower is closer' if card.distance is not None
            else "Reference for manual comparison")
    if card.count > 1:
        total = len(card.other_photos) + 1
        label = "source group" if total == 1 else "source groups"
        info += f" · {card.count} confirmed regions · {total} {label} after grouping known copies"
    decide = (
        '<button class="button secondary" name="action" value="restore">Restore candidate</button>'
        if card.dismissed else
        '<label>Evidence for this decision<textarea name="evidence" rows="2" maxlength="2000" required></textarea></label>'
        '<small>Required to confirm. You can also record why you ruled this person out.</small>'
        '<div class="inline"><button class="button" name="action" value="confirm">Confirm this person</button>'
        '<button class="button secondary" name="action" value="dismiss" formnovalidate>Rule out for this region</button></div>'
    )
    is_current = head and head["state"] == "human_confirmed" and head["vault_person_ref"] == card.reference
    if is_current and not card.dismissed:
        decide = '<p class="status">Current identification</p>'
    return f'''<article class="panel face-candidate"><h2>{e(name)}</h2><p class="muted">{e(info)}</p>
<div class="face-pair">{_picture(item, region, "Region under review")}{_picture(card.item, card.region, "Confirmed reference")}</div>
{_reference_source(item, card)}{_print_sources(item, card)}{_other_photos(item, region, card)}{_comparison_history(card)}
<form action="{PATH}" method="post" class="stack">{"".join(hidden(k, v) for k, v in fields.items())}
<label>Reviewer<input name="reviewer" value="{e(item.reviewer)}" required maxlength="150"></label>{decide}</form></article>'''


def get(request):
    from core.auto_cluster import TIER_2_THRESHOLD
    from scripts.private_curator import requested_item

    desk, params = request.app.state.desk, request.query_params
    item = requested_item(desk, params)
    region = params.get("region", "")
    if item.is_companion or region not in item.regions[1:]:
        raise HTTPException(404, "Choose a current region on a photographic front.")
    back = _back(item, region, params)
    candidates, scored = comparison(desk, item, region)
    suggested = [c for c in candidates if not c.dismissed and c.distance is not None and c.distance < TIER_2_THRESHOLD]
    active = [c for c in candidates if not c.dismissed]
    dismissed = [c for c in candidates if c.dismissed]
    groups = {"suggested": suggested, "all": active, "dismissed": dismissed}
    mode = params.get("mode", "suggested" if scored else "all")
    if mode not in groups:
        raise HTTPException(400, "Choose an available comparison view.")
    rows = groups[mode]
    number = params.get("page", "1")
    if not number.isascii() or not number.isdecimal() or len(number) > 8:
        raise HTTPException(400, "Choose a comparison page.")
    page = min(max(1, int(number)), max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE))
    labels = [("suggested", "Visual suggestions"), ("all", "All references"), ("dismissed", "Ruled out")]
    nav = "".join(f'<a href="{e(_url(item, region, back, mode=k))}"' + (' aria-current="page"' if k == mode else '')
                  + f'>{label} ({len(groups[k])})</a>' for k, label in labels if scored or k != "suggested")
    cards = "".join(_card(desk, item, region, c, request.app.state.csrf, back, mode)
                    for c in rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE])
    if not cards:
        empty = {"suggested": "No reference is within the visual suggestion distance. Browse all references or leave this region unresolved.",
                 "all": "No available confirmed region from another photograph in this collection. Confirm a source crop with evidence to add a reference.",
                 "dismissed": "You have ruled out no references for this region."}
        cards = f'<p class="panel">{empty[mode]}</p>'
    pages = "".join(f'<a class="button secondary" href="{e(_url(item, region, back, mode=mode, page=n))}">{title}</a>'
                    for n, title in ((page - 1, "Previous references"), (page + 1, "More references"))
                    if n > 0 and (n - 1) * PAGE_SIZE < len(rows))
    notice = {"dismiss": "Candidate ruled out for this region.", "restore": "Candidate restored."}.get(params.get("saved"), "")
    tip = ("Visual suggestions use the closest confirmed crop from another photograph. The distance measures similarity. "
           "Check a caption, dated source or first-hand account before confirming." if scored else
           "Compare the crops and the source behind each confirmation. These references have no visual ranking.")
    if sum(c.distance is not None for c in candidates) == 1:
        tip = ("Only one person has a scored reference for this region. "
               "Compare the photographs and check an independent source before confirming a name.")
    return HTMLResponse(shell("Compare faces", f'''<div class="page-heading face-heading"><div><a class="face-return" href="{e(back)}">Return to this region</a>
<h1>Compare faces</h1><p>{e(item.display_title)} · Region {item.regions.index(region)}</p></div></div>
{preparation_panel(item, region, back, request.app.state.csrf)}
<p>{tip}</p><nav class="quick-actions face-views" aria-label="Face comparisons">{nav}</nav>
<section class="stack">{cards}</section><nav class="inline">{pages}</nav>''', message=notice))


def _save(desk, form):
    from scripts.private_curator import requested_item, value

    with desk.locked():
        item = requested_item(desk, form)
        region = value(form, "region")
        candidates, _ = comparison(desk, item, region)
        card = next((c for c in candidates if c.reference == value(form, "reference")), None)
        head = item.head(region)
        if (card is None or (card.item.batch_id, card.item.photo_id, card.region, card.head["revision"]) !=
                tuple(value(form, k) for k in ("anchor_b", "anchor_p", "anchor_region", "anchor_revision"))
                or value(form, "other_sources") != card.other_sources_token
                or value(form, "revision") != (head["revision"] if head else "")
                or value(form, "decision_revision") != str(card.decision_revision or "")):
            raise ValueError("The comparison or its source changed. Reopen this region before saving.")
        action = value(form, "action")
        current_ref = head["vault_person_ref"] if head and head["state"] == "human_confirmed" else ""
        if action in {"confirm", "dismiss"} and current_ref == card.reference:
            raise ValueError("Undo the current identification on the region before changing this comparison.")
        if action == "confirm" and not card.dismissed:
            evidence = value(form, "evidence")
            desk.review(item, region, value(form, "revision"), "human_confirmed", value(form, "reviewer"), evidence, card.reference)
            return RedirectResponse(_back(item, region, form, saved=True), 303)
        if action not in {"dismiss", "restore"}:
            raise ValueError("Choose an available decision for this comparison.")
        set_dismissed(item, region, card, action == "dismiss", value(form, "reviewer"), value(form, "evidence"))
    return RedirectResponse(_url(item, region, _back(item, region, form),
                                 mode=value(form, "mode") or "all", saved=action), 303)


async def post(request):
    from scripts.private_curator import with_form
    return await with_form(request, _save)


def face_comparison_routes():
    return [Route(PATH, get), Route(PATH, post, methods=["POST"])]
