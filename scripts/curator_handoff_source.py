"""Explicit projections of accepted evidence for a named private destination."""

from scripts.curator_evidence import list_proposals

MAX_EVIDENCE = 12


def selected_evidence(item, selections):
    if len(selections) > MAX_EVIDENCE or len(set(selections)) != len(selections):
        raise ValueError("Choose up to twelve distinct evidence entries.")
    rows = {
        f"{r['id']}|{r['decision']['revision']}": r
        for r in list_proposals(item.bundle, item.photo_id)
        if r["state"] == "accepted"
    }
    result = []
    for selected in selections:
        if selected not in rows:
            raise ValueError("The selected evidence changed. Reopen sharing and review the current wording.")
        row = rows[selected]
        result.append(
            {
                "proposal": row["id"],
                "revision": row["decision"]["revision"],
                "kind": row["kind"],
                "wording": row["decision"]["reviewed_text"],
                "source_asset_ref": row["source_asset_ref"],
                "source_sha256": row["source_sha256"],
                "locator": row["locator"],
                "citation": row["citation"],
                "provenance": row["provenance"],
                "confidence": row["confidence"],
            }
        )
    return result


def check_current(item, context):
    if not item:
        raise ValueError("Reopen the source workspace before exporting reviewed evidence.")
    packed = [f"{r['proposal']}|{r['revision']}" for r in context["evidence"]]
    if selected_evidence(item, packed) != context["evidence"]:
        raise ValueError("The approved evidence changed. Review the new source details.")
