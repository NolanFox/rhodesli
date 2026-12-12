"""One local ledger. The original evidence stays immutable even after corrections."""

import csv
import fcntl
import io
import json
import os
import uuid
from datetime import datetime, timezone

V1_FIELDS = (
    "version",
    "event_id",
    "time",
    "photo_id",
    "sha256",
    "item",
    "action",
    "original_value",
    "old_value",
    "new_value",
    "author",
    "reason",
    "source",
    "reverts",
)
FIELDS = V1_FIELDS + ("manifest_sha256",)


def active(events):
    undone = {e["reverts"] for e in events if e["action"] == "UNDO"}
    return [e for e in events if e["action"] != "UNDO" and e["event_id"] not in undone]


def human_items(row):
    return ["new-photo"] + ["new-face-" + f["id"] for f in row["faces"] if not f["named"]]


def is_current(row, event):
    if not row or event["sha256"] != row["sha256"]:
        return False
    key = event["item"]
    if key in human_items(row):
        return event["original_value"] is None
    return key in row["assertions"] and event["original_value"] == row["assertions"][key]["value"]


def current_decisions(rows, events):
    return [e for e in active(events) if is_current(rows.get(e["photo_id"]), e)]


def decision(row, form, events, manifest_sha256):
    def field(name):
        return form.get(name, "").strip()

    item = field("item")
    action = field("action")
    new = item in human_items(row)
    if not new and item not in row["assertions"]:
        raise ValueError("Unknown assertion")
    original = None if new else row["assertions"][item]["value"]
    history = [e for e in events if e["photo_id"] == row["id"] and e["item"] == item]
    if history and not is_current(row, history[-1]):
        raise ValueError("Evidence changed. Use a separate ledger.")
    if field("revision") != (history[-1]["event_id"] if history else ""):
        raise ValueError("History changed. Reload before saving.")
    stack = active(history)
    old = stack[-1]["new_value"] if stack else original
    value = field("value")
    if not field("reason"):
        raise ValueError("Give a reason")
    reverts = None
    if action == "UNDO" and stack:
        reverts = stack[-1]["event_id"]
        value = stack[-1]["old_value"]
    elif action == "IDENTIFY" and new and value:
        pass
    elif action == "CORRECT" and not new and value and value != old and value != original:
        pass
    elif action == "ACCEPT" and not new:
        value = original
    elif action == "UNSURE" and not new:
        value = None
    else:
        raise ValueError("Choose a valid action and enter a new value for corrections or identifications.")
    return dict(
        version=2,
        manifest_sha256=manifest_sha256,
        event_id=uuid.uuid4().hex,
        time=datetime.now(timezone.utc).isoformat(),
        photo_id=row["id"],
        sha256=row["sha256"],
        item=item,
        action=action,
        original_value=original,
        old_value=old,
        new_value=value,
        author=field("author") or "owner",
        reason=field("reason"),
        source=field("source"),
        reverts=reverts,
    )


class Ledger:
    def __init__(self, directory, manifest_sha256):
        self.manifest_sha256 = manifest_sha256
        self.path = directory / "events.jsonl"

    @staticmethod
    def read(stream):
        result = []
        for line in stream:
            if not line.endswith(b"\n"):
                raise ValueError("Incomplete ledger")
            event = json.loads(line)
            if (
                not isinstance(event, dict)
                or event.get("version") not in (1, 2)
                or set(event) != set(V1_FIELDS if event["version"] == 1 else FIELDS)
            ):
                raise ValueError("Unexpected event schema")
            result.append(event)
        return result

    def events(self):
        if not self.path.exists():
            return []
        with self.path.open("rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            return self.read(stream)

    def append(self, row, form):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a+b") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.seek(0)
            event = decision(row, form, self.read(stream), self.manifest_sha256)
            stream.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
            stream.flush()
            os.fsync(stream)
            return event

    def export(self, fmt):
        events = self.events()
        if fmt == "json":
            return json.dumps(events, ensure_ascii=False, indent=2).encode()
        if fmt != "csv":
            raise ValueError("Unknown format")

        def cell(value):
            if not isinstance(value, str):
                return json.dumps(value, ensure_ascii=False)
            return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(FIELDS)
        for event in events:
            writer.writerow([cell(event.get(k, "")) for k in FIELDS])
        return out.getvalue().encode()
