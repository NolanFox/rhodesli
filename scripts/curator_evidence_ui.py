"""Local evidence, exchange and recipient pages for the standalone curator desk."""

import hashlib
import hmac
import json
import re
import secrets
import time
from collections import Counter
from datetime import UTC, datetime
from html import escape
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from scripts import curator_evidence as evidence
from scripts import curator_exchange as exchange
from scripts import curator_family_inbox as family_inbox
from scripts import curator_portable as portable


_KIND = {
    "transcription": "Transcription",
    "verso": "Verso note",
    "caption": "Caption",
    "translation": "Translation",
    "date_hypothesis": "Date hypothesis",
    "location_hypothesis": "Location hypothesis",
    "historical_context": "Historical context",
    "question": "Question for the custodian",
}
_RECIPIENT = "desk_recipient"
_REDEEM_FORM = "desk_redeem_form"
_PRIVATE = {
    "Cache-Control": "no-store, private",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'none'",
}
_STYLE = """
:root { color: #241d16; background: #faf7ef; font: 16px/1.55 system-ui, sans-serif; }
* { box-sizing: border-box; } main { max-width: 56rem; margin: auto; padding: 1rem 1rem 3rem; }
h1, h2, h3 { font-family: Georgia, serif; line-height: 1.2; }
h1 { font-size: clamp(1.9rem, 5vw, 3rem); margin: .6rem 0 1.35rem; }
h2 { font-size: 1.65rem; } a { color: #734018; } a:hover { color: #49250d; }
.back { display: inline-flex; min-height: 2.75rem; align-items: center; }
section, article { border-top: 1px solid #cfc5b4; margin: 1.4rem 0; padding-top: .6rem; }
label { display: block; margin: .7rem 0; }
input:not([type=checkbox]), select, textarea { display: block; width: 100%; background: #fffdfa; color: inherit;
    padding: .5rem; margin: .15rem 0; min-height: 2.75rem; font: inherit; border: 1px solid #796e60; border-radius: 4px; }
input[type=checkbox] { width: 1.1rem; height: 1.1rem; vertical-align: middle; }
button { background: #623815; border: 1px solid #623815; color: white; min-height: 2.75rem; padding: .5rem .9rem;
    margin: .35rem 0; border-radius: 4px; font: inherit; cursor: pointer; }
fieldset { min-width: 0; border: 1px solid #cfc5b4; margin: 1rem 0; padding: .5rem 1rem; }
:focus-visible { outline: 3px solid #007271; outline-offset: 3px; }
figure { margin: 0; } img { display: block; max-width: 100%; max-height: 36rem; width: auto; height: auto; }
figcaption { margin-top: .65rem; } .muted { color: #63594d; } .status { background: #ece3d2; padding: .7rem; }
textarea { resize: vertical; min-height: 4.5rem; } form { max-width: 44rem; } pre { white-space: pre-wrap; }
p, code, dd { overflow-wrap: anywhere; } code { background: #ece3d2; padding: .2em; }
.check { display: flex; align-items: baseline; gap: .5rem; min-height: 2.75rem; padding: .4rem 0;
    overflow-wrap: anywhere; }
summary { padding: .65rem 0; cursor: pointer; }
@media (min-width: 48rem) { .form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 1rem; } }
"""


def _page(title, content, *, status_code=200):
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        f'content="width=device-width,initial-scale=1"><title>{escape(title)}</title><style>{_STYLE}</style></head>'
        f"<body><main><h1>{escape(title)}</h1>{content}</main></body></html>",
        status_code,
        headers=_PRIVATE,
    )


def _query(item):
    return urlencode({"b": item.batch_id, "p": item.photo_id})


def _destination(item, *, exchange_page=False):
    prefix = "/curator-evidence/exchange" if exchange_page else "/"
    return f"{prefix}?{_query(item)}" + ("" if exchange_page else "#context")


def _return_path(item, candidate):
    try:
        parsed = urlsplit(candidate[:3000])
        values = parse_qs(parsed.query, max_num_fields=15)
    except ValueError:
        return _destination(item)
    if (
        parsed.netloc
        or parsed.scheme
        or parsed.path != "/"
        or values.get("b") != [item.batch_id]
        or values.get("p") != [item.photo_id]
    ):
        return _destination(item)
    parameters = {
        key: values[key][0]
        for key in ("b", "p", "q", "collection", "album", "branch", "state", "side")
        if key in values
    }
    return f"/?{urlencode(parameters)}#context"


def _hidden(name, value):
    return f'<input type="hidden" name="{name}" value="{escape(str(value), quote=True)}">'


def _operator_fields(item, csrf):
    return _hidden("csrf", csrf) + _hidden("b", item.batch_id) + _hidden("p", item.photo_id)


def _option(value, label, *, selected=False):
    return f'<option value="{escape(value, quote=True)}"{" selected" if selected else ""}>{escape(label)}</option>'


def _source_assets(item):
    intake = json.loads((item.bundle / "intake.json").read_text(encoding="utf-8"))
    pairs = {asset["pair_ref"] for asset in item.assets if asset["pair_ref"]}
    scopes = {asset["asset_ref"] for asset in item.assets}
    return sorted(
        intake["assets"],
        key=lambda row: (
            row["asset_ref"] not in scopes,
            row["pair_ref"] not in pairs,
            row["path"].casefold(),
        ),
    )


def _asset_label(asset):
    return f"{asset['path']} ({asset['side']})"


def _earlier_reviews(decisions):
    entries = []
    for decision in decisions:
        wording = f"<pre>{escape(decision['reviewed_text'])}</pre>" if decision["reviewed_text"] else ""
        note = f"<p>{escape(decision['reason'])}</p>" if decision["reason"] else ""
        entries.append(
            f"<li><p>Revision {decision['revision']} · {decision['outcome'].capitalize()} by "
            f"{escape(decision['reviewer'])}</p>{wording}{note}</li>"
        )
    return f"<details><summary>Earlier reviews</summary><ol>{''.join(entries)}</ol></details>" if entries else ""


def _question_form(row, fields):
    if row["kind"] not in {"transcription", "verso"} or row["state"] != "accepted":
        return ""
    decision = row["decision"]
    source_fields = "".join(_hidden(name, value) for name, value in {
        "kind": "question", "provenance": "human", "source_asset": row["source_asset_ref"],
        "parent_proposal_id": row["id"], "parent_revision": decision["revision"], "locator": row["locator"],
    }.items())
    return (
        '<details><summary>Ask about this wording</summary>'
        '<form method="post" action="/curator-evidence/propose" class="stack">'
        f'{fields}{source_fields}<label>Words from the reviewed inscription'
        f'<textarea name="verbatim" required maxlength="4000">{escape(decision["reviewed_text"])}</textarea></label>'
        '<label>Your question<textarea name="interpretation" required maxlength="4000"></textarea></label>'
        '<label>Author<input name="author" required maxlength="150"></label>'
        '<button class="button" type="submit">Save question</button></form></details>'
    )


def _proposal_card(row, item, fields, sources):
    from scripts.curator_reading_ui import saved_crop_url

    decision = row["decision"]
    stale = row["state"] == "stale"
    if row["state"] == "accepted":
        candidate = decision["reviewed_text"]
    elif row["kind"] in {"transcription", "verso"}:
        candidate = row["verbatim"]
    else:
        candidate = row["interpretation"] or row["verbatim"]
    metadata = "" if row["author"] == "Local reading assistant" else " · " + escape(row["author"])
    method = f"<p>{escape(row['method'])}</p>" if row["method"] else ""
    full_locator = row["locator"]
    locator = re.sub(r"^Reviewed transcription [a-f0-9]{32}, revision (\d+)$", r"Reviewed transcription, revision \1", full_locator)
    locator_detail = f"<p>{escape(full_locator)}</p>" if locator != full_locator else ""
    confidence = f" · {row['confidence']}" if row["confidence"] else ""
    proposed_by = {
        "human": "Human reading",
        "local_tool": "Local tool",
        "recipient_feedback": "Private invite feedback",
    }[row["provenance"]]
    reviewed = ""
    if decision:
        reviewed = f"<p>Reviewed by {escape(decision['reviewer'])}</p>"
        if decision["outcome"] == "accepted":
            label = "Previously accepted wording" if stale else "Accepted wording"
            reviewed += f"<p><strong>{label}</strong></p><pre>{escape(decision['reviewed_text'])}</pre>"
        if decision["reason"]:
            reviewed += f"<p><strong>Review note</strong> {escape(decision['reason'])}</p>"
    original = ""
    if row["verbatim"]:
        original += f"<p><strong>Verbatim</strong></p><pre>{escape(row['verbatim'])}</pre>"
    if row.get("citation"):
        original += f"<p><strong>Historical reference</strong></p><p>{escape(row['citation'])}</p>"
        if row["source_excerpt"]:
            original += f"<p><strong>Quoted from that reference</strong></p><pre>{escape(row['source_excerpt'])}</pre>"
    if row["interpretation"]:
        original += f"<p><strong>Interpretation or question</strong></p><pre>{escape(row['interpretation'])}</pre>"
    source = f"/image/{quote(item.batch_id, safe='')}/{quote(row['source_photo_id'], safe='')}"
    source_label = sources.get(row["source_asset_ref"], "Source scan")
    crop = saved_crop_url(item, row)
    crop_link = f'<p><a href="{escape(crop, quote=True)}" target="_blank" rel="noopener">Open saved crop (new tab)</a></p>' if crop else ""
    feedback_ref = f"<p>Feedback <code>{escape(row['feedback_ref'])}</code></p>" if row["feedback_ref"] else ""
    heading = (
        f'<article id="evidence-{escape(row["id"], quote=True)}"><h3>'
        f"{_KIND[row['kind']]} · {row['state'].capitalize()}</h3>"
        f'<p><a href="{source}" target="_blank" rel="noopener" aria-label="{escape(source_label, quote=True)} (new tab)">'
        f"{escape(source_label)}</a> · {escape(locator)}</p>"
        f"{crop_link}"
        f'<p class="muted">{proposed_by}{metadata}{confidence}</p>'
    )
    parent = row.get("parent_proposal_id")
    parent_link = (
        f'<p><a href="#evidence-{escape(parent, quote=True)}">Reviewed source, revision {row["parent_revision"]}</a></p>'
        if parent else ""
    )
    source_details = f"<details><summary>Source reference</summary><code>{escape(row['source_asset_ref'])}</code>{locator_detail}{method}{feedback_ref}{parent_link}</details>"
    history = _earlier_reviews(row["decision_history"])
    if stale:
        return (
            f'{heading}<p class="status">The source inscription changed. Draft again from the current reviewed wording.</p>'
            f'<details><summary>Previous draft and review</summary>{original}{reviewed}{history}</details>{source_details}</article>'
        )
    if row["state"] == "accepted":
        citation = row.get("citation")
        reference = f'<p><strong>Historical reference</strong> · {escape(citation)}</p>' if citation else ""
        original = f'{reviewed}{reference}<details><summary>Original proposal and source text</summary>{original}</details>'
        reviewed = ""
    active_review = decision and decision["outcome"] != "pending"
    undo = '<button class="button secondary" name="outcome" value="undo">Undo latest evidence review</button>' if active_review else ""
    return (
        f"{heading}{original}{reviewed}{source_details}{history}{_question_form(row, fields)}"
        f"<details{' open' if not active_review else ''}><summary>{'Change decision' if active_review else 'Review proposal'}</summary>"
        '<form method="post" action="/curator-evidence/review" class="stack">'
        f"{fields}{_hidden('proposal', row['id'])}{_hidden('revision', decision['revision'] if decision else '')}"
        '<label>Reviewer<input name="reviewer" required maxlength="150"></label>'
        f'<label>Reviewed wording<textarea name="reviewed_text" maxlength="4000">{escape(candidate)}</textarea></label>'
        '<label>Review note <span class="muted">Required when rejecting</span>'
        '<textarea name="reason" maxlength="4000"></textarea></label><div class="inline">'
        '<button class="button" name="outcome" value="accepted">Accept wording</button>'
        '<button class="button secondary" name="outcome" value="rejected">Reject proposal</button>'
        f"{undo}</div></form></details></article>"
    )


def context_panel(item, csrf, return_to, *, source_asset_ref=None):
    """Return a fragment for the selected photo in the curator desk."""
    from scripts.curator_reading_ui import reading_panel

    return_to = _return_path(item, return_to)
    fields = _operator_fields(item, csrf) + _hidden("return_to", return_to)
    share_target = _destination(item, exchange_page=True) + "&" + urlencode({"return_to": return_to})
    proposals = evidence.list_proposals(item.bundle, item.photo_id)
    assets = _source_assets(item)
    sources = {asset["asset_ref"]: _asset_label(asset) for asset in assets}
    cards = "".join(_proposal_card(row, item, fields, sources) for row in proposals)
    visible_side = source_asset_ref or parse_qs(urlsplit(return_to).query).get("side", [""])[0]
    source_options = "".join(_option(ref, name, selected=ref == visible_side) for ref, name in sources.items())
    options = "".join(_option(key, label) for key, label in _KIND.items())
    reading_tools = reading_panel(item, csrf, return_to)
    primary_assets = {asset["asset_ref"] for asset in item.assets}
    share_scope = (
        f'<p class="muted">Sharing opens for {escape(_asset_label(item.assets[0]))}.</p>'
        if visible_side and visible_side not in primary_assets
        else ""
    )
    return (
        '<section id="context" class="panel"><h2>Context and sharing</h2>'
        f'<p><a class="button secondary" href="{escape(share_target, quote=True)}">'
        f"Manage sharing and private feedback</a></p>{share_scope}{reading_tools}"
        f"{cards}<details{' open' if not proposals else ''}><summary>Add an evidence proposal</summary>"
        '<form method="post" action="/curator-evidence/propose" class="stack">'
        f'{fields}<label>Proposal type<select name="kind">{options}</select></label>'
        f'<label>Source image<select name="source_asset">{source_options}</select></label>'
        '<label>Evidence locator<input name="locator" required maxlength="500" '
        'placeholder="For example, verso lower left"></label>'
        '<label>Verbatim text<textarea name="verbatim" maxlength="4000"></textarea></label>'
        '<label>Interpretation, proposed caption or question<textarea name="interpretation" maxlength="4000"></textarea></label>'
        '<label>Provenance<select name="provenance"><option value="human">Human reading</option>'
        '<option value="local_tool">Local tool draft</option></select></label>'
        '<label>Author<input name="author" required maxlength="150"></label>'
        '<label>Reading method or tool version <span class="muted">Required for a local tool</span>'
        '<input name="method" maxlength="300"></label>'
        '<label>Reading confidence<select name="confidence"><option value="">Unspecified</option>'
        "<option>uncertain</option><option>likely</option><option>clear</option></select></label>"
        '<details><summary>Cite a historical source</summary>'
        '<label>Reference title and page, record number or URL<input name="citation" maxlength="1200"></label>'
        '<label>Quoted passage from that reference<textarea name="source_excerpt" maxlength="4000"></textarea></label>'
        '<p class="muted">For a historical context proposal, cite the independent source and explain its connection to this scan.</p></details>'
        '<button class="button">Save proposal</button></form></details></section>'
    )


def _item(request, values):
    return request.app.state.desk.find(str(values.get("b", "")), str(values.get("p", "")))


def _back(item, *, exchange_page=False, return_to=""):
    target = _return_path(item, return_to)
    if exchange_page:
        target = _destination(item, exchange_page=True) + "&" + urlencode({"return_to": target})
    return f'<p><a class="back" href="{escape(target, quote=True)}">Return to {"sharing" if exchange_page else "the photo"}</a></p>'


def _operator_error(item, message, *, exchange_page=False):
    return _page(
        "Unable to save",
        f'<p role="alert">{escape(message)}</p>{_back(item, exchange_page=exchange_page)}',
        status_code=400,
    )


def _safe_redirect(location):
    return RedirectResponse(location, status_code=303, headers=_PRIVATE)


def _not_found():
    return PlainTextResponse("Unavailable", status_code=404, headers=_PRIVATE)


def _text(values, name):
    value = values.get(name, "")
    if not isinstance(value, str):
        raise ValueError("Use text fields for this form.")
    return value


def _verified(provided, expected):
    return (
        isinstance(provided, str)
        and isinstance(expected, str)
        and provided.isascii()
        and expected.isascii()
        and hmac.compare_digest(provided, expected)
    )


def _check_operator(request, values):
    return _verified(values.get("csrf"), request.app.state.csrf)


def _source_id(item, source_ref):
    receipt = json.loads((item.bundle / "receipt.json").read_text(encoding="utf-8"))
    names = {row["filename"] for row in receipt["batch_manifest"] if row.get("asset_ref") == source_ref}
    return next((row["photo_id"] for row in receipt["input_outcomes"] if row["filename"] in names), "")


async def propose(request):
    async with request.form(max_files=0, max_fields=16) as form:
        if not _check_operator(request, form) or not (item := _item(request, form)):
            return _not_found()
        try:
            target = _return_path(item, _text(form, "return_to"))
            source = _text(form, "source_asset")
            if _text(form, "provenance") not in {"human", "local_tool"}:
                raise ValueError("Choose Human reading or Local tool draft.")
            parent = _text(form, "parent_proposal_id") or None
            revision = _text(form, "parent_revision")
            key = None
            if parent or revision:
                if (_text(form, "kind"), _text(form, "provenance")) != ("question", "human"):
                    raise ValueError("Choose a reviewed inscription to ask a question about its wording.")
                signature = [item.photo_id, source, parent, revision, *(
                    _text(form, field).strip() for field in ("verbatim", "interpretation", "author")
                )]
                key = hashlib.sha256(json.dumps(["human question", signature]).encode()).hexdigest()[:32]
            evidence.propose(
                item.bundle,
                item.photo_id,
                source_photo_id=_source_id(item, source),
                parent_proposal_id=parent, parent_revision=int(revision) if revision else None, proposal_key=key,
                source_asset_ref=source,
                **{
                    name: _text(form, name)
                    for name in (
                        "kind",
                        "locator",
                        "verbatim",
                        "interpretation",
                        "provenance",
                        "author",
                        "method",
                        "confidence",
                        "citation",
                        "source_excerpt",
                    )
                },
            )
        except ValueError as error:
            return _operator_error(item, str(error))
    return _safe_redirect(target)


async def review(request):
    async with request.form(max_files=0, max_fields=12) as form:
        if not _check_operator(request, form) or not (item := _item(request, form)):
            return _not_found()
        try:
            target = _return_path(item, _text(form, "return_to"))
            proposal = _text(form, "proposal")
            if proposal not in {row["id"] for row in evidence.list_proposals(item.bundle, item.photo_id)}:
                return _not_found()
            revision = _text(form, "revision")
            evidence.decide(
                item.bundle,
                proposal,
                prior_revision=int(revision) if revision else None,
                **{key: _text(form, key) for key in ("outcome", "reviewer", "reviewed_text", "reason")},
            )
        except ValueError as error:
            return _operator_error(item, str(error))
    return _safe_redirect(target)


def _sign_derivative(item, csrf, variant, digest):
    payload = f"derivative/1\0{item.batch_id}\0{item.photo_id}\0{variant}\0{digest}"
    return hmac.new(csrf.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _read_derivative_choice(item, csrf, choice):
    if not choice:
        return "", ""
    parts = choice.split("|")
    if len(parts) != 3:
        raise ValueError("Choose an image copy from the current sharing page.")
    variant, digest, signature = parts
    if len(digest) != 64 or not _verified(signature, _sign_derivative(item, csrf, variant, digest)):
        raise ValueError("The image preview expired. Reload the sharing page.")
    return variant, digest


def _derivative_choices(item, csrf):
    for variant, name in exchange.derivative_options(item):
        try:
            image = exchange.derivative(item, variant)
        except (OSError, ValueError):
            continue
        digest = hashlib.sha256(image).hexdigest()
        yield f"{variant}|{digest}|{_sign_derivative(item, csrf, variant, digest)}", name


def _approval_form(item, fields, csrf):
    asset_options = "".join(_option(row["asset_ref"], _asset_label(row)) for row in item.assets)
    caption_options = _option("", "No caption") + "".join(
        _option(f"{row['id']}|{row['decision']['revision']}", row["decision"]["reviewed_text"])
        for row in evidence.list_proposals(item.bundle, item.photo_id)
        if row["kind"] == "caption" and row["state"] == "accepted"
    )
    reviewed = [row for row in evidence.list_proposals(item.bundle, item.photo_id) if row["state"] == "accepted"]
    source_choices = "".join(
        f'<label class="check"><input type="checkbox" name="evidence_selection" '
        f'value="{row["id"]}|{row["decision"]["revision"]}"><span>{escape(_KIND[row["kind"]])} · '
        f'{escape(row["decision"]["reviewed_text"])}<br>{escape(row["locator"])}'
        f'{(" · " + escape(row["citation"])) if row["citation"] else ""}</span></label>'
        for row in reviewed
    )
    source_fields = (
        f'<details><summary>Include reviewed source evidence in a private handoff</summary>'
        f'<p>Selected wording, locator, citation, source checksums, confidence and review references '
        f'will go to the named destination.</p>{source_choices}</details>' if source_choices else ""
    )
    variants = list(_derivative_choices(item, csrf))
    image_options = _option("", "No image") + "".join(_option(key, value) for key, value in variants)
    previews = "".join(
        f'<li><a href="/curator-evidence/preview?{escape(_query(item) + "&" + urlencode({"choice": key}), quote=True)}" '
        f'target="_blank" rel="noopener">{escape(value)} · {escape(_asset_label(item.assets[0]))} (new tab)</a></li>'
        for key, value in variants
    )
    associations = []
    for index, region in enumerate(item.regions):
        current = item.head(region)
        if current and current["state"] == "human_confirmed":
            description = "Photo" if region == "photo" else f"Region {index}"
            associations.append(
                _option(f"{region}|{current['revision']}", f"{description} · {current['vault_person_ref']}")
            )
    association_fields = ""
    if associations:
        association_fields = (
            "<details><summary>Include an approved genealogy association in a private handoff</summary>"
            f'<label>Current human confirmation<select name="association">{_option("", "No association")}'
            + "".join(associations)
            + "</select></label>"
            '<label>Separate association permission reference<input name="association_consent" maxlength="500"></label>'
            '<label class="check"><input type="checkbox" name="include_association_note" value="yes"> '
            '<span>Include the evidence note recorded for this identification.</span></label></details>'
        )
    return (
        "<section><h2>Approve an item</h2><p>Choose a reviewed caption, image copy or private source evidence. "
        "Each approval keeps the exact version you select. Withdraw an old approval before sharing a correction.</p>"
        f"<details><summary>Preview image copies</summary><ul>{previews}</ul></details>"
        '<form method="post" action="/curator-evidence/approve">'
        f'{fields}<div class="form-grid"><label>Asset<select name="asset_ref">{asset_options}</select></label>'
        f'<label>Accepted caption<select name="caption_id">{caption_options}</select></label>'
        f'<label>Image copy<select name="variant">{image_options}</select></label>'
        '<label>Permitted use<select name="purpose">'
        + "".join(_option(key, name) for key, name in exchange.PURPOSES.items())
        + "</select></label>"
        '<label>Authorized recipient or destination <span class="muted">Required for an offline copy or a handoff</span>'
        '<input name="authorized_destination" maxlength="200"></label>'
        '<label>Source credit shown with the item<input name="credit" required maxlength="500"></label>'
        '<label>Permission reference<input name="consent" required maxlength="500"></label>'
        '<label>Approved by<input name="approver" required maxlength="150"></label></div>'
        + association_fields + source_fields
        + '<label class="check"><input type="checkbox" name="approved" value="yes" required> '
        "<span>I reviewed these exact selections and have permission for the selected use.</span></label>"
        "<button>Save sharing approval</button></form></section>"
    )


def _withdrawal_form(rows, fields):
    destinations = sorted({r["authorized_destination"] for r in rows
                           if r["purpose"] == "private_handoff" and r["revoked_at"]})
    if not destinations:
        return ""
    choices = "".join(_option(d, d) for d in destinations)
    return (f'<section><h2>Send handoff withdrawals</h2><p>Import the notice at the receiving desk '
            f'to retire previously transferred approvals.</p><form method="post" action="/curator-evidence/withdrawals">'
            f'{fields}<label>Handoff destination<select name="destination">{choices}</select></label>'
            f'<button>Download withdrawal notice</button></form></section>')


def _item_label(row):
    description = row["caption"]
    if len(description) > 90:
        description = description[:89] + "…"
    caption = f" · {description}" if description else ""
    photo = (
        f"region crop {row['variant'].removeprefix('crop:')}"
        if row["variant"].startswith("crop:") else ("full photo" if row["variant"] else "text only")
    )
    destination = f" · {row['authorized_destination']}" if row["authorized_destination"] else ""
    association = " · genealogy association" if row["person_ref"] else ""
    label = row["private_label"] or "Earlier approval"
    source = " · reviewed source evidence" if row["has_source_evidence"] else ""
    return f"{label} · {photo}{caption}{destination}{association}{source}"


def _bulk_form(rows, item, fields, purpose):
    candidates = sorted(
        (row for row in rows if not row["revoked_at"] and row["purpose"] == purpose),
        key=lambda row: (
            (row["batch_id"], row["photo_id"]) != (item.batch_id, item.photo_id),
            row["private_label"].casefold(),
        ),
    )
    labels = Counter(_item_label(row) for row in candidates)
    inputs = []
    for row in candidates:
        label = _item_label(row)
        inputs.append(
            f'<label class="check"><input type="checkbox" name="selected" value="{row["id"]}">'
            f"<span>{escape(label)}</span></label>"
        )
        if labels[label] > 1:
            approved = datetime.fromtimestamp(row["approved_at"], UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            inputs.append(
                f"<details><summary>Distinguish this approval</summary><p>Approved {approved}. "
                f"Asset <code>{escape(row['asset_ref'])}</code></p></details>"
            )
    title, section_id = {
        "relative_copy": ("Prepare a private review copy", "portable"),
        "family_review": ("Review on this computer", "invite"),
        "private_handoff": ("Export an approved handoff", "handoff"),
    }[purpose]
    if not inputs:
        return f'<section id="{section_id}"><h2>{title}</h2><p class="muted">Approve an item for this use to continue.</p></section>'
    if purpose == "relative_copy":
        action, button = "packet", "Download for this relative"
        names = sorted({row["authorized_destination"] for row in candidates}, key=str.casefold)
        recipients = "".join(_option(name, name) for name in names)
        details = (
            f'<label>Named relative<select name="recipient">{recipients}</select></label>'
            '<label>Time to return replies (days)<input type="number" name="days" value="14" min="1" max="30" required></label>'
            '<label class="check"><input type="checkbox" name="retention" value="yes" required>'
            "<span>I understand the relative can keep this downloaded copy. Revoking it stops new replies only.</span></label>"
        )
    elif purpose == "family_review":
        action, button = "invite", "Create one-time code"
        details = (
            '<label>Recipient name or label<input name="recipient" required maxlength="150"></label>'
            '<label>Access expires after (days)<input type="number" name="days" value="7" min="1" max="30" required></label>'
            '<label class="check"><input type="checkbox" name="feedback_allowed" value="yes"> '
            "<span>Invite private feedback</span></label>"
        )
    else:
        action, button = "export", "Download private packet"
        details = '<label>Authorized destination<input name="destination" required maxlength="200"></label>'
        if sum(row["variant"] == "photo" for row in candidates) >= 2:
            details += (
                '<label class="check"><input type="checkbox" name="include_scan_reviews" value="yes">'
                '<span>Include reviewed Same scan links between the selected full photographs, '
                'including corrections to earlier links.</span></label>'
            )
    return (
        f'<section id="{section_id}"><h2>{title}</h2><form method="post" action="/curator-evidence/{action}">{fields}'
        f"<fieldset><legend>Approved items in this collection (up to {exchange.MAX_ITEMS})</legend>{''.join(inputs)}</fieldset>"
        f"{details}<button>{button}</button></form></section>"
    )


def _revoke_form(fields, record_id, kind, label):
    return (
        f'<form method="post" action="/curator-evidence/revoke">{fields}{_hidden("record", record_id)}'
        f"{_hidden('record_type', kind)}<button>{label}</button></form>"
    )


def _approval_history(rows, item, fields):
    cards = []
    for row in rows:
        if row["batch_id"] != item.batch_id or row["photo_id"] != item.photo_id:
            continue
        state = "Withdrawn" if row["revoked_at"] else "Active"
        revoke = "" if row["revoked_at"] else _revoke_form(fields, row["id"], "approval", "Withdraw approval")
        cards.append(
            f"<li><p>{escape(_item_label(row))} · {exchange.PURPOSES[row['purpose']]} · {state}</p>{revoke}</li>"
        )
    return (
        '<section id="approvals"><h2>Sharing approvals for this photo</h2><ul>' + "".join(cards) + "</ul></section>"
        if cards
        else ""
    )


def _invite_history(rows, fields):
    cards = []
    for row in rows:
        if row["mode"] != "loopback":
            continue
        valid = row["expires_at"] > time.time() and not row["revoked_at"]
        state = (
            ("Redeemed" if row["redeemed_at"] else "Waiting for recipient")
            if valid
            else ("Revoked" if row["revoked_at"] else "Expired")
        )
        expiry = datetime.fromtimestamp(row["expires_at"], UTC).strftime("%Y-%m-%d %H:%M UTC")
        revoke = _revoke_form(fields, row["id"], "invite", "Revoke invitation") if valid else ""
        cards.append(
            f"<li><p>{escape(row['recipient'])} · {row['item_count']} selected · {state}. Expires {expiry}.</p>{revoke}</li>"
        )
    return (
        '<section id="invitations"><h2>Invitations in this collection</h2><ul>' + "".join(cards) + "</ul></section>"
        if cards
        else ""
    )


def _portable_returns(invites, fields):
    history = []
    for row in invites:
        if row["mode"] != "portable":
            continue
        active = not row["revoked_at"] and row["expires_at"] > time.time()
        expiry = datetime.fromtimestamp(row["expires_at"], UTC).strftime("%Y-%m-%d %H:%M UTC")
        state = "Revoked" if row["revoked_at"] else ("Open" if active else "Expired")
        revoke = _revoke_form(fields, row["id"], "packet", "Stop replies to this copy") if active else ""
        history.append(
            f"<li><p>{escape(row['recipient'])} · {row['item_count']} approved · {row['reply_count']} replies. "
            f"{state}. Reply deadline {expiry}.</p>{revoke}</li>"
        )
    history_list = "<ul>" + "".join(history) + "</ul>" if history else ""
    return (
        '<section id="portable-returns"><h2>Import a relative’s reply</h2>'
        "<p>Choose the JSON file they saved. The suggestions go to private review for the matching photos.</p>"
        '<form method="post" action="/curator-evidence/import-return" enctype="multipart/form-data">'
        f'{fields}<label>Reply file<input type="file" name="reply" accept=".json,application/json" required></label>'
        f"<button>Import reply</button></form>{history_list}</section>"
    )


def _feedback_cards(rows, fields, promoted, return_to, *, embedded=False, draft=None):
    draft = draft or {}
    if not rows:
        return ""
    cards = []
    for row in rows:
        if row["outcome"]:
            review = f"<p>{row['outcome'].capitalize()} by {escape(row['reviewer'])}</p>"
            if row["reviewed_text"]:
                review += f"<p>{escape(row['reviewed_text'])}</p>"
            if row["review_note"]:
                review += f"<p>{escape(row['review_note'])}</p>"
            if row["id"] in promoted:
                review += f'<p><a href="{escape(return_to, quote=True)}">View in evidence</a></p>'
            elif row["outcome"] == "accepted":
                review += (
                    '<form method="post" action="/curator-evidence/promote-feedback">'
                    f"{fields}{_hidden('feedback', row['id'])}{_hidden('reviewed_at', row['reviewed_at'])}"
                    "<button>Use as caption evidence</button></form>"
                )
        else:
            review = (
                '<form method="post" action="/curator-evidence/feedback">'
                f"{fields}{_hidden('feedback', row['id'])}"
                f'<label>Reviewer<input name="reviewer" required maxlength="150" value="{escape(draft.get("reviewer", ""))}"></label>'
                f'<label>Reviewed wording<textarea name="text" maxlength="4000">{escape(draft.get("text", row["text"]))}</textarea></label>'
                '<label>Review note <span class="muted">Required when rejecting</span>'
                f'<textarea name="note" maxlength="4000">{escape(draft.get("note", ""))}</textarea></label>'
                '<button name="outcome" value="accepted">Accept suggestion</button> '
                '<button name="outcome" value="rejected">Reject suggestion</button></form>'
            )
        cards.append(f"<article><h3>{escape(row['recipient'])}</h3><pre>{escape(row['text'])}</pre>{review}</article>")
    if embedded:
        return "".join(cards)
    return '<section id="feedback"><h2>Private feedback for this photo</h2>' + "".join(cards) + "</section>"


def exchange_page(request):
    if not (item := _item(request, request.query_params)):
        return _not_found()
    workspace = request.app.state.desk.workspace
    return_to = _return_path(item, request.query_params.get("return_to", ""))
    fields = _operator_fields(item, request.app.state.csrf) + _hidden("return_to", return_to)
    rows = exchange.list_approvals(workspace, item.collection_ref)
    invites = exchange.list_invites(workspace, item.collection_ref)
    promoted = {
        row["feedback_ref"] for row in evidence.list_proposals(item.bundle, item.photo_id) if row["feedback_ref"]
    }
    return _page(
        "Sharing and feedback",
        (
            f"{_back(item, return_to=return_to)}<p>{escape(_asset_label(item.assets[0]))} · {escape(item.collection)}</p>"
            + f'<p><a href="{escape(family_inbox.url(item.collection_ref))}">Review family replies for this collection</a></p>'
            + _approval_form(item, fields, request.app.state.session)
            + _approval_history(rows, item, fields)
            + _bulk_form(rows, item, fields, "relative_copy")
            + _portable_returns(invites, fields)
            + _bulk_form(rows, item, fields, "family_review")
            + _bulk_form(rows, item, fields, "private_handoff")
            + _withdrawal_form(rows, fields)
            + _invite_history(invites, fields)
            + _feedback_cards(
                exchange.list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id),
                fields,
                promoted,
                return_to,
            )
        ),
    )


def preview(request):
    if not (item := _item(request, request.query_params)):
        return _not_found()
    try:
        variant, digest = _read_derivative_choice(
            item, request.app.state.session, request.query_params.get("choice", "")
        )
        image = exchange.reviewed_derivative(item, variant, digest)
    except ValueError as error:
        return _operator_error(item, str(error), exchange_page=True)
    return Response(image, media_type="image/jpeg", headers=_PRIVATE)


def _approve_current(desk, item, fields):
    with desk.locked():
        current = desk.find(item.batch_id, item.photo_id)
        if current is None:
            raise ValueError("This photo is no longer available.")
        return exchange.approve(desk.workspace, current, **fields)


def _export_current(desk, scope, selection, destination, include_scan_reviews=False):
    with desk.locked():
        return exchange.export_bundle(
            desk.workspace, scope, selection, destination=destination, lookup=desk.find,
            scan_desk=desk if include_scan_reviews else None,
        )


def _portable_packet(workspace, scope, selection, recipient, days):
    packet, code, ends, rows = exchange.issue_portable(workspace, scope, selection, recipient=recipient, days=days)
    return portable.render_packet(packet, code, ends, recipient.strip(), rows)


async def import_return(request):
    async with request.form(max_files=1, max_fields=5) as form:
        if not _check_operator(request, form) or not (item := _item(request, form)):
            return _not_found()
        try:
            return_to = _return_path(item, _text(form, "return_to"))
            reply = form.get("reply")
            if not isinstance(reply, UploadFile):
                raise ValueError("Choose the relative’s saved JSON reply.")
            packet, code, suggestions = portable.read_reply(await reply.read(portable.MAX_REPLY_BYTES + 1))
            added = await run_in_threadpool(
                exchange.import_portable_feedback,
                request.app.state.desk.workspace,
                item.collection_ref,
                packet,
                code,
                suggestions,
            )
        except ValueError as error:
            return _operator_error(item, str(error), exchange_page=True)
    message = f"Saved for private review. New suggestions: {added}." if added else "This reply was already imported."
    return _page(
        "Reply imported", f'<p role="status">{message}</p>'
        f'<p><a href="{escape(family_inbox.url(item.collection_ref))}">Review family replies</a></p>'
        + _back(item, exchange_page=True, return_to=return_to)
    )


async def exchange_action(request):
    async with request.form(max_files=0, max_fields=40) as form:
        if not _check_operator(request, form) or not (item := _item(request, form)):
            return _not_found()
        desk = request.app.state.desk
        workspace = desk.workspace
        action = request.path_params["action"]
        scope = item.collection_ref
        inbox_scope = _text(form, "inbox_scope")
        if inbox_scope and (inbox_scope != scope or action not in {"feedback", "promote-feedback"}):
            return _not_found()
        inbox_page = _text(form, "inbox_page")
        inbox_page = int(inbox_page) if inbox_page.isascii() and inbox_page.isdigit() and len(inbox_page) < 8 else 1
        try:
            return_to = _return_path(item, _text(form, "return_to"))
            if action == "approve":
                if _text(form, "approved") != "yes":
                    raise ValueError("Confirm permission for the selections and their use.")
                region, _, revision = _text(form, "association").partition("|")
                caption_id, _, caption_revision = _text(form, "caption_id").partition("|")
                variant, digest = _read_derivative_choice(item, request.app.state.session, _text(form, "variant"))
                fields = {
                    key: _text(form, key)
                    for key in (
                        "asset_ref",
                        "purpose",
                        "credit",
                        "consent",
                        "approver",
                        "authorized_destination",
                        "association_consent",
                    )
                }
                await run_in_threadpool(
                    _approve_current,
                    desk,
                    item,
                    {
                        **fields,
                        "variant": variant,
                        "expected_image_sha256": digest,
                        "association_region": region,
                        "association_revision": revision,
                        "evidence_selection": form.getlist("evidence_selection"),
                        "include_association_note": _text(form, "include_association_note") == "yes",
                        "caption_id": caption_id,
                        "caption_revision": int(caption_revision) if caption_revision else None,
                    },
                )
                anchor = {"family_review": "invite", "relative_copy": "portable", "private_handoff": "handoff"}[
                    fields["purpose"]
                ]
            elif action == "packet":
                days = _text(form, "days")
                if not days.isdecimal() or len(days) > 2:
                    raise ValueError("Choose an expiry between 1 and 30 days.")
                if _text(form, "retention") != "yes":
                    raise ValueError("Confirm that downloaded copies can persist.")
                packet = await run_in_threadpool(
                    _portable_packet, workspace, scope, form.getlist("selected"), _text(form, "recipient"), int(days)
                )
                return Response(
                    packet,
                    media_type="text/html",
                    headers={
                        **_PRIVATE,
                        "Content-Disposition": 'attachment; filename="rhodesli-relative-review.html"',
                    },
                )
            elif action == "invite":
                days = _text(form, "days")
                if not days.isdecimal() or len(days) > 2:
                    raise ValueError("Choose an expiry between 1 and 30 days.")
                _, code = exchange.issue(
                    workspace,
                    scope,
                    form.getlist("selected"),
                    recipient=_text(form, "recipient"),
                    days=int(days),
                    feedback_allowed=_text(form, "feedback_allowed") == "yes",
                )
                return _page(
                    "Invitation created",
                    (
                        "<p>Give this one-time code to the intended recipient. In a separate local browser session, "
                        "open the recipient page and enter the code. Copy it now while it is visible.</p>"
                        f'<label>Invitation code<input readonly value="{code}" aria-label="Invitation code"></label>'
                        '<p><a href="/recipient" target="_blank" rel="noopener">Open local recipient page (new tab)</a></p>'
                        + _back(item, exchange_page=True, return_to=return_to)
                    ),
                )
            elif action in {"export", "withdrawals"}:
                if action == "withdrawals":
                    packet = await run_in_threadpool(exchange.export_bundle, workspace, scope, [],
                                                     destination=_text(form, "destination"), withdrawals_only=True)
                else:
                    packet = await run_in_threadpool(
                        _export_current, desk, scope, form.getlist("selected"), _text(form, "destination"),
                        _text(form, "include_scan_reviews") == "yes",
                    )
                return Response(
                    packet,
                    media_type="application/zip",
                    headers={
                        **_PRIVATE,
                        "Content-Disposition": 'attachment; filename="rhodesli-private-exchange.zip"',
                    },
                )
            elif action == "revoke":
                kind = _text(form, "record_type")
                if kind not in {"approval", "invite", "packet"}:
                    return _not_found()
                exchange.revoke(workspace, scope, _text(form, "record"), invite=kind != "approval")
                anchor = {"invite": "invitations", "approval": "approvals", "packet": "portable-returns"}[kind]
            elif action == "feedback":
                exchange.review_feedback(
                    workspace,
                    scope,
                    item.batch_id,
                    item.photo_id,
                    _text(form, "feedback"),
                    **{key: _text(form, key) for key in ("outcome", "reviewer", "text", "note")},
                )
                if inbox_scope:
                    return _safe_redirect(family_inbox.url(scope, page=inbox_page))
                anchor = "feedback"
            elif action == "promote-feedback":
                reviewed_at = _text(form, "reviewed_at")
                if not reviewed_at.isdecimal() or len(reviewed_at) > 12:
                    raise ValueError("Open the current feedback review before promoting it.")
                await run_in_threadpool(
                    exchange.promote_feedback, workspace, item, _text(form, "feedback"), int(reviewed_at)
                )
                return _safe_redirect(family_inbox.url(scope, reviewed=True, page=inbox_page) if inbox_scope else return_to)
            else:
                return _not_found()
        except (OSError, ValueError) as error:
            message = "The approved image copy could not be made." if isinstance(error, OSError) else str(error)
            if inbox_scope and action == "feedback":
                rows = [row for row in exchange.list_feedback(workspace, scope, item.batch_id, item.photo_id)
                        if row["id"] == _text(form, "feedback")]
                fields = _operator_fields(item, request.app.state.csrf) + _hidden("inbox_scope", scope) + _hidden("inbox_page", str(inbox_page))
                back = escape(family_inbox.url(scope, page=inbox_page))
                card = _feedback_cards(rows, fields, set(), return_to, embedded=True,
                                       draft={key: _text(form, key) for key in ("reviewer", "text", "note")})
                return _page("Review family reply", f'<p role="alert">{escape(message)}</p><h2>{escape(item.display_title)}</h2>{card}'
                             f'<p><a href="{back}">Return to family replies</a></p>', status_code=400)
            return _operator_error(item, message, exchange_page=True)
    return _safe_redirect(
        _destination(item, exchange_page=True) + "&" + urlencode({"return_to": return_to}) + f"#{anchor}"
    )


def _form_csrf(request, key, token):
    return hmac.new(request.app.state.csrf.encode(), f"{key}:{token}".encode(), hashlib.sha256).hexdigest()


def _redeem_page(request, denied=False):
    nonce = secrets.token_urlsafe(32)
    message = '<p role="alert">This code is unavailable. Ask the curator for a new one.</p>' if denied else ""
    response = _page(
        "Open a private photo invitation",
        (
            f'{message}<form method="post" action="/recipient/open">'
            f"{_hidden('csrf', _form_csrf(request, _REDEEM_FORM, nonce))}"
            '<label>One-time invitation code<input type="password" name="code" autocomplete="off" '
            'required maxlength="43" spellcheck="false"></label><button>Open invitation</button></form>'
        ),
        status_code=404 if denied else 200,
    )
    response.set_cookie(_REDEEM_FORM, nonce, max_age=600, httponly=True, samesite="strict", path="/recipient")
    return response


def recipient(request):
    token = request.cookies.get(_RECIPIENT, "")
    view = exchange.recipient_view(request.app.state.desk.workspace, token)
    if not view:
        return _redeem_page(request)
    fields = _hidden("csrf", _form_csrf(request, _RECIPIENT, token))
    cards = []
    for index, row in enumerate(view["items"], 1):
        image = (
            f'<img src="/recipient/image/{row["id"]}" alt="Approved historical photograph">' if row["variant"] else ""
        )
        caption = f"<p>{escape(row['caption'])}</p>" if row["caption"] else ""
        prompt = ""
        if view["feedback_allowed"] and row["feedback_sent"]:
            prompt = '<p role="status">Suggestion sent privately to the curator.</p>'
        elif view["feedback_allowed"]:
            prompt = (
                '<form method="post" action="/recipient/feedback">'
                f"{fields}{_hidden('approval', row['id'])}"
                f'<label>Suggestion for item {index}<textarea name="suggestion" maxlength="2000" required></textarea></label>'
                "<button>Send private suggestion</button></form>"
            )
        cards.append(
            f'<article><figure>{image}<figcaption>{caption}<p class="muted">{escape(row["credit"])}</p>'
            f"</figcaption></figure>{prompt}</article>"
        )
    contents = "".join(cards) or "<p>The curator has withdrawn the selected items.</p>"
    return _page(
        "Shared archive photos",
        (f'{contents}<form method="post" action="/recipient/close">{fields}<button>Close invitation</button></form>'),
    )


def recipient_image(request):
    image = exchange.recipient_image(
        request.app.state.desk.workspace, request.cookies.get(_RECIPIENT, ""), request.path_params["approval"]
    )
    return Response(image, media_type="image/jpeg", headers=_PRIVATE) if image else _not_found()


async def recipient_action(request):
    workspace = request.app.state.desk.workspace
    action = request.path_params["action"]
    async with request.form(max_files=0, max_fields=5) as form:
        cookie = _REDEEM_FORM if action == "open" else _RECIPIENT
        token = request.cookies.get(cookie)
        if not token or not _verified(form.get("csrf"), _form_csrf(request, cookie, token)):
            return _not_found()
        if action == "open":
            session = exchange.redeem(workspace, str(form.get("code", "")).strip())
            if not session:
                return _redeem_page(request, denied=True)
            exchange.close_session(workspace, request.cookies.get(_RECIPIENT))
            response = _safe_redirect("/recipient")
            response.set_cookie(_RECIPIENT, session, httponly=True, samesite="strict", path="/recipient")
            response.delete_cookie(_REDEEM_FORM, path="/recipient")
            return response
        if action == "close":
            exchange.close_session(workspace, token)
            response = _safe_redirect("/recipient")
            response.delete_cookie(_RECIPIENT, path="/recipient")
            return response
        if action != "feedback":
            return _not_found()
        try:
            exchange.send_feedback(workspace, token, _text(form, "approval"), _text(form, "suggestion"))
        except ValueError:
            return _page(
                "Suggestion unavailable", '<p><a href="/recipient">Return to the invitation</a></p>', status_code=404
            )
    return _safe_redirect("/recipient")


def evidence_routes():
    return [
        Route("/curator-evidence/propose", propose, methods=["POST"]),
        Route("/curator-evidence/review", review, methods=["POST"]),
        *family_inbox.routes(),
        Route("/curator-evidence/exchange", exchange_page),
        Route("/curator-evidence/preview", preview),
        Route("/curator-evidence/import-return", import_return, methods=["POST"]),
        Route("/curator-evidence/{action}", exchange_action, methods=["POST"]),
        Route("/recipient", recipient),
        Route("/recipient/image/{approval}", recipient_image),
        Route("/recipient/{action}", recipient_action, methods=["POST"]),
    ]
