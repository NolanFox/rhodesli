"""Offline visitor fixture for ux_date_journey.py.

All photos are geometric test cards.
The normal JSON loader retains photo dates, while the existing in-memory table
adapter supplies two community memberships. No database or app startup jobs.
"""

from contextlib import contextmanager, nullcontext, ExitStack
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch
import sys
import tempfile

from scripts.build_local_fixture import build


def photo_id(number):
    return hashlib.sha256(f"plate-{number:03}.jpg".encode()).hexdigest()[:16]


def populate(directory):
    from PIL import Image, ImageDraw

    data, photos, tables = (directory / name for name in ("data", "photos", "tables"))
    for folder in (data, photos, tables):
        folder.mkdir()
    rows, labels, documents = {}, [], []
    for number in range(1, 99):
        pid = photo_id(number)
        filename = f"plate-{number:03}.jpg"
        collection = "Test Prints" if number <= 97 else "Control Prints"
        image = Image.new("RGB", (720, 440), "#e6dfcd")
        draw = ImageDraw.Draw(image)
        for index, color in enumerate(("#788c90", "#374e5b", "#d0a36e", "#a75d47", "#3b3940")):
            offset = 30 + index * 132
            draw.rectangle((offset, 30, offset + 131, 369), fill=color)
        x = 140 + number * 43 % 440
        draw.ellipse((x - 85, 115, x + 85, 285), fill="#f7e9bc")
        draw.text((30, 390), f"SYNTHETIC TEST PLATE {number:03}", fill="#26252b")
        image.save(photos / filename)

        row = {"path": filename, "face_ids": [], "collection": collection, "width": 720, "height": 440}
        doc = {"photo_id": pid, "collection": collection, "searchable_text": f"Color test {number}"}
        if number <= 20:  # Force a separate decade fragment in the real timeline.
            doc.update(estimated_decade=1900, best_year_estimate=1905)
        if number in {61, 62, 98}:
            doc.update(estimated_decade=1930, best_year_estimate=1936)
            if number != 62:
                doc["searchable_text"] = "Ivory disk on the test print."
            labels.append(
                {
                    **doc,
                    "probable_range": [1932, 1941],
                    "confidence": "medium",
                    "scene_description": doc["searchable_text"],
                    "evidence": {"print_format": [{"cue": "Wide lower margin", "strength": "weak"}]},
                }
            )
        if number in {61, 63}:
            row["date_taken"] = "2013-11-09 12:30:00"
        if number == 62:
            row.update(date_taken="June 1924", date_taken_source="human", exif_datetime="2019-08-11 12:30:00")
        if number == 64:
            row.update(date_taken="1916–1920", date_taken_source="human")
        if 61 <= number <= 65:
            doc["searchable_text"] += " Color panel"
        if number == 65:
            row["media_role"] = "back"
        rows[pid] = row
        documents.append(doc)

    def write(path, obj):
        path.write_text(json.dumps(obj))

    write(data / "photo_index.json", {"schema_version": 1, "photos": rows, "face_to_photo": {}})
    write(data / "identities.json", {"schema_version": 1, "identities": {}, "history": []})
    write(data / "date_labels.json", {"labels": labels})
    write(data / "photo_search_index.json", {"documents": documents})
    for name, rows in build(data, {"Test Prints"}).items():
        write(tables / f"{name}.json", rows)
    return data, photos, tables


@contextmanager
def visitor():
    """Run in a fresh, single-purpose Python process so the app picks up synthetic paths."""
    if "app.main" in sys.modules:
        raise RuntimeError("Start the visitor fixture before importing app.main")
    with tempfile.TemporaryDirectory(prefix="ux-dates-") as tmp, ExitStack() as stack:
        home = Path(tmp)
        stack.enter_context(patch.dict(os.environ, clear=True))
        os.environ.update(
            HOME=tmp,
            PATH=os.defpath,
            RHODESLI_SKIP_DOTENV="1",
            PYTHON_DOTENV_DISABLED="1",
            NO_ALBUMENTATIONS_UPDATE="1",
            DATA_SOURCE="json",
            STORAGE_MODE="local",
            SITE_URL="http://127.0.0.1",
            PROCESSING_ENABLED="false",
            OPENBLAS_NUM_THREADS="1",
        )

        guard = {"active": True}

        def offline(event, _args):
            if guard and event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
                raise PermissionError("Visitor fixture cannot make network requests")

        sys.addaudithook(offline)
        stack.callback(guard.clear)

        data, photos, tables = populate(home)
        os.environ.update(DATA_DIR=str(data), PHOTOS_DIR=str(photos), RHODESLI_FIXTURE_DIR=str(tables))

        # The archive serves only explicitly published media. Enumerate the
        # synthetic test prints in this isolated environment before app import.
        os.environ["RHODESLI_PUBLIC_MEDIA"] = json.dumps(
            [f"photos/plate-{number:03}.jpg" for number in range(1, 98)]
        )

        from starlette.testclient import TestClient
        from app import main as site

        # Local development otherwise implicitly grants administrator views.
        stack.enter_context(patch.object(site, "is_auth_enabled", lambda: True))
        stack.enter_context(patch.object(site, "get_current_user", lambda *_args, **_kwargs: None))
        stack.enter_context(patch.object(site.app.router, "lifespan_context", lambda _app: nullcontext()))
        with TestClient(site.app, base_url="http://127.0.0.1", follow_redirects=False) as client:
            yield client
