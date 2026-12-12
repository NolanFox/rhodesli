"""Immutable, server-held drafts. Only the random submission key travels in the signed session."""

import logging
import uuid
from copy import deepcopy
from datetime import datetime, timezone

from app import supabase_data


def stash(session, fields):
    draft = dict(fields)
    draft.setdefault("annotation_id", str(uuid.uuid4()))
    draft.setdefault("submitted_at", datetime.now(timezone.utc).isoformat())
    try:
        db = supabase_data.get_supabase_client()
        result = db.rpc("archive_stash_annotation", {"p_draft": deepcopy(draft)}).execute()
        row, = result.data
        if getattr(result, "error", None) or row["annotation_id"] != draft["annotation_id"] or row["data"] != draft:
            return False
    except Exception:
        logging.warning("Draft storage could not be confirmed")
        return False
    session["pending_annotation"] = draft["annotation_id"]
    return True


def load(session):
    key = session.get("pending_annotation")
    if isinstance(key, dict):
        # Upgrade an existing signed cookie in place without losing a pending submission.
        if not stash(session, key):
            return None
        key = session["pending_annotation"]
    if not isinstance(key, str):
        return None
    try:
        db = supabase_data.get_supabase_client()
        result = db.table("archive_annotation_drafts").select("*").eq("annotation_id", key).execute()
        row, = result.data
        draft = row["data"]
        if not getattr(result, "error", None) and row["annotation_id"] == draft["annotation_id"] == key:
            return draft
    except Exception:
        logging.warning("Draft lookup unavailable")
    return None
