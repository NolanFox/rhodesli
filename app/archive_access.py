"""Access rules for the shared archive deployment."""

import os
import re

from starlette.requests import Request
from starlette.responses import PlainTextResponse

from app.auth import _check_origin

# These routes have their own account, read-only query, or sync-token boundary.
_POST_EXEMPTIONS = {
    "/login",
    "/login/modal",
    "/logout",
    "/signup",
    "/forgot-password",
    "/reset-password",
    "/auth/session",
    "/auth/exchange-code",
    "/tools/search",
    "/api/notifications/mark-all-read",
    "/api/sync/staged/clear",
    "/api/sync/staged/mark-processed",
    "/api/sync/repair-upload",
    "/api/sync/push",
}
_NOTIFICATION_READ = re.compile(r"/api/notifications/[^/]+/read")
_RETIRED = {
    "/api/annotations/guest-submit",
    "/api/annotations/stash-and-login",
    "/api/annotations/login-and-submit",
}
_PERSISTING_READS = {"/api/compare", "/api/compare/from-photo"}
_ADMIN_READ_PREFIXES = (
    "/upload", "/api/compare/status", "/uploads", "/admin", "/api/admin",
)


def community_is_public(community):
    """Legacy rows without visibility fields are public archive rows."""
    return (
        community.get("is_public", True) is True
        and community.get("privacy") in (None, "public")
        and not community.get("is_personal", False)
    )


class ControlledArchiveMiddleware:
    """Check archive access after session decoding and before form parsing."""

    def __init__(self, app, *, check_admin, auth_enabled):
        self.app = app
        self.check_admin = check_admin
        self.auth_enabled = auth_enabled

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope["path"].rstrip("/") or "/"
            method = scope["method"]
            if path in _RETIRED and method == "POST":
                response = PlainTextResponse("This contribution route is closed.", status_code=410)
                return await response(scope, receive, send)

            reads_upload = any(path == p or path.startswith(p + "/") for p in _ADMIN_READ_PREFIXES)
            writes = method in {"POST", "PUT", "PATCH", "DELETE"}
            exempt = method == "POST" and (path in _POST_EXEMPTIONS or _NOTIFICATION_READ.fullmatch(path))
            if reads_upload or path in _PERSISTING_READS or (writes and not exempt):
                if not self.auth_enabled() and (os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("STORAGE_DIR")):
                    denied = PlainTextResponse("Archive administration is unavailable.", status_code=503)
                else:
                    denied = self.check_admin(scope.get("session"))
                if denied is None and writes:
                    denied = _check_origin(Request(scope))
                if denied is not None:
                    return await denied(scope, receive, send)

        await self.app(scope, receive, send)
