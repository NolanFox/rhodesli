"""Explicit, source-bound preparation controls for the private comparison page."""

from starlette.responses import RedirectResponse
from starlette.routing import Route

from scripts.curator_desk_ui import e, hidden
from scripts.curator_scan_vectors import installed, request_locked, scan_state

PATH = "/prepare-face-comparisons"


def preparation_panel(item, region, back, csrf):
    from scripts.curator_face_comparisons_ui import _url

    info = scan_state(item)
    total, ready = info["total"], info["ready"]
    summary = f"{ready} of {total} current person crops have saved comparison data."
    unavailable = total - ready - info["pending"]
    if unavailable:
        summary += f" Missing or changed crops: {unavailable}."
    status = {
        "running": "Preparing this scan on this Mac. You can keep reviewing while it runs.",
        "cancelled": "Preparation cancelled. Earlier saved comparisons remain available.",
        "interrupted": "Preparation stopped before it finished. You can retry.",
        "incompatible": "This intake uses different comparison models. Its saved data is preserved.",
        "changed": "The original or its crops changed. Check the scan before trying again.",
        "done": "Preparation complete.",
    }.get(info["state"], "")
    fields = {
        "b": item.batch_id,
        "p": item.photo_id,
        "region": region,
        "return_to": back,
        "csrf": csrf,
        "snapshot": info["snapshot"],
    }
    buttons = ""
    explanation = ""
    if info["state"] == "running":
        fields["request"] = info["token"]
        buttons = (
            f'<a class="button secondary" href="{e(_url(item, region, back))}">Check preparation</a> '
            '<button class="button secondary" name="action" value="cancel">Cancel preparation</button>'
        )
    elif info["pending"] and info["state"] != "done":
        if info["slot"] in {"running", "busy"}:
            status += " Another local preparation is finishing."
            buttons = f'<a class="button secondary" href="{e(_url(item, region, back))}">Check availability</a>'
        elif not installed():
            status += " Local comparison models are unavailable."
        else:
            explanation = (
                f"<p>Only the current person crops on {e(item.display_title)} are processed on this Mac. "
                f"Saved data can rank confirmed references in {e(item.collection)}. "
                "Each reference scan needs its own saved comparison data.</p>"
            )
            buttons = (
                '<label><input type="checkbox" name="consent" value="yes" required> '
                "I have permission to store face-comparison data for the current person crops on this scan.</label>"
                '<button class="button secondary" name="action" value="prepare">Prepare this scan for comparison</button>'
            )
    if info["state"] == "done" and info["pending"]:
        noun = "crop" if info["pending"] == 1 else "crops"
        status += f" No single face could be isolated in {info['pending']} current {noun}."
    if ready < total:
        summary += " You can compare any unscored crop by eye."
    status_text = f'<p role="status">{e(status.strip())}</p>' if status else ""
    form = ""
    if buttons:
        inputs = "".join(hidden(k, v) for k, v in fields.items())
        form = f'<form method="post" action="{PATH}" class="stack">{inputs}{buttons}</form>'
    return f'<section class="panel"><h2>Local comparison data</h2><p>{e(summary)}</p>{status_text}{explanation}{form}</section>'


def _save(desk, form):
    from scripts.curator_face_comparisons_ui import _back, _url
    from scripts.private_curator import requested_item, value

    with desk.locked():
        item = requested_item(desk, form)
        region = value(form, "region")
        if region not in item.regions[1:] or item.is_companion:
            raise ValueError("Choose a current region on this scan.")
        action = value(form, "action")
        if action not in {"cancel", "prepare"}:
            raise ValueError("Choose a preparation action.")
        request_locked(
            desk,
            item,
            value(form, "snapshot"),
            consent=value(form, "consent") == "yes",
            cancel=value(form, "request") if action == "cancel" else None,
        )
    return RedirectResponse(_url(item, region, _back(item, region, form)), 303)


async def post(request):
    from scripts.private_curator import with_form

    return await with_form(request, _save)


def preparation_routes():
    return [Route(PATH, post, methods=["POST"])]
