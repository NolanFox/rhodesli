"""Read and record human decisions about a photo's historical date."""

import json


class DateReviewConflict(Exception):
    """The proposal changed after the reviewer opened it."""


def date_review_context(label: dict) -> str:
    """Bind a submission to the date and provenance shown in the review UI."""
    return json.dumps(
        {
            "estimated_decade": label.get("estimated_decade"),
            "best_year_estimate": label.get("best_year_estimate"),
            "source": label.get("source") or "gemini",
        },
        separators=(",", ":"),
    )


def load_archive_date_reviews() -> dict:
    """Fetch only the latest effective dates, without reviewer identities."""
    from app.supabase_data import get_supabase_client

    client = get_supabase_client()
    if not client:
        return {}

    latest = {}
    size = 1000
    while True:
        start = len(latest)
        rows = client.rpc("read_archive_date_reviews").range(start, start + size - 1).execute().data or []
        latest.update({row["photo_id"]: row["effective"] for row in rows})
        if len(rows) < size:
            return latest


def record_archive_date_review(photo_id: str, view_id: str, context: str, year: int | None, actor_id: str) -> dict:
    """Commit a review under a photo lock before acknowledging it."""
    from postgrest.exceptions import APIError

    from app.supabase_data import get_supabase_client

    seen = json.loads(context)
    if not isinstance(seen, dict):
        raise ValueError("Invalid date review context.")
    client = get_supabase_client()
    if not client:
        raise ConnectionError("Date review storage is unavailable.")
    try:
        reviewed = (
            client.rpc(
                "record_archive_date_review",
                {
                    "p_photo_id": photo_id,
                    "p_view_id": view_id,
                    "p_seen": seen,
                    "p_year": year,
                    "p_reviewer": actor_id,
                },
            )
            .execute()
            .data
        )
    except APIError as exc:
        if exc.code == "40001":
            raise DateReviewConflict from exc
        raise
    if not isinstance(reviewed, dict) or reviewed.get("source") != "human":
        raise ConnectionError("Date review storage did not confirm the decision.")
    return reviewed
