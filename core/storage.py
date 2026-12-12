"""
Storage abstraction for photos and face crops.

Supports two modes:
- Local mode (default): serves from filesystem via app routes
- R2 mode: keeps restricted archive media on gated app routes

Local development uses local mode by default. Production uses R2 mode
when STORAGE_MODE=r2 and R2_PUBLIC_URL are set.

Environment variables:
- STORAGE_MODE: "local" (default) or "r2"
- R2_PUBLIC_URL: Base URL for R2 bucket (e.g., "https://pub-xxx.r2.dev")
"""

import json
import logging
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

logger = logging.getLogger(__name__)

# Storage configuration
STORAGE_MODE = os.getenv("STORAGE_MODE", "local")  # "local" or "r2"
R2_PUBLIC_URL = os.getenv("R2_PUBLIC_URL", "").rstrip("/")

# R2 write credentials (optional — only needed for upload persistence)
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET_NAME = os.getenv("R2_BUCKET_NAME", "")


def is_r2_mode() -> bool:
    """Check if running in R2 mode (photos served from Cloudflare R2)."""
    return STORAGE_MODE == "r2" and bool(R2_PUBLIC_URL)


_media_scope = ContextVar("storage_media_scope", default=None)


@contextmanager
def media_scope(scope):
    """Apply publication policy without enabling archive-specific UI in local JSON mode."""
    token = _media_scope.set(scope)
    try:
        yield
    finally:
        _media_scope.reset(token)


def _anonymous_media(community: dict) -> bool:
    """An object link can be reused without the current viewer's session."""
    from app.archive_visibility import visible

    if not isinstance(community, dict) or not community.get("slug"):
        return False
    if "privacy" not in community:
        # Only the offline JSON archive can rely on the schema default.
        from app.archive_scope import database_required

        if database_required():
            return False
    return visible(community, None, "/photos/{filename:path}")


def _request_media_scope():
    import sys

    module = sys.modules.get("app.archive_scope")
    scope = module.current_scope() if module and hasattr(module, "current_scope") else None
    return scope if scope is not None else _media_scope.get()


def private_media_request() -> bool:
    """A gated original must be available locally when the archive is private."""
    scope = _request_media_scope()
    return scope is not None and not _anonymous_media(scope.community)


def _archive_path(key: str | None, local: str) -> str | None:
    """Return the gated path unless a direct object link is safe in this request."""
    scope = _request_media_scope()
    if scope is None:  # Standalone storage callers have no HTTP request.
        return None
    community = scope.community if isinstance(scope.community, dict) else {}
    if is_r2_mode():
        # Temporary uploads have no registered archive key. Their direct
        # previews are available only to the unscoped local tools.
        published = scope.mode == "open" if key is None else scope.media(key)
        if published and _anonymous_media(community):
            return None
    slug = community.get("slug")
    if scope.mode == "open" or not slug or slug == "rhodes":
        return local
    return f"/c/{slug}{local}"


def project_media_urls(value):
    """Recheck stored object links at display time without editing cached metadata.

    Only canonical links that the current request can generate again may be
    replayed. A citation or attachment can refer to a different archive's key.
    """
    if not R2_PUBLIC_URL or _request_media_scope() is None:
        return value
    host = urlsplit(R2_PUBLIC_URL).hostname
    if not host:
        return value
    object_url = re.compile(
        rf"""(?:https?:)?//{re.escape(host)}\.?(?::\d+)?(?=[/?#\s]|$)[^\s<>"']*""", re.IGNORECASE
    )

    def published(match):
        url = match.group()
        for folder, build in (("raw_photos", get_photo_url), ("crops", get_crop_url_by_filename)):
            prefix = f"{R2_PUBLIC_URL}/{folder}/"
            if url.startswith(prefix) and build(unquote(url[len(prefix):])) == url:
                return url
        return ""

    def project(item):
        if isinstance(item, str):
            return object_url.sub(published, item) if "//" in item else item
        if isinstance(item, dict):
            return {k: project(v) for k, v in item.items() if not isinstance(k, str) or project(k) == k}
        if isinstance(item, list):
            return [project(v) for v in item]
        return item

    return project(value)


def get_photo_url(photo_path: str) -> str:
    """
    Get URL for a full photo.

    Args:
        photo_path: Path to photo, can be:
            - Just filename: "photo.jpg"
            - Relative path: "raw_photos/photo.jpg"
            - Full path: "/path/to/raw_photos/photo.jpg"

    Returns:
        URL to access the photo (either local route or R2 URL)
    """
    # Extract just the filename
    filename = Path(photo_path).name
    url = _archive_path(f"photos/{filename}", f"/photos/{quote(filename)}")
    if url:
        return url

    if is_r2_mode():
        # R2 mode: return public R2 URL
        return f"{R2_PUBLIC_URL}/raw_photos/{quote(filename)}"
    else:
        # Local mode: return local route
        return f"/photos/{quote(filename)}"


def get_crop_url(identity_id: str, face_index: int = 0) -> str:
    """
    Get URL for a face crop image.

    Args:
        identity_id: The identity UUID
        face_index: Which face crop (default 0 for primary)

    Returns:
        URL to access the crop (either local static or R2 URL)
    """
    crop_filename = f"{identity_id}_{face_index}.jpg"
    url = _archive_path(f"crops/{crop_filename}", f"/static/crops/{quote(crop_filename)}")
    if url:
        return url

    if is_r2_mode():
        # R2 mode: return public R2 URL
        return f"{R2_PUBLIC_URL}/crops/{quote(crop_filename)}"
    else:
        # Local mode: return static file route
        return f"/static/crops/{crop_filename}"


def get_crop_url_by_filename(crop_filename: str) -> str:
    """
    Get URL for a face crop image by its filename.

    Unlike get_crop_url() which constructs the filename from identity_id,
    this takes the filename directly. Used when the crop filename is already
    resolved (e.g., from resolve_face_image_url).

    Args:
        crop_filename: Crop filename like "inbox_abc123.jpg" or "photo_22.5_0.jpg"

    Returns:
        URL to access the crop (either local static or R2 URL)
    """
    url = _archive_path(f"crops/{crop_filename}", f"/static/crops/{quote(crop_filename)}")
    if url:
        return url
    if is_r2_mode():
        # R2 mode: return public R2 URL
        return f"{R2_PUBLIC_URL}/crops/{quote(crop_filename)}"
    else:
        # Local mode: return static file route
        return f"/static/crops/{quote(crop_filename)}"


# =============================================================================
# Crop image fallback placeholder
# =============================================================================

# Inline SVG silhouette placeholder for broken face crop images.
# Used by the global JS error handler in app/main.py and available
# for server-side onerror attributes via CROP_FALLBACK_ONERROR.
CROP_FALLBACK_SVG = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
    "viewBox='0 0 100 100'%3E%3Crect width='100' height='100' fill='%231e293b'/%3E"
    "%3Ccircle cx='50' cy='38' r='18' fill='%23475569'/%3E"
    "%3Cellipse cx='50' cy='80' rx='28' ry='22' fill='%23475569'/%3E%3C/svg%3E"
)

CROP_FALLBACK_ONERROR = f"this.onerror=null;this.src='{CROP_FALLBACK_SVG}';this.alt='Photo unavailable'"


# =============================================================================
# R2 Write Operations (for upload persistence)
# =============================================================================

_r2_client = None


def can_write_r2() -> bool:
    """Check if R2 write credentials are configured."""
    return bool(R2_ACCOUNT_ID and R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY and R2_BUCKET_NAME)


def _get_r2_client():
    """Get or create a boto3 S3 client for R2 writes."""
    global _r2_client
    if _r2_client is not None:
        return _r2_client

    import boto3

    endpoint_url = f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
    _r2_client = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
    )
    return _r2_client


def upload_bytes_to_r2(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload bytes to R2 and return the public URL.

    Args:
        key: R2 object key (e.g., "uploads/compare/abc123.jpg")
        data: File content as bytes
        content_type: MIME type

    Returns:
        Public URL for the uploaded object
    """
    client = _get_r2_client()
    client.put_object(
        Bucket=R2_BUCKET_NAME,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    return f"{R2_PUBLIC_URL}/{key}"


def download_bytes_from_r2(key: str) -> bytes | None:
    """Download bytes from R2. Returns None if not found."""
    try:
        client = _get_r2_client()
        response = client.get_object(Bucket=R2_BUCKET_NAME, Key=key)
        return response["Body"].read()
    except Exception:
        return None


def get_upload_url(upload_key: str) -> str:
    """Get an upload preview URL without bypassing archive restrictions."""
    if is_r2_mode() and R2_PUBLIC_URL:
        local = f"/uploads/{quote(upload_key.removeprefix('uploads/'))}"
        return _archive_path(None, local) or f"{R2_PUBLIC_URL}/{quote(upload_key)}"
    return f"/uploads/{quote(upload_key)}"
