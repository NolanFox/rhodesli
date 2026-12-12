"""
Natural Language Query Executor — runs parsed intents against Supabase.

Takes the output of rhodesli_ml.nl_query.parse_query_intent() and
executes the appropriate queries against Supabase tables.

All queries use parameterized Supabase client methods (ilike, gte, lte)
— no string interpolation for SQL.
"""

import logging
import re
from typing import Any

from app.utils import _pl
from core.photo_dates import resolve_photo_date

logger = logging.getLogger(__name__)


def _sanitize_postgrest_value(value: str) -> str:
    """Strip PostgREST metacharacters to prevent filter injection via .or_().

    Security audit Finding 1 (Session 134): .or_() takes raw PostgREST filter
    strings. Commas, periods, and parens in values can alter filter logic.
    """
    return re.sub(r"[^a-zA-Z0-9 '\-]", "", value)


def _escape_ilike(value: str) -> str:
    """Escape ILIKE special characters (%, _) in user-provided search terms.

    Security audit Finding 2 (Session 134): unescaped % matches all rows,
    _ matches any single character.
    """
    return value.replace("%", r"\%").replace("_", r"\_")


def execute_query(intent_result: dict[str, Any], supabase_client=None) -> dict[str, Any]:
    """
    Execute a parsed NL query intent against Supabase.

    Args:
        intent_result: Output from parse_query_intent()
        supabase_client: Supabase client (from get_supabase_client())

    Returns:
        dict with:
          - result_type: one of "persons", "photos", "aggregate", "message"
          - items: list of result dicts (for persons/photos)
          - message: str (for message/aggregate types)
          - query_summary: human-readable description of what was searched
    """
    intent = intent_result.get("intent", "unknown")

    if supabase_client is None:
        return {
            "result_type": "message",
            "items": [],
            "message": "Search is temporarily unavailable (database not connected).",
            "query_summary": "Database unavailable",
        }

    try:
        if intent == "person_search":
            return _execute_person_search(intent_result, supabase_client)
        elif intent == "photo_filter":
            return _execute_photo_filter(intent_result, supabase_client)
        elif intent == "aggregate":
            return _execute_aggregate(intent_result, supabase_client)
        elif intent == "relationship":
            return _execute_relationship(intent_result)
        else:
            return _execute_unknown(intent_result)
    except Exception:
        logger.exception("NL query execution failed for intent=%s", intent)
        return {
            "result_type": "message",
            "items": [],
            "message": "Something went wrong executing your search. Please try again.",
            "query_summary": "Error",
        }


def _execute_person_search(intent_result: dict, sb) -> dict[str, Any]:
    """Search identities by name using ILIKE."""
    name = intent_result.get("entities", {}).get("name", "")
    if not name:
        return {
            "result_type": "message",
            "items": [],
            "message": "Please provide a name to search for.",
            "query_summary": "Empty name search",
        }

    result = (
        sb.table("identities")
        .select("identity_id, name, state, anchor_ids")
        .ilike("name", f"%{_escape_ilike(name)}%")
        .neq("state", "MERGED")
        .limit(50)
        .execute()
    )

    items = []
    for row in result.data or []:
        anchor_ids = row.get("anchor_ids") or []
        if isinstance(anchor_ids, str):
            import json

            try:
                anchor_ids = json.loads(anchor_ids)
            except (json.JSONDecodeError, TypeError):
                anchor_ids = []
        items.append(
            {
                "identity_id": row["identity_id"],
                "name": row.get("name", "Unknown"),
                "state": row.get("state", "INBOX"),
                "face_count": len(anchor_ids),
            }
        )

    return {
        "result_type": "persons",
        "items": items,
        "message": f'Found {len(items)} {"person" if len(items) == 1 else "people"} matching "{name}"',
        "query_summary": f'People matching "{name}"',
    }


def _date_candidates(sb, scalar_query):
    """Keep scalar matches first, then consider estimates stored only in the label JSON."""
    yield from scalar_query.limit(100).execute().data or []

    # Null scalar rows can include unrelated years. Page in a stable order so the
    # result limit applies to matches, not the first batch of unfiltered labels.
    offset = 0
    page_size = 100
    while True:
        page = (
            sb.table("date_labels")
            .select("photo_id, data")
            .is_("best_year_estimate", "null")
            .order("photo_id")
            .range(offset, offset + page_size - 1)
            .execute()
        )
        rows = page.data or []
        yield from rows
        if len(rows) < page_size:
            return
        offset += page_size


def _matching_dates(sb, periods):
    """Use the same representative year and literal caption as the photo grid."""
    from app import main
    from app.components.photo_analysis import _date_caption, _date_fields

    query = sb.table("date_labels").select("photo_id, best_year_estimate, data")
    for low, high in periods:
        if low == high:
            query = query.eq("best_year_estimate", low)
        else:
            if low is not None:
                query = query.gte("best_year_estimate", low)
            if high is not None:
                query = query.lte("best_year_estimate", high)

    dates = {}
    registry = None
    for row in _date_candidates(sb, query):
        pid = row["photo_id"]
        label = _date_fields(row.get("data"))
        if row.get("best_year_estimate") is not None:
            label["best_year_estimate"] = row["best_year_estimate"]
        # The registry holds archive-entered dates under the original photo ID.
        # The photos table does not always have the optional date_taken columns.
        if registry is None:
            registry = main.load_photo_registry()
        date = resolve_photo_date(registry.get_metadata(pid), label)
        if date.year is None or any(
            (low is not None and date.year < low) or (high is not None and date.year > high) for low, high in periods
        ):
            continue
        dates[pid] = (date.year, _date_caption(date, label))
        if len(dates) == 50:
            break
    return dates


def _execute_photo_filter(intent_result: dict, sb) -> dict[str, Any]:
    """Filter photos by decade, year, location, or type.

    Temporal filters query the date_labels table (not photos — photos has no
    date_estimate column). Non-temporal filters query photos directly.
    """
    filters = intent_result.get("filters", {})

    has_temporal = any(k in filters for k in ("decade", "year", "year_start", "year_end"))
    query_desc_parts = []
    dates = {}

    if has_temporal:
        periods = []

        if "decade" in filters:
            decade_str = filters["decade"]  # e.g. "1940s"
            decade_start = int(decade_str.rstrip("s"))
            decade_end = decade_start + 9
            periods.append((decade_start, decade_end))
            query_desc_parts.append(f"from the {decade_str}")

        if "year" in filters:
            year = filters["year"]
            periods.append((year, year))
            query_desc_parts.append(f"from {year}")

        if "year_start" in filters:
            periods.append((filters["year_start"], None))
            query_desc_parts.append(f"after {filters['year_start']}")

        if "year_end" in filters:
            periods.append((None, filters["year_end"]))
            query_desc_parts.append(f"before {filters['year_end']}")

        dates = _matching_dates(sb, periods)
        if not dates:
            return {
                "result_type": "photos",
                "items": [],
                "message": f"No photos found {', '.join(query_desc_parts)}",
                "query_summary": "Photos " + ", ".join(query_desc_parts),
            }

        query = (
            sb.table("photos")
            .select("photo_id, path, source, collection, upload_date")
            .in_("photo_id", list(dates))
        )
    else:
        query = sb.table("photos").select("photo_id, path, source, collection, upload_date")

    # Location and photo_type filters only work on non-temporal queries (direct photos table).
    # For temporal queries (date_labels join), these would need PostgREST nested filters
    # which aren't supported yet — skip gracefully.
    if not has_temporal:
        # Location filter — SEC-001: sanitize + escape before .or_()
        if "location" in filters:
            loc = _escape_ilike(_sanitize_postgrest_value(filters["location"]))
            query = query.or_(f"source.ilike.%{loc}%,collection.ilike.%{loc}%")
            query_desc_parts.append(f"from {filters['location']}")

        # Photo type filter — SEC-001: sanitize + escape before .or_()
        if "photo_type" in filters:
            ptype = _escape_ilike(_sanitize_postgrest_value(filters["photo_type"]))
            query = query.or_(f"source.ilike.%{ptype}%,collection.ilike.%{ptype}%")
            query_desc_parts.append(f"{filters['photo_type']} photos")

    result = query.limit(50).execute()

    items = []
    for row in result.data or []:
        date_est, date_label = dates.get(row["photo_id"], (None, None))
        items.append(
            {
                "photo_id": row["photo_id"],
                "path": row.get("path", ""),
                "source": row.get("source", ""),
                "collection": row.get("collection", ""),
                "date_estimate": date_est,
                "date_label": date_label,
            }
        )

    query_summary = "Photos " + ", ".join(query_desc_parts) if query_desc_parts else "Photos"

    return {
        "result_type": "photos",
        "items": items,
        "message": f"Found {len(items)} photo{'s' if len(items) != 1 else ''} {', '.join(query_desc_parts)}",
        "query_summary": query_summary,
    }


def _execute_aggregate(intent_result: dict, sb) -> dict[str, Any]:
    """Return archive-wide counts."""
    photo_result = sb.table("photos").select("photo_id", count="exact").execute()
    identity_result = sb.table("identities").select("identity_id", count="exact").neq("state", "MERGED").execute()

    photo_count = photo_result.count if photo_result.count is not None else 0
    identity_count = identity_result.count if identity_result.count is not None else 0

    message = (
        f"The archive contains {_pl(photo_count, 'photo')} and "
        f"{_pl(identity_count, 'identified person', 'identified people')}."
    )

    return {
        "result_type": "aggregate",
        "items": [],
        "message": message,
        "query_summary": "Archive statistics",
        "counts": {
            "photos": photo_count,
            "identities": identity_count,
        },
    }


def _execute_relationship(intent_result: dict) -> dict[str, Any]:
    """Placeholder for relationship queries."""
    name = intent_result.get("entities", {}).get("name", "someone")
    rel_type = intent_result.get("relationship_type", "relative")
    return {
        "result_type": "message",
        "items": [],
        "message": (
            f"Relationship queries are coming soon. "
            f"We're working on connecting family relationships in the archive. "
            f'Try searching for "{name}" by name instead.'
        ),
        "query_summary": f"{rel_type.title()} of {name}",
    }


def _execute_unknown(intent_result: dict) -> dict[str, Any]:
    """Return helpful suggestions for unrecognized queries."""
    return {
        "result_type": "message",
        "items": [],
        "message": (
            "I'm not sure what you're looking for. Try a name, a decade or a location.\n"
            'You can also ask "How many photos are in the archive?"'
        ),
        "query_summary": "Suggestions",
    }


def execute_scoped_query(intent_result, scope, registry, photos, labels):
    """Use the same authorized snapshot as browse, including before applying a result cap."""
    from app import main
    from app.browse_routes import _visible_search, visible_face_entries
    from app.components.photo_analysis import _date_caption, _indexed_photo_date, _photo_date_documents

    if scope.mode != "scoped":
        raise ValueError("Scoped search requires a resolved archive")
    intent = intent_result.get("intent")
    if intent == "relationship":
        return _execute_relationship(intent_result)
    if intent not in {"aggregate", "person_search", "photo_filter"}:
        return _execute_unknown(intent_result)

    def people():
        for row in registry.list_identities():
            if row.get("merged_into") or row.get("state") == "MERGED" or not row.get("identity_id"):
                continue
            if scope.identity(row["identity_id"]):
                yield row

    if intent == "aggregate":
        count = sum(scope.photo(pid) for pid in photos)
        identities = sum(1 for _ in people())
        return dict(
            result_type="aggregate",
            items=[],
            query_summary="Archive statistics",
            message=f"The archive contains {_pl(count, 'photo')} and {_pl(identities, 'person', 'people')}.",
            counts={"photos": count, "identities": identities},
        )

    items = []
    if intent == "person_search":
        name = intent_result.get("entities", {}).get("name", "").strip()
        for row in people():
            if name and name.casefold() in (row.get("name") or "").casefold():
                items.append(
                    dict(
                        identity_id=row["identity_id"],
                        name=row["name"],
                        state=row.get("state", "INBOX"),
                        face_count=len(visible_face_entries(row, scope)),
                    )
                )
            if len(items) == 50:
                break
        return dict(
            result_type="persons",
            items=items,
            query_summary=f'People matching "{name}"',
            message=f"Found {_pl(len(items), 'matching person', 'matching people')}",
        )

    filters = intent_result.get("filters", {})
    low = high = None
    if "decade" in filters:
        low = int(str(filters["decade"]).rstrip("s"))
        high = low + 9
    if "year" in filters:
        low = high = int(filters["year"])
    if "year_start" in filters:
        low = int(filters["year_start"])
    if "year_end" in filters:
        high = int(filters["year_end"])
    terms = [str(filters[key]).casefold() for key in ("location", "photo_type") if key in filters]
    docs = _visible_search(main._load_search_index(), scope)
    indexed = _photo_date_documents(docs, (pid for pid in photos if scope.photo(pid)), scope.rows)
    for pid, doc in indexed.items():
        row = photos[pid]
        category = f"{row.get('source', '')} {row.get('collection', '')}".casefold()
        if any(term not in category for term in terms):
            continue
        date, evidence = _indexed_photo_date(doc, row, labels)
        year = date.year
        if low is not None and (year is None or year < low):
            continue
        if high is not None and (year is None or year > high):
            continue
        items.append(
            dict(
                photo_id=pid,
                path=row.get("filename") or row.get("path", ""),
                source=row.get("source", ""),
                collection=row.get("collection", ""),
                date_label=_date_caption(date, evidence),
            )
        )
        if len(items) == 50:
            break
    return dict(
        result_type="photos", items=items, query_summary="Photos", message=f"Found {_pl(len(items), 'photo')}"
    )
