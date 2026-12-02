"""Source-labelled search over the current, private scan queue."""

import re
import unicodedata
from collections import defaultdict
from functools import lru_cache

from scripts.curator_evidence import accepted_readings
from scripts.curator_genealogy import lookup_person

_FIELDS = {
    "path": "Filename", "source": "Intake source", "custodian": "Custodian", "date": "Intake date",
    "credit": "Credit", "source_title": "Source title", "album": "Album", "branch": "Family branch",
    "event": "Occasion", "sequence": "Album position", "asset_ref": "Asset reference",
    "sha256": "Original checksum", "rights": "Intake rights", "pair_ref": "Pair reference",
    "side": "Scan side", "outcome": "Intake outcome",
}


def normalized(text):
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[^\W_]+", folded, re.UNICODE))


def query_terms(query):
    # A quoted expression stays a phrase. Loose words can match different sources on this scan.
    phrases = []
    for quoted, loose in re.findall(r'"([^"]+)"|([^"\s]+)', query):
        value = normalized(quoted or loose)
        phrases.extend([value] if quoted and value else value.split())
    return tuple(dict.fromkeys(phrases))


def queue_matches(items, filters, workspace):
    scoped = [
        item for item in items if not item.is_companion
        and (not filters["collection"] or item.collection_ref == filters["collection"])
        and (not filters["state"] or item.state == filters["state"])
        and any(all(not filters[k] or filters[k] == a[k] for k in ("album", "branch")) for a in item.assets)
    ]
    if not filters["q"].strip():
        return scoped, {}
    terms = query_terms(filters["q"])
    if not terms:
        return [], {}
    bundles = {item.bundle for item in scoped}
    readings = {bundle: accepted_readings(bundle) for bundle in bundles}
    companions = defaultdict(list)
    for item in items:
        if item.bundle in bundles and item.is_companion:
            for asset in item.assets:
                if asset["pair_ref"]:
                    companions[item.batch_id, asset["pair_ref"]].append((item, asset))

    @lru_cache(maxsize=None)
    def person_name(scope, ref):
        return lookup_person(workspace, scope, ref) if ref else None

    hits = {}
    for item in scoped:
        fields = [("Title", item.display_title), ("Collection", item.collection)]
        for asset in item.assets:
            fields.extend((label, asset.get(key, "")) for key, label in _FIELDS.items())
            for other, alias in companions.get((item.batch_id, asset["pair_ref"]), []):
                fields.append(("Paired scan", alias["path"]))
                fields.extend(readings[item.bundle].get(other.photo_id, []))
        for region in item.regions:
            head = item.head(region)
            if head and head["state"] != "retracted":
                fields.append(("Review note", head["evidence"]))
                ref = head.get("vault_person_ref") or ""
                if ref and head["state"] == "human_confirmed":
                    fields.append(("Confirmed person reference", ref))
                    if record := person_name(item.collection_ref, ref):
                        fields.extend(("Confirmed person", name) for name in [record["name"], *record["alternate_names"]])
        fields.extend(readings[item.bundle].get(item.photo_id, []))
        matched = set()
        reasons = []
        for label, text in fields:
            if not text:
                continue
            content = normalized(text)
            found = {term for term in terms if term in content}
            if found - matched:
                # Keep a short source excerpt around the first term, including non-Latin and accented text.
                words = text.split()
                at = next((i for i, word in enumerate(words) if any(t.split()[0] in normalized(word) for t in found)), 0)
                start = max(0, at - 3)
                excerpt = ("…" if start else "") + " ".join(words[start:start + 12])
                if len(words) > start + 12:
                    excerpt += "…"
                reasons.append((label, excerpt[:160]))
                matched.update(found)
            if len(matched) == len(terms):
                hits[item.key] = reasons
                break
    return [item for item in scoped if item.key in hits], hits
