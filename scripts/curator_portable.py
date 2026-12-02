"""Self-contained relative review copies and bounded private replies."""

import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from html import escape

from scripts.curator_evidence import bounded_text
from scripts.curator_exchange import MAX_ITEMS


MAX_REPLY_BYTES = 128 * 1024
_REPLY_SCHEMA = "rhodesli-relative-reply/1"
_SCRIPT = """const form = document.querySelector('form');
const cards = Array.from(form.querySelectorAll('article'));
const status = document.getElementById('status');
const fields = Array.from(form.querySelectorAll('textarea'));
let position = 0;
const pager = document.getElementById('pager');
function showCard(index, focus) {
  position = index;
  cards.forEach((card, n) => { card.hidden = n !== index; });
  pager.querySelector('[data-prev]').disabled = index === 0;
  pager.querySelector('[data-next]').disabled = index === cards.length - 1;
  pager.querySelector('output').textContent = 'Photo ' + (index + 1) + ' of ' + cards.length;
  if (focus) cards[index].querySelector('h2').focus();
}
if (cards.length > 1) {
  pager.hidden = false;
  pager.querySelector('[data-prev]').addEventListener('click', () => showCard(position - 1, true));
  pager.querySelector('[data-next]').addEventListener('click', () => showCard(position + 1, true));
  showCard(0, false);
}
function report(message) {
  status.textContent = message;
  status.focus();
}
const resume = document.getElementById('resume');
resume.addEventListener('change', async () => {
  const file = resume.files[0];
  if (!file) return;
  try {
    if (file.size > 131072) throw Error();
    const reply = JSON.parse(await file.text());
    if (reply.schema !== form.dataset.schema || reply.packet !== form.dataset.packet || reply.code !== form.dataset.code
        || !Array.isArray(reply.suggestions) || !reply.suggestions.length || reply.suggestions.length > fields.length) throw Error();
    const changes = new Map();
    for (const row of reply.suggestions) {
      const field = fields.find(f => f.name === row.item);
      if (!field || changes.has(field) || typeof row.text !== 'string' || !row.text.trim() || row.text.length > 2000) throw Error();
      if (field.value.trim() && field.value !== row.text) {
        report('This file has different wording for a reply you already typed. Your current wording is still here.');
        return;
      }
      changes.set(field, row.text);
    }
    const alreadySent = document.getElementById('already-sent').checked;
    changes.forEach((text, field) => {
      field.value = text;
      if (alreadySent) {
        field.readOnly = true;
        field.closest('article').querySelector('[data-returned]').hidden = false;
      }
    });
    const firstBlank = fields.findIndex(f => !f.value.trim());
    if (cards.length > 1) showCard(firstBlank < 0 ? 0 : firstBlank, false);
    report(alreadySent ? 'Earlier replies restored. Saving will include only new replies.'
                       : 'Restored ' + changes.size + (changes.size === 1 ? ' reply.' : ' replies.'));
  } catch {
    report('Choose a saved reply from this photo copy. Your current wording is still here.');
  } finally {
    resume.value = '';
  }
});
form.addEventListener('submit', event => {
  event.preventDefault();
  const suggestions = fields.filter(field => !field.readOnly && field.value.trim()).map(field => ({
    item: field.name,
    text: field.value,
  }));
  if (!suggestions.length) {
    status.textContent = 'Write at least one suggestion before saving.';
    status.focus();
    return;
  }
  const reply = {schema: form.dataset.schema, packet: form.dataset.packet, code: form.dataset.code, suggestions};
  const url = URL.createObjectURL(new Blob([JSON.stringify(reply, null, 2)], {type: 'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'rhodesli-relative-reply.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  status.textContent = 'Reply saved. Return the file privately to the person who gave you this copy.';
  status.focus();
});"""
_HASH = base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode("ascii")
_STYLE = """
:root { background:#faf7ef; color:#241d16; font:16px/1.55 system-ui,sans-serif; }
* { box-sizing:border-box; } main { max-width:49rem; margin:auto; padding:1rem 1rem 3rem; }
h1, h2 { font-family:Georgia, serif; line-height:1.2; } h1 { font-size:clamp(1.8rem,6vw,3.25rem); }
article { margin:1.5rem 0; padding-top:.75rem; border-top:1px solid #cfc5b4; }
figure {margin:0;} figcaption {margin-top:.55rem;} img {display:block; width:auto; max-width:100%; max-height:36rem;}
p {overflow-wrap:anywhere;} .credit {color:#63594d;} label {display:block;margin-top:.75rem;}
textarea {display:block;width:100%;min-height:5rem;margin-top:.35rem;padding:.55rem;font:inherit;color:inherit;
  background:#fffdfa;border:1px solid #796e60;border-radius:4px;}
nav[hidden],article[hidden] {display:none;}
nav {display:flex;align-items:center;justify-content:space-between;gap:.5rem;}
nav button {background:#f2e9dc;color:inherit;} button:disabled {opacity:.55;}
summary {cursor:pointer;min-height:2.75rem;padding-top:.45rem;}
button {min-height:2.75rem;background:#623815;color:white;padding:.5rem 1rem;border:0;border-radius:4px;font:inherit;}
:focus-visible {outline:3px solid #007271;outline-offset:3px;}
"""


def render_packet(packet, code, expires_at, recipient, rows):
    expiry = datetime.fromtimestamp(expires_at, UTC).strftime("%B %d, %Y at %H:%M UTC")
    cards = []
    for index, row in enumerate(rows, 1):
        image = ""
        if row["image"]:
            encoded = base64.b64encode(row["image"]).decode("ascii")
            description = "Approved region crop" if row["variant"].startswith("crop:") else "Approved photograph"
            image = f'<img src="data:image/jpeg;base64,{encoded}" alt="{description}">'
        caption = f"<p>{escape(row['caption'])}</p>" if row["caption"] else ""
        credit = f"<p class=credit>{escape(row['credit'])}</p>"
        cards.append(
            f'<article><h2 tabindex="-1">Photo {index}</h2>'
            f"<figure>{image}<figcaption>{caption}{credit}</figcaption></figure>"
            f'<label for="reply-{index}">What do you recognize or want to correct in photo {index}? '
            f'<textarea id="reply-{index}" name="{row["id"]}" maxlength="2000"></textarea></label>'
            '<p data-returned hidden>You marked this reply as already sent.</p></article>'
        )
    policy = f"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-{_HASH}'; form-action 'none'; base-uri 'none'"
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">'
        f"<title>Private photo review</title><style>{_STYLE}</style><main><h1>Private photo review</h1>"
        f"<p>Prepared for {escape(recipient)}.</p>"
        f"<p>This copy stays on your device. Return a reply privately by {expiry}. The curator may close replies sooner.</p>"
        "<p>If you recognize something or have a caption suggestion, write a reply below. Saving it only downloads a file.</p>"
        f'<form data-schema="{_REPLY_SCHEMA}" data-packet="{packet}" data-code="{code}">'
        + "".join(cards) +
        '<nav id="pager" aria-label="Photos in this copy" hidden><button type="button" data-prev>Previous</button>'
        '<output aria-live="polite"></output><button type="button" data-next>Next</button></nav>'
        '<button>Save private reply</button><p role="status" tabindex="-1" id="status"></p><details><summary>Continue a saved reply</summary>'
        '<label><input id="already-sent" type="checkbox"> I already sent this file. Save only replies for additional photos.</label>'
        '<label>Saved reply file<input id="resume" type="file" accept=".json,application/json"></label>'
        '<p>Open a reply saved from this copy to continue writing on this device.</p></details></form>'
        "<noscript><p>Enable JavaScript to save a reply file. You can still read the approved items.</p></noscript></main>"
        f"<script>{_SCRIPT}</script></html>"
    ).encode("utf-8")


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("The reply file contains duplicate fields.")
    return result


def read_reply(payload):
    if not payload or len(payload) > MAX_REPLY_BYTES:
        raise ValueError("Choose one valid reply file smaller than 128 KB.")
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("The saved reply file is not valid JSON.") from None
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "packet", "code", "suggestions"}
        or data["schema"] != _REPLY_SCHEMA
        or not isinstance(data["packet"], str)
        or not re.fullmatch(r"[0-9a-f]{32}", data["packet"])
        or not isinstance(data["code"], str)
        or not isinstance(data["suggestions"], list)
        or not 1 <= len(data["suggestions"]) <= MAX_ITEMS
    ):
        raise ValueError("Choose a reply saved from a private photo review packet.")
    suggestions = []
    for row in data["suggestions"]:
        if (
            not isinstance(row, dict)
            or set(row) != {"item", "text"}
            or not isinstance(row["item"], str)
            or not re.fullmatch(r"[0-9a-f]{32}", row["item"])
        ):
            raise ValueError("The reply file contains an invalid item.")
        suggestions.append((row["item"], bounded_text(row["text"], "Suggestion", maximum=2000)))
    return data["packet"], data["code"], suggestions
