"""Private loopback viewer. Run with python -m tools.review.app."""

import argparse
import hashlib
import hmac
import io
import json
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from PIL import Image, ImageOps

from .build_bundle import FLAGS
from .events import Ledger, LedgerError, current_decisions
from .pages import detail, grid, names_page
from .browse import matches_text

HOST = "127.0.0.1"
STATIC = {"/review.css": "text/css", "/viewer.js": "text/javascript"}


def matches(value, secret):
    return hmac.compare_digest(value.encode(), secret.encode())


class Review(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, bundle, feedback, port=0):
        raw_manifest = (bundle / "manifest.json").read_bytes()
        self.manifest = json.loads(raw_manifest)
        self.rows = {pid: json.loads((bundle / name).read_text()) for pid, name in self.manifest["records"].items()}
        self.ledger = Ledger(feedback, hashlib.sha256(raw_manifest).hexdigest())
        self.token = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        super().__init__((HOST, port), Handler)
        self.authority = f"{HOST}:{self.server_port}"
        self.cookie = f"review_{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Request paths may contain private IDs or the startup URL.
        pass

    def send(self, status, body=b"", mime="text/plain", **headers):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        if isinstance(body, bytes):
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
        )
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            self.route()
        except ConnectionError:
            return
        except LedgerError as exc:
            self.send(
                500,
                f"""<!doctype html><title>Ledger error</title><h1>Review paused</h1>
            <p>{escape(str(exc))} No partial decisions displayed or saved.</p>
            <p>Stop the viewer and back up events.jsonl. Follow the ledger recovery instructions
            in REPORT.md before restarting. No automatic repair was made.</p>""",
                "text/html",
            )
        except (ValueError, KeyError, UnicodeError):
            self.send(400, "Invalid request or ledger. Check the fields and reload before retrying.")
        except OSError:
            self.send(500, "Local file unavailable. Check the originals and ledger.")

    do_POST = do_GET

    def route(self):
        s = self.server
        if self.headers.get("Host") != s.authority:
            return self.send(403)
        url = urlsplit(self.path)
        query = dict(parse_qsl(url.query, max_num_fields=8))
        # Other services on loopback can set unrelated, malformed cookies.
        own = [
            value
            for header in self.headers.get_all("Cookie", [])
            for token in header.split(";")
            for key, sep, value in [token.strip().partition("=")]
            if sep and key == s.cookie
        ]
        if "token" in query:
            if not matches(query.pop("token"), s.token) or self.command != "GET" or url.path != "/":
                return self.send(403)
            return self.send(303, Location="/", Set_Cookie=f"{s.cookie}={s.token}; Path=/; HttpOnly; SameSite=Strict")
        if len(own) != 1 or not matches(own[0], s.token):
            return self.send(403, "Open the private link printed at startup.")
        path = url.path
        if self.command == "POST":
            if path != "/decision" or self.headers.get("Origin", "http://" + s.authority) != "http://" + s.authority:
                return self.send(403)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                return self.send(400)
            data = dict(parse_qsl(self.rfile.read(length).decode(), max_num_fields=15))
            if not matches(data.get("csrf", ""), s.csrf):
                return self.send(403)
            row = s.rows[data["id"]]
            with Path(row["path"]).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
                    return self.send(409, "Original changed. Check the snapshot before saving.")
            try:
                s.ledger.append(row, data)
            except LedgerError:
                raise
            except ValueError as exc:
                return self.send(400, str(exc) + " Go back and check your entries.")
            dest = {key: data[key] for key in ("id", "order", "flag", "q", "name") if key in data}
            return self.send(303, Location="/photo?" + urlencode(dest))
        if path in STATIC:
            return self.send(200, Path(__file__).with_name(path[1:]).read_bytes(), STATIC[path])
        if path in ("/events.json", "/events.csv"):
            fmt = path.split(".")[1]
            return self.send(
                200,
                s.ledger.export(fmt),
                "text/csv" if fmt == "csv" else "application/json",
                Content_Disposition=f'attachment; filename="events.{fmt}"',
            )
        if path == "/names":
            return self.send(200, names_page(s.manifest, s.rows), "text/html")
        row = s.rows.get(query.get("id"))
        if path == "/crop" and row:
            crop = next((f.get("crop") for f in row["faces"] if f["id"] == query.get("face")), None)
            if not crop:
                return self.send(404)
            source = Path(crop["path"])
            if source.is_symlink() or not source.is_file():
                return self.send(404)
            raw = source.read_bytes()
            if hashlib.sha256(raw).hexdigest() != crop["sha256"]:
                return self.send(409, "Crop changed. Check the snapshot.")
            return self.send(200, raw, "image/jpeg")
        if path not in ("/", "/photo", "/image", "/thumb") or (path != "/" and not row):
            return self.send(404)
        if path in ("/image", "/thumb"):
            raw = Path(row["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["sha256"]:
                return self.send(409, "Original changed. Check the snapshot.")
            if path == "/image":
                return self.send(200, raw, row["mime"])
            with Image.open(io.BytesIO(raw)) as image:
                image.thumbnail((480, 480))
                buf = io.BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(buf, format="JPEG")
                return self.send(200, buf.getvalue(), "image/jpeg")
        events = s.ledger.events()
        order = query.get("order", "filename")
        flag = query.get("flag", "")
        if flag not in ("", "pending", "reviewed", *FLAGS) or order not in s.manifest["orders"]:
            return self.send(400)
        text = query.get("q", "").strip()
        name = query.get("name", "")
        reviewed = {e["photo_id"] for e in current_decisions(s.rows, events)}
        ids = [
            i
            for i in s.manifest["orders"][order]
            if (path == "/photo" and i == row["id"])
            or (
                matches_text(s.rows[i], text, name)
                and (
                    not flag
                    or flag in s.rows[i]["flags"]
                    or (flag == "pending" and i not in reviewed)
                    or (flag == "reviewed" and i in reviewed)
                )
            )
        ]
        if path == "/":
            body = grid(s.manifest, s.rows, events, order, flag, ids, text, name)
        else:
            body = detail(s.manifest, s.rows, events, row, order, flag, ids, s.csrf, text, name)
        self.send(200, body, "text/html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--feedback", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    with Review(**vars(parser.parse_args())) as server:
        print(f"http://{server.authority}/?token={server.token}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
