"""Apply the deployed upload pause before FastHTML reads a media submission."""

import os
import re

from starlette.responses import PlainTextResponse

from core.config import existing_archive_host


IMAGE_SUBMISSIONS = frozenset({
    "/upload", "/api/upload/stream", "/api/compare/upload", "/api/compare/upload-multiple",
    "/api/compare/pair/upload", "/api/estimate/upload", "/api/facecompare/upload",
})
CUSTODY_ACTIONS = {
    "/admin/pending/batch-approve", "/api/sync/staged/clear",
    "/api/sync/staged/mark-processed", "/api/sync/repair-upload",
}
BATCH_CHANGE = re.compile(r"/admin/pending/[^/]+/(?:approve|reject|mark-processed)")
BACK_IMAGE = re.compile(r"/api/photo/[^/]+/back-image")


class PausedIntakeMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST":
            path = scope["path"].rstrip("/")
            held = path in CUSTODY_ACTIONS or BATCH_CHANGE.fullmatch(path)
            if held or path in IMAGE_SUBMISSIONS or BACK_IMAGE.fullmatch(path):
                paused = os.getenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "true").strip().lower() != "false"
                if existing_archive_host() and paused:
                    if held:
                        return await PlainTextResponse("Staged originals are held for custody review.", status_code=409)(
                            scope, receive, send
                        )
                    return await PlainTextResponse(
                        "Photo uploads are temporarily paused. Existing archive photos remain available.",
                        status_code=503,
                    )(scope, receive, send)
        await self.app(scope, receive, send)
