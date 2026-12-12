"""Request boundary for the proposed multi-archive ownership policy."""

import json
from urllib.parse import urlencode

from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse, Response
from starlette.routing import Match, Mount

from app import archive_scope
from app.archive_route_policy import GRAPH_PATHS, PENDING_PATHS, POLICY, RECEIPT_PATHS


def denied():
    return Response(status_code=404, headers={"Cache-Control": "private, no-store"})


def _match(request):
    # Use the router's order and parameter converters, including the mounted file server.
    for route in request.app.routes:
        match, child = route.matches(request.scope)
        if match == Match.FULL:
            method = "MOUNT" if isinstance(route, Mount) else request.method
            return POLICY.get(("GET" if method == "HEAD" else method, route.path)), route.path, child["path_params"]
    return None, None, {}


def _media(scope, request, path, params):
    from app import main

    if request.method not in {"GET", "HEAD"}:
        return False
    if path == "/photo/{photo_id}/download":
        if not scope.photo(params["photo_id"]):
            return False
        photo = main.get_photo_metadata(params["photo_id"])
        if not photo or not isinstance(photo.get("filename"), str):
            return False
        return scope.media("photos/" + photo["filename"].rsplit("/", 1)[-1])
    if path == "/photos/{filename:path}":
        return scope.media("photos/" + params["filename"])

    # Both static servers share the crop directory, never the original photo root.
    if path == "/static":
        key = request.scope["path"].removeprefix("/static/")
    elif path == "/{fname:path}.{ext:static}":
        key = f"{params['fname']}.{params['ext']}"
    else:
        return False
    if key.startswith("crops/"):
        return scope.media(key)
    # An extension alone says nothing about whether an asset is application chrome.
    return key in {"style.css", "js/family-chart.js", "js/family-tree.js"}


def _permitted(scope, name, value, admin):
    if name != "photo_ids" and not isinstance(value, str):
        return not (name.endswith("_id") or name in {"photo", "face"})
    if name in {"photo_id", "prev_id", "next_id", "photo"}:
        return scope.photo(value)
    if name in {"face_id", "face"}:
        return scope.face(value)
    if name in {
        "identity_id",
        "context_identity_id",
        "person_id",
        "person_a",
        "person_b",
        "source_id",
        "target_id",
        "neighbor_id",
    }:
        return scope.identity(value)
    if name == "event_id":
        return scope.event(value, admin=admin)
    if name == "photo_ids":
        try:
            ids = json.loads(value) if isinstance(value, str) else value
            return isinstance(ids, list) and bool(ids) and all(isinstance(p, str) and scope.photo(p) for p in ids)
        except (HTTPException, TypeError, ValueError):
            return False
    return True


async def _valid_write(request, scope, admin):
    # Cache bytes for Starlette's downstream receive before inspecting the form.
    content_type = request.headers.get("content-type", "").split(";")[0]
    body = await request.body()
    if not body:
        return True
    try:
        if content_type == "application/json":
            fields = (await request.json()).items()
        elif content_type in {"application/x-www-form-urlencoded", "multipart/form-data"}:
            fields = (await request.form()).multi_items()
        else:
            return False
        return all(_permitted(scope, k, v, admin) for k, v in fields)
    except (TypeError, ValueError, AttributeError):
        return False


async def _valid_read(request, path, scope):
    """FastHTML can bind a body even on GET. Support only four legacy selectors."""
    if not await request.body():
        return True
    key = {
        "/photo/{photo_id}": "identity_id",
        "/photo/{photo_id}/partial": "identity_id",
        "/compare": "photo_id",
        "/estimate": "photo",
    }.get(path)
    if not key or request.method != "GET" or len(request.headers.getlist("content-type")) != 1:
        return False
    kind = request.headers["content-type"].split(";")[0]
    try:
        if kind == "application/json":
            fields = json.loads(await request.body(), object_pairs_hook=tuple)
            if not isinstance(fields, tuple):
                return False
        elif kind in {"application/x-www-form-urlencoded", "multipart/form-data"}:
            fields = (await request.form()).multi_items()
        else:
            return False
        if len(fields) != 1:
            return False
        name, value = fields[0]
        return name == key and isinstance(value, str) and _permitted(scope, name, value, False)
    except (HTTPException, TypeError, ValueError):
        return False


def _same_origin(request):
    """Match supplied browser origin evidence to this request, including scheme and effective port."""
    from urllib.parse import urlsplit

    def key(parts):
        if parts.username is not None or parts.password is not None or not parts.hostname:
            raise ValueError("Invalid authority")
        default = {"https": 443, "http": 80}[parts.scheme]
        return parts.scheme, parts.hostname, parts.port if parts.port is not None else default

    origins = request.headers.getlist("origin")
    refs = request.headers.getlist("referer")
    if not origins and not refs:
        return True  # Session cookie is SameSite=Strict.
    if len(origins) > 1 or (not origins and len(refs) != 1) or len(request.headers.getlist("host")) != 1:
        return False
    raw = (origins or refs)[0]
    try:
        if not raw or any(c.isspace() for c in raw) or (origins and "," in raw) or chr(92) in raw:
            return False
        source = urlsplit(raw)
        if origins and (source.path or source.query or source.fragment):
            return False
        return key(source) == key(urlsplit(str(request.url)))
    except (ValueError, KeyError):
        return False


class ArchivePublication:
    """Check again at the ASGI send boundary, outside compression and response buffering."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        grant = None
        withheld = False

        async def publish(message):
            nonlocal grant, withheld
            if withheld:
                return
            if message["type"] == "http.response.start":
                grant = scope.get("state", {}).get("archive_publication")
                if grant and scope["method"] != "HEAD":
                    # A revocation after response.start can still suppress the body.
                    message = dict(message, headers=[
                        h for h in message["headers"] if h[0].lower() != b"content-length"
                    ])
            elif grant and (message.get("body") or message["type"] == "http.response.pathsend"):
                if not archive_scope.still_authorized(*grant):
                    withheld = True
                    return await send({"type": "http.response.body", "body": b"", "more_body": False})
                grant = None
            await send(message)

        await self.app(scope, receive, publish)


class ArchiveGate(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        from app import main

        # Literal list routes take precedence over dynamic paths with an empty tail.
        if request.scope["path"] in {"/photos/", "/events/"} or (
            request.method in {"GET", "HEAD"}
            and request.scope["path"].startswith(("/photos/", "/static/crops/", "/crops/"))
            and request.scope["path"].endswith("/")
        ):
            request.scope["path"] = request.scope["path"].rstrip("/")
        category, path, params = _match(request)
        if path is None:
            # Match the canonical path before choosing a redirect or internal dispatch.
            original = request.scope["path"]
            if original == "/" or original.startswith("//"):
                return denied()
            request.scope["path"] = original.rstrip("/") if original.endswith("/") else original + "/"
            category, path, params = _match(request)
            if path is None:
                # A partial method match can still trigger Starlette's absolute redirect.
                partial = any(route.matches(request.scope)[0] == Match.PARTIAL for route in request.app.routes)
                request.scope["path"] = original
                if partial or getattr(request.state, "community_prefixed", False):
                    return denied()
                return await call_next(request)  # Preserve the ordinary unknown-page experience.
            # Preserve the archive and body. The canonical request runs all write checks.
            if request.method not in {"GET", "HEAD"} or path.startswith("/api/"):
                from urllib.parse import quote

                prefix = f"/c/{request.state.community_slug}" if request.state.community_prefixed else ""
                target = quote(prefix + request.scope["path"], safe="/")
                query = request.scope["query_string"].decode("latin-1")
                return RedirectResponse(target + ("?" + query if query else ""), 307)
        if category is None:
            return denied()
        if category == "PUBLIC_NO_ARCHIVE_DATA":
            if getattr(request.state, "community_prefixed", False):
                from app.archive_visibility import visible

                viewer = main.get_current_user(request.scope.get("session", {})) if main.is_auth_enabled() else None
                if not visible(request.state.community, viewer, path):
                    return denied()
            return await call_next(request)
        if category == "TOKEN":
            if getattr(request.state, "community_prefixed", False):
                return denied()
            return await call_next(request)  # existing bearer check remains mandatory
        from app.archive_visibility import visible

        from app.browse_routes import _resolve_community

        community = _resolve_community(request)
        request.state.community = community
        if community is not None:
            archive_scope.observe_visibility(community.get("slug"), community)
        auth = main.is_auth_enabled()
        user = main.get_current_user(request.scope.get("session", {})) if auth else None
        # A private archive still needs the same application styles and scripts.
        if community is not None and not visible(community, user, path):
            if category != "MEDIA" or path not in {"/static", "/{fname:path}.{ext:static}"}:
                return denied()
            asset = request.scope["path"].removeprefix("/static/").lstrip("/")
            if asset not in {"style.css", "js/family-chart.js", "js/family-tree.js"}:
                return denied()
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "multipart/form-data":
            from email.message import Message

            content_type = Message()
            content_type["Content-Type"] = request.headers["content-type"]
            if not content_type.get_boundary():
                return Response(status_code=400, headers={"Cache-Control": "private, no-store"})
        scope = archive_scope.scope_for(request)
        if scope.community != community:
            return denied()
        scope.viewer = user
        if request.method in {"GET", "HEAD"} and scope.mode != "open" and not await _valid_read(request, path, scope):
            return denied()
        if category == "MUTATION" and scope.mode != "open" and not _same_origin(request):
            return denied()
        if category == "MEDIA":
            if not _media(scope, request, path, params):
                if not scope.current():
                    return denied()
                if path == "/photo/{photo_id}/download":
                    return Response("Photo not found", status_code=404, headers={"Cache-Control": "no-store"})
                return denied()
        elif scope.mode == "open":
            from core import storage

            with storage.media_scope(scope):
                return await call_next(request)
        elif scope.mode == "deny" and (path == "/tools/search" or path in GRAPH_PATHS):
            return denied()
        elif scope.mode == "deny" and path in {"/timeline", "/api/timeline/more"}:
            pass  # Handlers render the empty state with this closed scope.
        elif scope.mode == "deny" and category == "SCOPED_LIST":
            if path in {"/collections", "/collection/{slug}"} and scope.ids and not archive_scope.database_required():
                from core import storage

                with storage.media_scope(scope):
                    return await call_next(request)  # Local index still filters raw owners.

            return Response(
                "<main><h1>Archive unavailable</h1></main>",
                media_type="text/html",
                headers={"Cache-Control": "no-store"},
            )
        elif scope.mode == "deny" or category == "DENY":
            return denied()
        else:
            admin = bool(user and user.is_admin)
            if path == "/api/person/{person_id}/comment":
                from app.person_routes import valid_story_form

                if not await valid_story_form(request, params["person_id"]):
                    return denied()
            elif path in PENDING_PATHS:
                from app.archive_contributions import valid_submission

                if not await valid_submission(request, scope, path):
                    return denied()
            elif category == "MUTATION" and path in RECEIPT_PATHS:
                from app.archive_account import has_account

                if not auth or not has_account(user):
                    return Response(status_code=401)
                # Only the path may choose the notice. The endpoints take no form data.
                if (
                    request.query_params
                    or await request.body()
                    or "notification_id" in request.cookies
                    or any(k.replace("-", "_") == "notification_id" for k in request.headers)
                ):
                    return denied()
            elif category == "MUTATION" and not admin:
                return Response(status_code=403 if user else 401)
            # A login-free local preview may exercise the read-only setup view.
            setup = admin or (not auth and category != "MUTATION" and not archive_scope.database_required())
            scope.event_setup = setup
            for key, value in params.items():
                if not _permitted(scope, key, value, setup):
                    if admin and path == "/person/{person_id}" and not request.state.community_prefixed:
                        from app.person_routes import _detect_person_community

                        other = _detect_person_community(value)
                        if other and other != "rhodes":
                            qs = request.scope["query_string"].decode("latin-1")
                            return RedirectResponse(f"/c/{other}/person/{value}" + ("?" + qs if qs else ""), 302)
                    return denied()
            # FastHTML binds cookies and hyphenated headers before queries and form
            # fields. Check every such operand, including repeated headers. Do not
            # allow alternate bindings for a pending-only submission.
            implicit = list(request.cookies.items()) + [
                (k.lower().replace("-", "_"), v) for k, v in request.headers.items()
            ]
            for key, value in implicit:
                if path in PENDING_PATHS and key in {
                    "target_type", "target_id", "annotation_type", "value", "confidence", "reason", "email", "password"
                }:
                    return denied()
                if not _permitted(scope, key, value, setup):
                    return denied()
            query = request.query_params.multi_items()
            if path.endswith("/close") and query:
                return denied()
            if path in GRAPH_PATHS:
                # Traversal must not turn a merge or external genealogy reference into a local node.
                local = scope.identity_ids()
                for key, value in query:
                    if key in {"person", "people", "person_id"} and value:
                        ids = value.split(",") if key == "people" else [value]
                        if any(item not in local or item.startswith("@") for item in ids):
                            return denied()
            # FastHTML includes the incoming URL in page metadata. Remove foreign
            # values before rendering, preserving an explicit empty selection.
            if path in {"/", "/timeline", "/api/timeline/more"}:
                clean = []
                for key, value in query:
                    if path == "/" and key == "current":
                        continue
                    if key in {"person", "people"} and value:
                        ids = [i.strip() for i in value.split(",") if scope.identity(i.strip())]
                        value = ",".join(ids) or "__unavailable__"
                    clean.append((key, value))
                request.scope["query_string"] = urlencode(clean).encode()
                query = clean
            if any(not _permitted(scope, k, v, setup) for k, v in query if v):
                # A foreign navigation hint must not break an otherwise accessible photo.
                if path not in {"/photo/{photo_id}", "/photo/{photo_id}/partial"}:
                    return denied()
                keep = {"sort_by", "seq", "from_compare"}
                request.scope["query_string"] = urlencode([(k, v) for k, v in query if k in keep]).encode()
            if category == "MUTATION" and path not in PENDING_PATHS and not await _valid_write(request, scope, admin):
                return denied()

        token = archive_scope._active.set(scope)
        try:
            if not scope.current():
                return Response(status_code=503, headers={"Retry-After": "1"})
            response = await call_next(request)
            if category != "MUTATION" and not scope.current():
                return Response(status_code=503, headers={"Retry-After": "1", "Cache-Control": "no-store"})
            if (
                scope.mode == "scoped" and category != "MUTATION" and response.status_code < 400
                and not archive_scope.still_authorized(scope, path)
            ):
                return denied()
            if scope.mode == "scoped" and category != "MUTATION" and response.status_code < 400:
                request.state.archive_publication = (scope, path)
            if path == "/events/{event_id}" and response.status_code == 404:
                return denied()
            response.headers["Cache-Control"] = "private, no-store"
            return response
        finally:
            archive_scope._active.reset(token)
