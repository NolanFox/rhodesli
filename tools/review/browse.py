"""Literal archive text only. No feedback, proposals or photo analysis in search."""

from collections import Counter


def confirmed_names(row):
    return {
        a["value"].strip()
        for a in row["assertions"].values()
        if a.get("state") == "CONFIRMED" and "face_id" in a and not a["candidate"] and not a["placeholder"]
    }


def name_counts(rows):
    return Counter(name for row in rows.values() for name in confirmed_names(row))


def matches_text(row, query, name):
    if not query and not name:
        return True
    names = confirmed_names(row)
    if name and name not in names:
        return False
    text = query.casefold()
    if not text or any(text in label.casefold() for label in names):
        return True
    for assertion in row["assertions"].values():
        if (
            assertion["kind"] not in ("caption", "note", "notes", "name", "identity", "label", "name_suggestion")
            or "face_id" in assertion
        ):
            continue
        note = assertion.get("note", {})
        status = str(note.get("status", "")).casefold()
        if assertion["kind"] == "name_suggestion" and status not in ("approved", "confirmed"):
            continue
        if status in ("rejected", "pending", "proposed", "inbox"):
            continue
        markers = [note.get(k) for k in ("source", "provenance", "author", "submitted_by", "state")]
        if any(
            str(marker).casefold() in ("machine", "model", "ai", "gemini", "system", "inbox", "proposed")
            for marker in markers
        ):
            continue
        if text in str(assertion["value"]).casefold():
            return True
    return False
