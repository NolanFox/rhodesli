"""Lock the frozen lists, then render once with coordinator clearance.

python backs_packet.py lock PRIVATE
python backs_packet.py render PRIVATE --raw ORIGINALS
python backs_packet.py verify PRIVATE
Only sheets and identical instructions may be passed to isolated readers.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFont, ImageOps

from controls import control
from selection import HERE, check, digest, draw, guard, load, planning, save, source

PROTOCOL = "7e2f09dc67d2dd9c5539852448fe42b9ace23a2ebd8ae63375e0a48fbc67835a"
INPUTS = {"eligible.json": "ff5f1b9c32f16a9f8ca3cf2de179e8c6ea8644d15c494422d11dc6a7b48b7aa5",
          "ink.json": "4df2a221ac0dcf2ad065ef3b48be17caf8fb5097680f7692c7106bf7816f05b1"}
PINS = {"ink.py": "4abf526731c698c83120a63291442acdf5b6958894ba77b449508387ca4e02be",
        "controls.py": "1a307928cfffb5d3c461c154744ce7303bfc195e9bdb9695368edeb347cc34ec"}
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
INSTRUCTIONS = """Classify each whole scan independently using only the supplied sheets.
Use ascending sheet number. On each sheet go top left, top right, bottom left,
bottom right. Each eight-character ID belongs to the image just below it.
Never describe, identify or compare people. Do not transcribe anything from a
scan. No outside information, other readers, pairing, or guesses from order.

Return only an ordered JSON array. For each ID include exactly one object with
only two strings, "id" (the exact code) and "label" (one choice below).
No comments or explanations. Never omit an ID.

PHOTO_FRONT — A photographic image dominates, even with a border, handwriting
or a stamp.
BACK_WITH_WRITING_OR_STAMP — A recognizable reverse of a photograph or photo
card bears added writing, a stamp, cancellation or processing imprint. Require
reverse evidence such as photographic paper backing marks, a divided photo
postcard layout or a clearly bounded print verso. Blank printed lines or stock
branding alone do not count as added marks.
BACK_BLANK — An identifiable photographic reverse without such added marks.
MOUNT_OR_CARD — A mount or card with neither a dominant photographic front
nor a secure photographic reverse.
DOCUMENT — A standalone written or printed document or form. Ink alone does
not establish a photographic reverse.
OTHER — Other clearly recognizable material.
UNSURE — Ambiguous role, possible but unresolved marks, unclear reverse
evidence or insufficient detail.
"""


def lock(folder, create=False):
    check((folder / "PROTOCOL.sha256").read_text().split()[:2] == [PROTOCOL, "PROTOCOL.md"]
          and digest(folder / "PROTOCOL.md") == digest(HERE / "PROTOCOL.md") == PROTOCOL, "Freeze mismatch")
    check(all(digest(folder / n) == sha for n, sha in INPUTS.items()), "Changed inputs")
    check(all(digest(HERE / n) == sha for n, sha in PINS.items()), "Changed pinned method")
    rows, scores = (load(folder / n) for n in INPUTS)
    lists = draw(rows, scores)
    report = planning(lists)
    check(report["union"] == 105 and report["marker_ink_overlap"] == 6
          and report["suffix"]["shared"] == report["ink"]["shared"] == 5, "Draw mismatch")
    path = folder / "lists.json"
    if create:
        save(path, lists)
    check(load(path) == lists, "Changed lists")
    code = {n: digest(HERE / n) for n in (*PINS, "suffix.py", "selection.py", "backs_packet.py")}
    return dict(protocol=PROTOCOL, code=code, inputs=INPUTS, lists=digest(path), planning=report,
                readers=["Astra", "Gemini"], sheets=29, presentations=116, chunks=[15, 14])


def order(lists, rows):
    rng = random.Random(2026122903)
    keys = sorted(set().union(*lists.values()), key=lambda k: (rows[k]["sha"], rows[k]["base"]))
    entries = [dict(group="study", key=k) for k in keys]
    entries += [dict(group="repeat", key=k) for k in rng.sample(keys, 5)]
    entries += [dict(group=g, variant=i) for g in ("positive", "negative") for i in range(3)]
    rng.shuffle(entries)
    used = set()
    for row in entries:
        while True:
            code = "".join(rng.choices(ALPHABET, k=8))
            if code not in used:
                break
        used.add(code)
        row["id"] = code
    return entries


def original(raw, row):
    path = source(raw, row["base"])
    check(digest(path) == row["sha"], "Changed original")
    with Image.open(path) as image:
        oriented = ImageOps.exif_transpose(image)
        if "A" in oriented.getbands() or "transparency" in oriented.info:
            rgba = oriented.convert("RGBA")
            white = Image.new("RGB", rgba.size, "white")
            white.paste(rgba, mask=rgba.getchannel("A"))
            return white
        return oriented.convert("RGB")


def sheet(entries, rows, raw, seen):
    out = Image.new("RGB", (1600, 1600), "white")
    labels = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=28)
    for i, entry in enumerate(entries):
        x, y = i % 2 * 800, i // 2 * 800
        labels.text((x+400, y+24), entry["id"], font=font, anchor="mm", fill="black")
        if "key" in entry:
            k = entry["key"]
            im = original(raw, rows[k])
        else:
            im = control(entry["group"], entry["variant"])
        im.thumbnail((768, 736), Image.Resampling.LANCZOS)
        if "key" in entry:
            pixels = im.size, sha256(im.tobytes()).digest()
            check(seen.setdefault(k, pixels) == pixels, "Changed repeat")
        out.paste(im, (x + (800-im.width)//2, y + 48 + (736-im.height)//2))
    return out


def prepare(folder, raw=None):
    check(lock(folder) == load(HERE / "LOCK.json"), "List commitment changed")
    rows = load(folder / "eligible.json")
    entries = order(load(folder / "lists.json"), rows)
    check(Counter(row["group"] for row in entries) == dict(study=105, repeat=5, positive=3, negative=3)
          and len({r["id"] for r in entries}) == 116, "Wrong design")
    packet = folder / "packet"
    pages = packet / "sheets"
    if raw is not None:
        raw = raw.resolve(strict=True)
        check(not folder.is_relative_to(raw), "Read-only originals")
        packet.mkdir(mode=0o700)
        pages.mkdir(mode=0o700)
        save(packet / "key.json", entries)
        (packet / "INSTRUCTIONS.md").write_text(INSTRUCTIONS)
    check(not packet.is_symlink() and not pages.is_symlink() and load(packet / "key.json") == entries
          and (packet / "INSTRUCTIONS.md").read_text() == INSTRUCTIONS, "Reader material changed")
    manifest, seen = [], {}
    for start in range(0, 116, 4):
        path = pages / f"sheet-{1+start//4:02}.jpg"
        if raw is not None:
            sheet(entries[start:start+4], rows, raw, seen).save(path, "JPEG", quality=90, subsampling=0)
        check(path.is_file() and not path.is_symlink(), "Bad sheet")
        with Image.open(path) as im:
            im.load()
            check(im.size == (1600, 1600) and im.mode == "RGB" and im.format == "JPEG"
                  and all(h == v == 1 for _, h, v, _ in im.layer)
                  and all(m == "APP0" and data.startswith(b"JFIF") for m, data in im.applist)
                  and not im.getexif(), "Bad sheet format")
        manifest.append(dict(file=path.name, sha256=digest(path)))
    if raw is not None:
        save(packet / "manifest.json", manifest)
    check(len(list(pages.iterdir())) == 29 and load(packet / "manifest.json") == manifest, "Manifest mismatch")
    return {n: digest(packet / n) for n in ("manifest.json", "key.json", "INSTRUCTIONS.md")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["lock", "render", "verify"])
    parser.add_argument("private", type=Path)
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    private = guard(args.private)
    check(bool(args.raw) == (args.action == "render"), "Require --raw only for rendering")
    if args.action == "lock":
        save(private / "lock.json", lock(private, create=True))
    else:
        receipt = prepare(private, args.raw)
        if args.action == "render":
            save(private / "packet.json", receipt)
        else:
            check(receipt == load(HERE / "PACKET.json"), "Packet commitment changed")
        print(receipt)
