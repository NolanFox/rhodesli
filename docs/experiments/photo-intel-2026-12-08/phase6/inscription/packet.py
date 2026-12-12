"""Offline screening and keying packets. No OCR or reader calls.

screen RAW PRIVATE_ROOT
study RAW PRIVATE_ROOT --screen-lock SHA256 --responses SHA256

Use a fresh, private experiment root with the frozen protocol and receipt.
Store the screener's JSON array as PRIVATE_ROOT/screening.json. Record each
lock digest outside the packet before proceeding. Only blind/ is reader-facing.
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import random
import tempfile

from PIL import Image, ImageOps

PROTOCOL = "abb1917d333de90588106271afb8af022b1c5219d7e31b8a344df0ce2123e956"
ADDENDUM = "d91d951ab1d47c4acdd1a967658b72b7b94d0b9bb3444e4052e2f1562c54a2c6"
STRATA = ("STAMP", "MARGIN", "NOTE")
EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
SCREEN = """Inspect each whole scan by opaque filename stem. Do not transcribe, look up
sources or identify anyone. Mark a single isolated text block. Skip any area
containing people, faces, nontext illustrations or scene text. Exclude dense
forms, full articles and ambiguous layouts. Require at least four apparent
characters, at most six lines and mostly Latin letters or numerals. Keep
difficult and faded blocks without selecting for dates or legibility.

Priority is STAMP (separate applied stamp, seal or studio imprint), MARGIN
(border caption or inscription outside the pictured scene), then NOTE
(free-standing inscription on a plain back or note). Choose topmost, then
leftmost within a tied category. Otherwise SKIP.

Return one JSON array with exactly one object per image. Use only id and
layout for SKIP. Otherwise also include box and rotation. Box is [left, top,
right, bottom] in integers from 0 to 10000 measured from top left, enclosing
complete lines with minimal margin. Give the clockwise reading rotation as
0, 90, 180 or 270. Include no free text.
"""
KEY = """Read each isolated text image independently. Use the opaque filename stem
as id. Return a JSON array with one object per presentation, using exactly
id, status, text and date. READ means a complete literal reading. Preserve
case, accents, punctuation, errors and line order. No guessing, expansion,
translation, correction, identification, tools, lookup or external evidence.
BLANK means no writing. ABSTAIN if any character is unresolved. For either
non-read status use empty text and null date.

For READ, date is the literal single three-part numeric date in the text,
null if absent, or AMBIGUOUS for multiple or uncertain fields. Accept day
and month of one or two digits followed by a two or four digit year, or a
four digit year first followed by month and day. Require ASCII digits, the
same slash, period or hyphen twice, no spaces and no adjacent digits. Do
not infer dates or expand years. Ignore isolated years.
"""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def check_root(raw, private):
    require(not raw.is_symlink() and not private.is_symlink(), "Refuse linked roots")
    raw, private = raw.resolve(strict=True), private.resolve(strict=True)
    require(raw.is_dir() and private.is_dir() and not private.is_relative_to(raw)
            and not raw.is_relative_to(private), "Use separate source and private directories")
    for parent in (private, *private.parents):
        git = parent / ".git"
        require(not (git.exists() or git.is_symlink() or
                     ((parent / "HEAD").is_file() and (parent / "objects").is_dir())), "Refuse Git destination")
    receipt = (private / "PROTOCOL.sha256").read_text().split()
    require(receipt == [PROTOCOL, "PROTOCOL.md", ADDENDUM, "COORDINATOR_ADDENDUM.md"],
            "Coordinator freeze missing or changed")
    for filename, expected in (("PROTOCOL.md", PROTOCOL), ("COORDINATOR_ADDENDUM.md", ADDENDUM)):
        require(digest(private / filename) == expected, "Changed frozen document")
    return raw, private


def inventory(raw):
    return {p.name: digest(p) for p in sorted(raw.iterdir())
            if p.suffix.lower() in EXTENSIONS and not p.is_symlink() and p.is_file()}


def source(raw, record):
    name = record["source"]
    require(Path(name).name == name and name not in ("", ".", ".."), "Invalid source basename")
    path = raw / name
    require(path.is_file() and not path.is_symlink(), "Source missing or linked")
    data = path.read_bytes()
    require(sha256(data).hexdigest() == record["sha256"], "Source content changed")
    with Image.open(BytesIO(data)) as original:
        pixels = ImageOps.exif_transpose(original).convert("RGBA")
    clean = Image.new("RGB", pixels.size, "white")
    clean.paste(pixels, mask=pixels.getchannel("A"))
    return clean


def region(image, box, rotation):
    x, y, u, v = box
    w, h = image.size
    bounds = (x*w//10000, y*h//10000, (u*w+9999)//10000, (v*h+9999)//10000)
    return image.crop(bounds).rotate(-rotation, expand=True)


def eligible(key, responses):
    by_id = {r["id"]: r for r in key}
    require(len(by_id) == len(key) and isinstance(responses, list), "Invalid screening inventory")
    groups = {name: [] for name in STRATA}
    for vote in responses:
        require(isinstance(vote, dict) and isinstance(vote.get("id"), str) and vote["id"] in by_id,
                "Unknown or repeated screening ID")
        item = by_id.pop(vote["id"])
        layout = vote.get("layout")
        if layout == "SKIP":
            require(set(vote) == {"id", "layout"}, "Unexpected skip fields")
            continue
        require(not item["blank"], "Blank screening control selected")
        require(layout in STRATA and set(vote) == {"id", "layout", "box", "rotation"}, "Bad layout or fields")
        b, angle = vote["box"], vote["rotation"]
        require(isinstance(b, list) and len(b) == 4 and all(type(i) is int for i in b)
                and 0 <= b[0] < b[2] <= 10000 and 0 <= b[1] < b[3] <= 10000, "Invalid box")
        require(type(angle) is int and angle in (0, 90, 180, 270), "Invalid rotation")
        groups[layout].append(dict(source=item["source"], sha256=item["sha256"], screen_id=vote["id"],
                                   layout=layout, box=b, rotation=angle, repeat=False, blank=False))
    require(not by_id, "Incomplete screening response")
    return groups


def draw(groups):
    pool = [r["sha256"] for g in STRATA for r in groups[g]]
    require(len(pool) == len(set(pool)), "Repeated eligible source")
    require(all(len(groups[g]) >= 10 for g in STRATA), "UNDERPOWERED: fewer than ten in a layout")
    rng = random.Random(2026122702)
    selected, repeats = [], []
    for group in STRATA:
        chosen = rng.sample(sorted(groups[group], key=lambda r: r["sha256"]), 10)
        selected.extend(chosen)
        repeats.append(dict(chosen[0], repeat=True))
    return selected + repeats


def verify_screen(directory, expected):
    lock_path = directory / "LOCK.json"
    require(digest(lock_path) == expected, "Screen commitment mismatch")
    lock = json.loads(lock_path.read_text())
    require(lock["protocol"] == PROTOCOL and lock["addendum"] == ADDENDUM
            and lock["builder"] == digest(Path(__file__)), "Changed design or builder")
    for name in ("key.json", "manifest.json", "inventory.json", "blind/INSTRUCTIONS.md"):
        require(digest(directory / name) == lock["files"][name], "Screen artifact changed")
    manifest = json.loads((directory / "manifest.json").read_text())
    for entry in manifest:
        require(digest(directory / "blind" / entry["sheet"]) == entry["sha256"], "Screen image changed")
    require(len(list((directory / "blind").iterdir())) == len(manifest) + 1, "Unexpected screen files")
    return json.loads((directory / "key.json").read_text())


def render(raw, folder, rows, study, used):
    blind = folder / "blind"
    blind.mkdir(mode=0o700)
    (blind / "INSTRUCTIONS.md").write_text(KEY if study else SCREEN, encoding="utf-8")
    rng = random.Random(2026122703 if study else 2026122701)
    queue = rows + [dict(blank=True) for _ in range(3)]
    rng.shuffle(queue)
    key, manifest = [], []
    for record in queue:
        if record["blank"]:
            image = Image.new("RGB", (640, 320), (242, 242, 238))
        else:
            try:
                image = source(raw, record)
            except (OSError, SyntaxError, Image.DecompressionBombError):
                if study:
                    raise ValueError("Selected image became unreadable") from None
                continue
            if study:
                image = region(image, record["box"], record["rotation"])
        while True:
            code = "".join(rng.choices(ALPHABET, k=10))
            if code not in used:
                used.add(code)
                break
        image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        path = blind / (code + ".jpg")
        image.save(path, format="JPEG", quality=94, subsampling=0)
        key.append(dict(record, id=code))
        manifest.append(dict(sheet=path.name, sha256=digest(path)))
    save(folder / "key.json", key)
    save(folder / "manifest.json", manifest)
    return len(key) - 3


def bind_screening(private, details):
    """Commit the first complete screen before testing quotas, including shortfalls."""
    path = private / "SCREENING_LOCK.json"
    payload = json.dumps(details, sort_keys=True, indent=2).encode() + b"\n"
    with tempfile.NamedTemporaryFile(dir=private) as temp:
        temp.write(payload)
        temp.flush()
        os.fsync(temp.fileno())
        try:
            os.link(temp.name, path)
        except FileExistsError:
            require(not path.is_symlink() and path.read_bytes() == payload, "Screening already locked")
    return sha256(payload).hexdigest()


def build(raw, private, stage, screen_lock=None, responses=None):
    raw, private = check_root(raw, private)
    require(stage in ("screen", "study"), "Unknown stage")
    destination = private / stage
    require(not destination.exists() and not destination.is_symlink(), "Refuse to replace an existing packet")
    study = stage == "study"
    files = inventory(raw)
    require(files, "Empty source inventory")
    details, used = {}, set()
    if study:
        screen = private / "screen"
        require(not screen.is_symlink(), "Refuse linked screening directory")
        key = verify_screen(screen, screen_lock)
        require(files == json.loads((screen / "inventory.json").read_text()), "Inventory changed")
        path = private / "screening.json"
        require(not path.is_symlink(), "Refuse linked screening responses")
        data = path.read_bytes()
        require(sha256(data).hexdigest() == responses, "Screening response commitment mismatch")
        groups = eligible(key, json.loads(data))
        details.update(screen_lock=screen_lock, response_sha256=responses,
                       eligible={name: len(items) for name, items in groups.items()})
        details["screening_lock"] = bind_screening(private, details)
        if min(details["eligible"].values()) < 10:
            return dict(status="UNDERPOWERED", counts=details)
        rows = draw(groups)
        used.update(item["id"] for item in key)
    else:
        canonical = {}
        for name, fingerprint in files.items():
            canonical.setdefault(fingerprint, name)
        rows = [dict(source=name, sha256=h, blank=False) for h, name in canonical.items()]
        details.update(input=len(files), duplicates=len(files)-len(rows))

    with tempfile.TemporaryDirectory(dir=private) as tmp:
        folder = Path(tmp) / stage
        folder.mkdir(mode=0o700)
        save(folder / "inventory.json", files)
        count = render(raw, folder, rows, study, used)
        require(count == 33 if study else count > 0, "Incomplete packet")
        details.update(presentations=count+3, blanks=3, unreadable=len(rows)-count)
        names = ("inventory.json", "key.json", "manifest.json", "blind/INSTRUCTIONS.md")
        lock = dict(protocol=PROTOCOL, addendum=ADDENDUM, builder=digest(Path(__file__)), counts=details,
                    files={name: digest(folder / name) for name in names})
        save(folder / "LOCK.json", lock)
        result = dict(counts=details, commitment=digest(folder / "LOCK.json"))
        folder.rename(destination)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("screen", "study"))
    parser.add_argument("raw", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("--screen-lock")
    parser.add_argument("--responses")
    args = parser.parse_args()
    print(json.dumps(build(args.raw, args.private, args.stage, args.screen_lock, args.responses), indent=2))
