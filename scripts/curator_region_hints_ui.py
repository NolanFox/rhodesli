"""Review offline-prepared rectangles on the existing human region form."""

import shlex
import sys
from time import monotonic_ns
from pathlib import Path
from urllib.parse import urlencode

from scripts.curator_desk_ui import e, hidden
from scripts.curator_region_hints import prepared


def suggestions(item, asset, size, filters, csrf, chosen):
    rows = prepared(item, asset, size)
    common = {**filters, "b": item.batch_id, "p": item.photo_id, "asset": asset["asset_ref"]}
    if rows is None:
        from scripts import curator_hint_jobs as jobs

        state = jobs.status(item, asset)
        if state == "ended":
            # A very fast worker may have committed after our first read and exited.
            rows = prepared(item, asset, size)
    if rows is None:
        if chosen:
            raise ValueError("This suggestion is unavailable.")
        root = Path(__file__).resolve().parents[1]
        workspace = item.bundle.parents[2]
        command = (
            "cd "
            + shlex.quote(str(root))
            + " && "
            + shlex.join(
                [
                    sys.executable,
                    "-m",
                    "scripts.curator_region_hints",
                    "--workspace",
                    str(workspace),
                    "--batch",
                    item.batch_id,
                    "--photo",
                    item.photo_id,
                    "--asset",
                    asset["asset_ref"],
                    "--execute",
                ]
            )
        )
        fields = "".join(hidden(k, v) for k, v in dict(common, csrf=csrf, digest=asset["sha256"]).items())
        # A link to the existing URL and fragment only scrolls, leaving stale status visible.
        reload_url = "/regions?" + urlencode(dict(common, check=monotonic_ns())) + "#hint-review"
        if state in {"running", "busy"}:
            message = (
                "Preparing rectangles on this Mac."
                if state == "running"
                else "Another scan is being processed. Check again before starting this one."
            )
            poll = "/regions?" + urlencode(dict(common, hint_status="1", digest=asset["sha256"]))
            monitor = f' data-hint-status="{e(poll)}"' if state == "running" else ""
            primary = (
                f'<p role="status" data-hint-message>{message}</p><a class="button secondary"{monitor} '
                f'href="{e(reload_url)}">Check progress</a>'
            )
        elif jobs.detector_installed():
            retry = state == "ended"
            message = '<p role="status">The previous pass ended before saving results.</p>' if retry else ""
            title = "Retry face detection" if retry else "Find possible faces on this scan"
            primary = (
                f'{message}<form action="/regions" method="post">{fields}'
                f'<button class="button secondary" name="action" value="prepare_hints">{title}</button></form>'
            )
        else:
            primary = "<p>The local detector is unavailable. Mark a person using the scan below.</p>"
        return (
            f'<section id="hint-review" aria-label="Find possible faces on this scan">{primary}'
            f"<details><summary>Terminal command</summary><p>Run this command on the Mac, then reopen this scan.</p>"
            f'<code class="region-command">{e(command)}</code></details></section>',
            None,
        )
    selected = next((r for r in rows if r["id"] == chosen and not r["hidden"]), None)
    if chosen and selected is None:
        raise ValueError("This suggestion has already been reviewed. Reopen Mark a person.")
    visible = [r for r in rows if not r["hidden"]]

    def inspect_link(row, title):
        query = urlencode(dict(common, hint=row["id"]))
        return f'<a class="button secondary" href="/regions?{e(query)}#hint-review">{e(title)}</a>'

    if selected:
        index = visible.index(selected)
        links = []
        if index:
            links.append(inspect_link(visible[index - 1], "Previous rectangle"))
        if index + 1 < len(visible):
            links.append(inspect_link(visible[index + 1], "Next rectangle"))
        position = f"Rectangle {index + 1} of {len(visible)} · {e(selected['method'])}"
        chooser = (
            f'<p>{position}</p><nav class="hint-choices" aria-label="Review possible faces">{"".join(links)}</nav>'
        )
    elif visible:
        chooser = inspect_link(visible[0], "Inspect possible faces")
    else:
        chooser = "<p>No rectangles are waiting for review.</p>"

    base_fields = "".join(
        hidden(k, v) for k, v in dict(common, csrf=csrf, digest=asset["sha256"], operator=item.reviewer).items()
    )

    def action(row, value, title):
        return (
            f'<form action="/regions" method="post">{base_fields}{hidden("hint", row["id"])}'
            f'{hidden("hint_revision", row["revision"])}<button name="action" value="{value}" '
            f'class="button secondary">{e(title)}</button></form>'
        )

    excluded = [r for r in rows if r["hidden"]]
    restores = "".join(action(r, "show_hint", f"Restore area at {r['x1']}, {r['y1']}") for r in excluded)
    controls = (
        f'<section id="hint-review" aria-label="Detector suggestions"><h2>Possible faces ({len(visible)})</h2>'
        + chooser
        + (action(selected, "hide_hint", "Dismiss this rectangle") if selected else "")
        + (
            f"<details><summary>Dismissed rectangles ({len(excluded)})</summary>{restores}</details>"
            if excluded
            else ""
        )
        + "</section>"
    )
    return controls, selected
