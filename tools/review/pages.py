"""HTML for the private reviewer. All data values are plain text."""

import json
from html import escape
from urllib.parse import urlencode

from .build_bundle import AI, FLAGS, PROVENANCE
from .events import active, human_items


def show(value):
    if value is None or value == "":
        return "—"
    return escape(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def link(path, **query):
    return escape(path + "?" + urlencode(query))


def page(title, body, manifest):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{show(title)} · Private review</title><link rel="stylesheet" href="/review.css">
    <script defer src="/viewer.js"></script>
    <header><strong>Private review &nbsp; / &nbsp; Local only</strong><nav>
    <a href="/">Collection</a> Export history <a href="/events.json">JSON</a><a href="/events.csv">CSV</a>
    </nav></header><p class="sub">{show(manifest["warning"])} Decisions stay in a separate local log.</p>
    <main>{body}</main></html>"""


def badges(row):
    return "".join(f'<span class="badge">{FLAGS[k]}</span>' for k in row["flags"])


def grid(manifest, rows, events, order, flag, ids):
    latest = {(e["photo_id"], e["item"]): e for e in active(events)}
    reviewed = {p for p, k in latest}
    corrected = sum(e["action"] == "CORRECT" for e in latest.values())
    added = sum(e["action"] == "IDENTIFY" for e in latest.values())

    def options(labels, chosen):
        return "".join(
            f'<option value="{k}" {"selected" if k == chosen else ""}>{v}</option>' for k, v in labels.items()
        )

    flags = {
        "": "All photos",
        **{k: f"{v} ({manifest['counts']['flags'][k]})" for k, v in FLAGS.items()},
        "pending": "No active decisions",
        "reviewed": "With decisions",
    }
    title = manifest["collection"]
    body = f"""<h1>{show(title)}</h1><p>Decisions on <b>{len(reviewed)} of {len(rows)}</b> photos ·
    {corrected} current corrections · {added} current manual entries</p>
    <form class="row filters" method="get"><label>Review queue<select name="flag">{options(flags, flag)}</select></label>
    <label>Browse by<select name="order">{options(manifest["order_labels"], order)}</select></label>
    <button type="submit">Apply</button><span>{len(ids)} photos</span></form>
    <p class="sub">Flags describe the original records. Neither order establishes when a picture was taken.</p>
    <section class="grid">"""
    for pid in ids:
        r = rows[pid]
        named = sum(face["named"] for face in r["faces"])
        status = '<span class="badge good">Has decisions</span>' if pid in reviewed else ""
        body += f"""<a class="card" href="{link("/photo", id=pid, order=order, flag=flag)}">
        <img loading="lazy" src="{link("/thumb", id=pid)}" alt="">
        <b>{show(r["filename"])}</b><br>{named} of {len(r["faces"])} faces named<br>{status}{badges(r)}</a>"""
    return page(title, body + "</section>", manifest)


def controls(key, history, csrf, hidden, new=False):
    stack = active(history)
    current = ""
    if stack:
        e = stack[-1]
        current = f'<div class="human">Human · {show(e["author"])} · {e["action"]}<br>{show(e["new_value"])}<br>{show(e["reason"])}</div>'
    if history:
        current += f"<details><summary>History ({len(history)})</summary>"
        for e in reversed(history):
            current += f"""<p>{show(e["time"])} · {show(e["author"])} · {e["action"]}</p>
            <div>{show(e["old_value"])} → {show(e["new_value"])}</div>
            <p>Reason · {show(e["reason"])}<br>Source · {show(e["source"])}</p>
            <small>{e["event_id"]} {"reverts " + e["reverts"] if e["reverts"] else ""}</small><hr>"""
        current += "</details>"
    actions = ["IDENTIFY"] if new else ["ACCEPT", "CORRECT", "UNSURE"]
    if stack:
        actions.append("UNDO")
    buttons = "".join(f'<button type="submit" name="action" value="{a}">{a}</button>' for a in actions)
    return (
        current
        + f"""<details><summary>{"Add a human identification" if new else "Review assertion"}{" or undo" if stack else ""}</summary>
    <form method="post" action="/decision">{hidden}
    <input type="hidden" name="csrf" value="{csrf}">
    <input type="hidden" name="item" value="{escape(key)}">
    <input type="hidden" name="revision" value="{history[-1]["event_id"] if history else ""}">
    <label>{"Name or notes" if new else "New value for CORRECT only"}<textarea name="value" rows="2"></textarea></label>
    <label>Reason (required)<input required name="reason"></label>
    <label>Source (optional)<input name="source"></label>
    <label>Author<input name="author" value="owner"></label>
    <small>{"Records your own assertion." if new else "ACCEPT uses the original. UNSURE records no conclusion."}
    {"UNDO reverses the last active decision." if stack else ""}</small>
    <div class="row">{buttons}</div></form></details>"""
    )


def viewer(row):
    w, h = row["width"], row["height"]
    boxes = ""
    for i, f in enumerate(row["faces"], 1):
        if f["box"]:
            x, y, right, bottom = map(float, f["box"])
            boxes += f'<span class="box" style="left:{100 * x / w}%;top:{100 * y / h}%;width:{100 * (right - x) / w}%;height:{100 * (bottom - y) / h}%"><b>{i}</b></span>'
    return f"""<div class="viewer"><div id="window" tabindex="0" aria-label="Whole photograph, scroll to pan">
    <div id="canvas"><img draggable="false" src="{link("/image", id=row["id"])}" width="{w}" height="{h}"
    style="height:auto" alt="Whole photograph">{boxes}</div></div>
    <nav><button data-zoom="1.5" aria-label="Zoom in">＋</button><button data-zoom="0.666667" aria-label="Zoom out">−</button>
    <button data-zoom="0">Fit</button><output>100%</output><small>Drag or scroll to pan · {w} × {h}</small></nav>
    {badges(row)}<p class="sub">{show(row["scan"]["label"])} · {show(row["scan"]["scan"])}
    <br>File modified · {show(row["scan"]["modified"])}</p></div>"""


def detail(manifest, rows, events, row, order, flag, ids, csrf):
    pid = row["id"]

    hidden = "".join(
        f'<input type="hidden" name="{k}" value="{escape(v)}">' for k, v in dict(id=pid, order=order, flag=flag).items()
    )

    def url(other):
        return link("/photo", id=other, order=order, flag=flag)

    def review(key):
        history = [e for e in events if e["photo_id"] == pid and e["item"] == key]
        return controls(key, history, csrf, hidden, key in human_items(row))

    def claim(key):
        a = row["assertions"][key]
        info = " · ".join(show(a[k]) for k in ("state", "origin", "author", "time") if a.get(k))
        note = (
            f"<details><summary>Source record</summary><pre>{show(a['note'])}</pre></details>" if a.get("note") else ""
        )
        title = key if key in PROVENANCE else a["kind"]
        value = show(a["value"]) if key not in row["missing"] else "missing provenance"
        if a["origin"] == AI:
            span = a["interval"]
            value = (
                f"{show(a['value']['best year'])} · "
                + (f"{span[0]}–{span[1]}" if span else "range unavailable")
                + f" · {show(a['value']['confidence'])} confidence"
            )
            note = f"<small>Estimated decade · {show(a['value']['decade'])}</small>"
        return f"""<article><div class="eyebrow">{show(title)}</div><div class="value">{value}</div>
        <p>{info}</p>{note}{review(key)}</article>"""

    nav = f'<nav><a href="{link("/", order=order, flag=flag)}">Grid</a> · {manifest["order_labels"][order]}'
    if pid in ids:
        i = ids.index(pid)
        nav += f" · {i + 1} / {len(ids)}"
        if i:
            nav += f'<a class="btn" rel="prev" href="{url(ids[i - 1])}">Previous</a>'
        if i + 1 < len(ids):
            nav += f'<a class="btn" rel="next" href="{url(ids[i + 1])}">Next</a>'

    body = nav + "</nav>" + f'<h2>{show(row["filename"])}</h2><div class="layout">' + viewer(row) + "<aside>"
    if row["conflicts"]:
        body += "<h2>Claims to compare</h2>"
        for a, b in row["conflicts"]:
            body += f"<article>{show(row['assertions'][a]['value'])} ↔ {show(row['assertions'][b]['value'])}</article>"
    for pair in row["duplicates"]:
        other = pair["other"]
        label = "Identical file" if "SHA-256" in pair["sources"] else "Possible same print · unverified"
        body += f"""<article>{label}<br>Differences · {show(", ".join(pair["differences"]) or "none flagged")}<br>
        <a href="{link("/photo", id=other, order=order)}">{show(rows[other]["filename"])}</a>
        <details><summary>Pair sources</summary>{show(pair["sources"])}</details></article>"""
    if row["history"]:
        body += '<details class="paper"><summary>Prior actions from the mirrors</summary>'
        body += "".join(f"<pre>{show(event)}</pre>" for event in row["history"]) + "</details>"
    body += "<h2>New human identification</h2><article>Whole photo · name or notes" + review("new-photo") + "</article>"
    body += "<h2>Dates and annotations</h2>"
    if "date" in row["flags"]:
        body += "<p>No photo date evidence in these mirrors.</p>"
    for key, a in row["assertions"].items():
        if key not in PROVENANCE and "face_id" not in a:
            body += claim(key)
    body += "<h2>Provenance</h2>" + "".join(claim(k) for k in PROVENANCE)
    body += f"<h2>Existing face records ({len(row['faces'])})</h2>"
    if any(not f["box"] for f in row["faces"]):
        body += "<p>Some or all boxes are unavailable. Record numbers do not indicate positions in the photo.</p>"
    for i, f in enumerate(row["faces"], 1):
        body += f"<h3>Record {i} · {show(f['id'])}</h3>"
        if not f["box"]:
            body += "<small>No box in mirror</small>"
        body += "".join(claim(k) for k in f["labels"])
        if not f["named"]:
            body += "<article>No assigned name" + review("new-face-" + f["id"]) + "</article>"
    body += "</aside></div>" + nav + "</nav>"
    return page(row["filename"], body, manifest)
