"""Run the private curator desk on a loopback address and local custody folder."""

import argparse
import hmac
import json
import logging
import secrets
import socket
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from app.upload_staging import BATCH_LIMIT, IMAGE_FORMATS, ITEM_LIMIT
from scripts.curator_desk_ui import FILTERS, import_page, item_url, review_page, shell, unlock_page
from scripts.curator_genealogy import MAX_GEDCOM_BYTES, verify_review_reference
from scripts.curator_workspace import BATCH_ID, CuratorWorkspace, inventory_dimensions, label

ADDRESS = "127.0.0.1"
OPERATOR = "rhodesli_curator_operator"
STATIC = Path(__file__).resolve().with_name("curator_assets")
MANIFEST_LIMIT = 4 * 1024 * 1024
REQUEST_LIMIT = BATCH_LIMIT + MANIFEST_LIMIT + 1024 * 1024
REQUEST_LIMITS = {"/import": REQUEST_LIMIT, "/curator-genealogy/load": MAX_GEDCOM_BYTES + 256_000}
IMAGE_TYPE = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".gif": "image/gif", ".bmp": "image/bmp", ".tif": "image/tiff", ".tiff": "image/tiff",
}


def same_token(supplied, accepted):
    return isinstance(supplied, str) and hmac.compare_digest(supplied.encode("utf-8"), accepted.encode("ascii"))


class LocalBoundary(BaseHTTPMiddleware):
    def __init__(self, app, *, port):
        super().__init__(app)
        self.host = f"{ADDRESS}:{port}"
        self.origin = f"http://{self.host}"

    async def dispatch(self, request, call_next):
        path = request.url.path
        if (
            request.client is None or request.client.host != ADDRESS
            or request.headers.getlist("host") != [self.host]
            or request.headers.get("sec-fetch-site") not in (None, "none", "same-origin")
        ):
            response = PlainTextResponse("Open the desk from its local terminal address.", status_code=403)
        elif request.method == "POST" and request.headers.getlist("origin") != [self.origin]:
            response = PlainTextResponse("This action requires the curator desk origin.", status_code=403)
        elif request.method not in {"GET", "HEAD", "POST"}:
            response = PlainTextResponse("Method unavailable.", status_code=405)
        else:
            is_recipient = path == "/recipient" or path.startswith("/recipient/")
            is_public = is_recipient or path in {"/unlock", "/desk.css", "/desk.js"}
            if not is_public and not same_token(request.cookies.get(OPERATOR), request.app.state.session):
                response = RedirectResponse("/unlock", status_code=303) if path == "/" and request.method == "GET" else (
                    PlainTextResponse("Unlock the desk first.", status_code=401)
                )
            elif request.method == "POST":
                limits = request.headers.getlist("content-length")
                if (
                    len(limits) != 1 or not limits[0].isascii() or not limits[0].isdigit()
                    or len(limits[0]) > 12 or request.headers.get("transfer-encoding")
                ):
                    response = PlainTextResponse("A bounded request body is required.", status_code=411)
                elif int(limits[0]) > REQUEST_LIMITS.get(path, 256_000):
                    response = PlainTextResponse("The requested upload is too large.", status_code=413)
                else:
                    response = await call_next(request)
            else:
                response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store, private",
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-Robots-Tag": "noindex, nofollow, noarchive",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": (
                "default-src 'none'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
            ),
        })
        return response


def value(source, key, default=""):
    result = source.get(key, default)
    if not isinstance(result, str):
        raise ValueError("Unexpected file in a text field.")
    return result


def CSRF(request, form):
    if not same_token(form.get("csrf"), request.app.state.csrf):
        raise HTTPException(403, "Reload the desk before submitting this form.")


def filters_from(source):
    return {key: value(source, key)[:400] for key in FILTERS}


def queue_for(items, filters):
    from scripts.curator_evidence import list_proposals

    needle = " ".join(filters["q"].casefold().split())
    pair_assets = defaultdict(list)
    if needle:
        for item in items:
            for asset in item.assets:
                if asset["pair_ref"]:
                    pair_assets[item.batch_id, asset["pair_ref"]].append(asset)
    queue = []
    for item in items:
        if item.is_companion or (
            filters["collection"] and item.collection_ref != filters["collection"]
        ) or (
            filters["state"] and item.state != filters["state"]
        ):
            continue
        if not any(
            all(not filters[key] or filters[key] == asset[key] for key in ("album", "branch"))
            for asset in item.assets
        ):
            continue
        if needle:
            searchable = [item.display_title, item.title, item.collection]
            for asset in item.assets:
                searchable.extend(asset.values())
                if asset["pair_ref"]:
                    searchable.extend(pair["path"] for pair in pair_assets[item.batch_id, asset["pair_ref"]])
            for region in item.regions:
                head = item.head(region)
                if head and head["state"] != "retracted":
                    searchable.extend((head["evidence"], head["vault_person_ref"] or ""))
            if not any(needle in part.casefold() for part in searchable) and not any(
                row["state"] == "accepted" and row["kind"] != "question"
                and needle in " ".join(row["decision"]["reviewed_text"].casefold().split())
                for row in list_proposals(item.bundle, item.photo_id)
            ):
                continue
        queue.append(item)
    return queue


def display_import(desk, csrf, message=""):
    collections = sorted({(item.collection_ref, item.collection) for item in desk.items()}, key=lambda row: row[1].casefold())
    return import_page(collections, csrf, message)


def requested_item(desk, source, batch="b", photo="p"):
    item = desk.find(value(source, batch), value(source, photo))
    if item is None:
        raise HTTPException(404, "This scan is unavailable in the workspace.")
    return item


def workspace_view(request, message="", status=200):
    from scripts.curator_evidence_ui import context_panel
    from scripts.curator_genealogy_ui import confirmed_records, selected_record

    desk = request.app.state.desk
    data = request.query_params
    filters = filters_from(data)
    items = desk.items()
    queue = queue_for(items, filters)
    keys = Counter((item.collection_ref, item.primary["sha256"]) for item in items)
    duplicates = {
        item.key for item in items if len(item.assets) > 1 or keys[item.collection_ref, item.primary["sha256"]] > 1
    }
    selected = None
    if queue:
        selected = next(
            (item for item in queue if item.batch_id == data.get("b") and item.photo_id == data.get("p")),
            next((item for item in queue if not item.is_reviewed), queue[0]),
        )
    csrf = request.app.state.csrf
    scope, side, side_asset, context, person_selection, person_records = [], selected, None, "", None, {}
    if selected:
        scope = [item for item in items if item.batch_id == selected.batch_id]
        pairs = {entry["pair_ref"] for entry in selected.assets if entry["pair_ref"]}
        side, side_asset = next(
            ((item, asset) for item in scope for asset in item.assets
             if asset["pair_ref"] in pairs and asset["asset_ref"] == data.get("side")),
            (selected, selected.primary),
        )
        context = context_panel(
            selected, csrf, item_url(selected, filters, side=side_asset["asset_ref"], anchor="#context"),
            source_asset_ref=side_asset["asset_ref"],
        )
        person_selection = selected_record(desk, selected, data)
        person_records = confirmed_records(desk, selected)
    return HTMLResponse(
        review_page(
            items, queue, selected, side, side_asset, scope, filters, csrf, duplicates, context, message,
            person_selection=person_selection, person_records=person_records,
        ), status_code=status
    )


def unlock(request):
    if same_token(request.cookies.get(OPERATOR), request.app.state.session):
        return RedirectResponse("/", status_code=303)
    return HTMLResponse(unlock_page())


async def post_unlock(request):
    async with request.form(max_files=0, max_fields=1) as form:
        if not same_token(form.get("key"), request.app.state.access_key):
            return HTMLResponse(unlock_page("That access key did not match."), status_code=403)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(OPERATOR, request.app.state.session, httponly=True, samesite="strict")
    return response


def get_import(request):
    return HTMLResponse(display_import(request.app.state.desk, request.app.state.csrf))


def import_scans(desk, scans, details, supplied):
    with desk.locked():
        return desk.import_batch(scans, details, supplied)


async def post_import(request):
    desk = request.app.state.desk
    try:
        async with request.form(max_files=ITEM_LIMIT + 1, max_fields=20) as form:
            CSRF(request, form)
            uploads = form.getlist("scans")
            if any(not isinstance(entry, UploadFile) for entry in uploads):
                raise ValueError("Choose files in the image selector.")
            manifest = form.get("manifest")
            supplied = None
            if manifest is not None:
                if not isinstance(manifest, UploadFile) or not manifest.filename.lower().endswith(".json"):
                    raise ValueError("Choose the approved JSON manifest.")
                data = await manifest.read(MANIFEST_LIMIT + 1)
                if len(data) > MANIFEST_LIMIT:
                    raise ValueError("The manifest is too large.")
                try:
                    supplied = json.loads(data)
                except (ValueError, UnicodeError):
                    raise ValueError("The manifest could not be read as JSON.") from None
                if not isinstance(supplied, dict):
                    raise ValueError("The manifest must be a JSON object.")
            details = {key: value(form, key) for key in (
                "collection", "collection_ref", "review_approved_by", "source", "custodian", "rights", "date", "album",
                "branch", "draft",
            )}
            details["pair_sides"] = form.get("pair_sides") == "yes"
            batch, created = await run_in_threadpool(import_scans, desk, uploads, details, supplied)
    except ValueError as problem:
        return HTMLResponse(await run_in_threadpool(display_import, desk, request.app.state.csrf, str(problem)), status_code=400)
    item = await run_in_threadpool(lambda: next(item for item in desk.items() if item.batch_id == batch and not item.is_companion))
    return RedirectResponse(item_url(item, {"collection": item.collection_ref, "saved": "import" if created else "retry"}), 303)


async def with_form(request, action):
    async with request.form(max_files=0, max_fields=ITEM_LIMIT + 25) as form:
        CSRF(request, form)
        try:
            return await run_in_threadpool(action, request.app.state.desk, form)
        except ValueError as problem:
            return HTMLResponse(shell(
                "Review unavailable", '<section class="panel narrow"><h1>Review unavailable</h1>'
                '<p><a href="/">Return to the review queue</a></p></section>', message=str(problem)
            ), status_code=400)


def save_review(desk, form):
    filters = filters_from(form)
    with desk.locked():
        item = requested_item(desk, form)
        action = value(form, "action")
        person_ref = value(form, "person_ref").strip() if action == "human_confirmed" else None
        if person_ref:
            verify_review_reference(desk.workspace, item.collection_ref, person_ref)
        desk.review(item, value(form, "region"), value(form, "revision"), action,
                    value(form, "reviewer"), "Undo latest decision" if action == "undo" else value(form, "evidence"),
                    person_ref)
    if filters["state"] and (updated := desk.find(item.batch_id, item.photo_id)) and updated.state != filters["state"]:
        filters["state"] = ""
    return RedirectResponse(
        item_url(item, {**filters, "saved": "undo" if action == "undo" else "review"}, side=value(form, "side"), anchor="#review"),
        303,
    )


def save_bulk(desk, form):
    filters = filters_from(form)
    reviewer = label(value(form, "reviewer"), "Reviewer", required=True)
    note = label(value(form, "evidence"), "Shared review note", required=True, limit=2000, multiline=True)
    selected = set(form.getlist("items"))
    if not selected or len(selected) > ITEM_LIMIT:
        raise ValueError("Select between 1 and 200 queue items before applying batch review.")
    with desk.locked():
        current = requested_item(desk, form)
        eligible = {
            item.key: item for item in queue_for(desk.items(), filters)
            if item.state in {"proposed", "unknown"}
        }
        if not selected <= eligible.keys():
            raise ValueError("A selected scan has changed. Reload the queue before applying batch review.")
        for count, key in enumerate(sorted(selected)):
            item = eligible[key]
            head = item.head("photo")
            try:
                desk.review(item, "photo", head["revision"] if head else "", "unresolved", reviewer, note)
            except (ValueError, OSError):
                raise ValueError(
                    f"Saved {count} of {len(selected)} reviews. Reload the queue to select the remaining scans."
                ) from None
    filters["state"] = ""
    return RedirectResponse(item_url(current, {**filters, "saved": "bulk"}), 303)


async def post_review(request):
    return await with_form(request, save_review)


async def post_bulk(request):
    return await with_form(request, save_bulk)


def read_media(request):
    desk = request.app.state.desk
    item = requested_item(desk, request.path_params)
    kind = request.url.path.split("/", 2)[1]
    if kind == "original":
        filepath = desk.original(item, value(request.path_params, "asset"))
        if filepath:
            return FileResponse(filepath, media_type="application/octet-stream", filename=filepath.name)
    if kind == "image":
        filepath = item.image()
    elif kind == "crop":
        from scripts.curator_regions import active_crop

        region_id = value(request.path_params, "asset")
        if region_id in item.manual_region_ids and (content := active_crop(item.bundle, item.photo_id, region_id)):
            return Response(content, media_type="image/jpeg")
        filepath = item.crop(region_id)
    else:
        filepath = None
    if not filepath or filepath.suffix.lower() not in IMAGE_FORMATS:
        raise HTTPException(404, "No image is available for this reference.")
    return FileResponse(filepath, media_type=IMAGE_TYPE[filepath.suffix.lower()])


def read_manifest(request):
    desk = request.app.state.desk
    batch_id = request.path_params["b"]
    if BATCH_ID.fullmatch(batch_id):
        batch = desk.batches / batch_id
        bundle = batch / "bundle"
        path = bundle / "intake.json"
        if path.is_file() and not any(entry.is_symlink() for entry in (batch, bundle, path)):
            return FileResponse(path, media_type="application/json", filename="intake-manifest.json")
    raise HTTPException(404, "No intake manifest is available for this reference.")


def home(request):
    saved = {
        "import": "Batch imported. Originals and manifest retained.",
        "retry": "That approved batch is already in this workspace.",
        "review": "Review saved.",
        "undo": "The latest decision was reversed. The review history was retained.",
        "bulk": "Selected scans were marked unresolved.",
        "region": "Region marked. Add a human review when you are ready.",
    }
    return workspace_view(request, saved.get(request.query_params.get("saved"), ""))


def create_app(workspace, *, port, access_key=None):
    from scripts.curator_evidence_ui import evidence_routes
    from scripts.curator_genealogy_ui import genealogy_routes
    from scripts.curator_reading_ui import reading_routes
    from scripts.curator_organization_ui import organization_routes
    from scripts.curator_similar_ui import similar_routes
    from scripts.curator_regions_ui import region_routes

    app = Starlette(
        routes=[
            Route("/", home),
            Route("/unlock", unlock),
            Route("/unlock", post_unlock, methods=["POST"]),
            Route("/import", get_import),
            Route("/import", post_import, methods=["POST"]),
            Route("/review", post_review, methods=["POST"]),
            Route("/bulk", post_bulk, methods=["POST"]),
            Route("/manifest/{b}", read_manifest),
            Route("/image/{b}/{p}", read_media),
            Route("/crop/{b}/{p}/{asset}", read_media),
            Route("/original/{b}/{p}/{asset}", read_media),
            Route("/desk.css", lambda request: FileResponse(STATIC / "desk.css", media_type="text/css")),
            Route("/desk.js", lambda request: FileResponse(STATIC / "desk.js", media_type="text/javascript")),
            *evidence_routes(),
            *reading_routes(),
            *organization_routes(),
            *genealogy_routes(),
            *similar_routes(),
            *region_routes(),
        ],
        middleware=[Middleware(LocalBoundary, port=port)],
    )
    app.state.desk = CuratorWorkspace(workspace)
    app.state.access_key = access_key if access_key is not None else secrets.token_urlsafe(24)
    app.state.session = secrets.token_urlsafe(32)
    app.state.csrf = secrets.token_urlsafe(32)
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8765, help="Loopback port; 0 chooses an available port.")
    parser.add_argument("--open-browser", action="store_true", help="Open the local unlock page in your browser.")
    parser.add_argument("--import-manifest", type=Path, help="Import an approved manifest and adjacent images offline.")
    parser.add_argument("--detect-local", action="store_true", help="Use an already installed local detector for offline intake.")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.port != 0 and not 1024 <= args.port <= 65535:
        parser.error("Choose port 0 or a port between 1024 and 65535.")
    if args.detect_local and not args.import_manifest:
        parser.error("Local detection is only available with --import-manifest.")
    if not args.execute:
        print("Dry run. Use --execute to run the requested action in an isolated private workspace.")
        return
    for name in ("core.ingest_inbox", "core.photo_registry", "core.registry", "core.file_hash_registry"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    if args.import_manifest:
        detector = inventory_dimensions
        if args.detect_local:
            from core.ingest_inbox import extract_faces

            models = Path.home() / ".insightface" / "models" / "buffalo_l"
            if not models.is_dir() or not any(models.glob("*.onnx")):
                parser.error("Install the local detector separately. The desk does not download models.")
            detector = extract_faces
        try:
            batch, created = CuratorWorkspace(args.workspace).import_manifest(args.import_manifest, detector=detector)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        print(f"{'Imported' if created else 'Already present'} batch {batch}.")
        return
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind((ADDRESS, args.port))
        except OSError:
            parser.error("This local port is unavailable. Use --port 0 to choose a free port.")
        listener.listen(128)
        port = listener.getsockname()[1]
        app = create_app(args.workspace, port=port)
        spool = app.state.desk.workspace / ".spool"
        spool.mkdir(mode=0o700, exist_ok=True)
        if spool.is_symlink():
            parser.error("Use a spool directory inside the private workspace.")
        # Starlette multipart spill files stay inside this private workspace.
        tempfile.tempdir = str(spool)
        address = f"http://{ADDRESS}:{port}"
        print(f"Curator desk: {address}", flush=True)
        print(f"Local access key: {app.state.access_key}", flush=True)
        if args.open_browser:
            import threading
            import webbrowser

            threading.Thread(target=webbrowser.open, args=(address + "/unlock",), daemon=True).start()
        config = uvicorn.Config(app, host=ADDRESS, port=port, proxy_headers=False, access_log=False)
        uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    main()
