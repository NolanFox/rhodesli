"""Lock lists first. Render in a new private directory only with clearance.

python packet.py lock PRIVATE
python packet.py render PRIVATE --raw RAW --output NEW_DIRECTORY
python packet.py verify PRIVATE --output EXISTING_DIRECTORY
Only opaque JPEGs and common instructions are reader-facing.
"""
import argparse
from collections import Counter
from pathlib import Path
import random
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

from power import arms, layout_key, plan
from ranking import HERE, ROUTE, ROUTE_SHA, check, digest, load, write

PROTOCOL = "63295616363bfcbe339d5c21cc8a7fb9769d5162992b7c63136ff370b16f31d1"
ADDENDUM = "15eaca421f908c96dc8b158d76367bd57cdb22652ed5e98de5ea364b9800e927"
FEATURES = "5dff091f8b3e4a3ecaa4aca96dd9e802aabcef601fd169f206510daa6c3d794b"
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
INSTRUCTIONS = """Inspect each supplied image independently, in manifest order. Use these pixels alone.
Do not identify or compare people, consult other material, or infer a year from
appearance, objects, fashions, file information or guesses. Do not copy names or other text.

Return a JSON array with exactly one object per image. Use just these four fields.

- id is the exact eight-character filename stem.
- status is READ, NONE or UNSURE.
- kind and year are both null unless status is READ.
- READ requires a clearly visible four-digit documentary year from 1800 through
  2099 as a string and a secure role. Copy only those four digits.

Choose the first qualifying kind in this order.
1. POSTMARK for a postal cancellation.
2. PROCESS for processing or printing stamps.
3. INSCRIPTION for handwritten dates.
4. CAPTION for an accompanying printed caption.
5. FORM for a dated document entry.
6. PUBLICATION for a dated calendar or publication.
7. SIGN for legible signage with an explicit year.

Within a kind choose the topmost qualifying occurrence, then leftmost, as presented.
Exclude serials, addresses, prices, phone numbers, revision codes, incidental
digits, modern digital overlays and watermarks. Use NONE when there is no
qualifying evidence. Use UNSURE for a possible year or role you cannot resolve.
No other fields, annotations or explanations.
"""


def guard(folder):
    folder = folder.resolve(strict=True)
    check(not any((p / ".git").exists() for p in (folder, *folder.parents)), "Private path required")
    return folder


def frozen(folder):
    check(sys.version_info[:2] == (3, 11), "Require Python 3.11")
    check((folder / "PROTOCOL.sha256").read_text().split()[:2] == [PROTOCOL, "PROTOCOL.md"]
          and digest(HERE / "PROTOCOL.md") == digest(folder / "PROTOCOL.md") == PROTOCOL,
          "Incorrect protocol")
    check((folder / "COORDINATOR_ADDENDUM.sha256").read_text().split()[:2] ==
          [ADDENDUM, "COORDINATOR_ADDENDUM.md"] and digest(folder / "COORDINATOR_ADDENDUM.md") == ADDENDUM,
          "Incorrect addendum")
    check(digest(ROUTE) == ROUTE_SHA and digest(folder / "features.json") == FEATURES,
          "Changed features or baseline")


def design(groups):
    study = list(arms(groups))
    index = {r["key"]: r for g in groups for r in g}
    target = sorted((r for r in index.values() if r["target"]), key=layout_key)
    union = {k for block in study for selected in block.values() for k in selected}
    check(len(target) == 477 and not any(r["years"] for r in target), "Changed target")
    check(len(index) == 729 and len(study) == 6 and len(union) == 81, "Changed frame")
    check(len({r["sha"] for r in index.values()}) == 729, "Repeated image")
    check(not any(index[k]["target"] for k in union), "Overlapping target")
    check(all(sum(len(block[arm]) for block in study) == 46
              for arm in ("gemini", "blind", "layout")), "Unequal budgets")
    planning = {ref: plan(groups, ref) for ref in ("blind", "layout")}
    check(planning["blind"]["overlap"] == 17 and planning["layout"]["overlap"] == 37,
          "Unexpected overlap")
    top = [r["key"] for r in target[:16]]
    blind = [r["key"] for r in random.Random(2026122806).sample(sorted(target, key=lambda r: r["sha"]), 16)]
    combined = sorted(set(top + blind))
    lists = dict(blocks=study, target=combined, target_layout=top, target_blind=blind)
    return lists, dict(screened=802, target_screened=532, representatives=len(index),
                       target_representatives=len(target), contributing_blocks=6,
                       contributing_representatives=sum(len(g) for g in groups if any(r["years"] for r in g)),
                       field_counts=dict(Counter(r["field"] for r in index.values())),
                       target_fields=dict(Counter(r["field"] for r in target)),
                       study_union=len(union), target_review=len(combined), target_overlap=32-len(combined),
                       presentations=91+len(combined), planning=planning)


def lock(folder, create=False):
    frozen(folder)
    lists, summary = design(load(folder / "features.json"))
    path = folder / "lists.json"
    if create:
        write(path, lists)
    check(load(path) == lists, "List mismatch")
    files = ("ranking.py", "power.py", "packet.py", "PROTOCOL.md")
    return dict(addendum=ADDENDUM, code={f: digest(HERE / f) for f in files}, layout=ROUTE_SHA,
                features=FEATURES, lists=digest(path), summary=summary)


def draw(lists, index):
    rng = random.Random(2026122803)
    union = {k for block in lists["blocks"] for selected in block.values() for k in selected}

    def order(k):
        return index[k]["sha"]

    rows = [dict(key=k, group="study" if k in union else "target")
            for k in sorted(union | set(lists["target"]), key=order)]
    rows.extend(dict(key=k, group="repeat") for k in rng.sample(sorted(union, key=order), 4))
    rows.extend(dict(group=mode, variant=i) for mode in ("blank", "serial") for i in range(3))
    rng.shuffle(rows)
    used = set()
    for row in rows:
        while True:
            code = "".join(rng.choices(ALPHABET, k=8))
            if code not in used:
                break
        used.add(code)
        row["id"] = code
    return rows


def control(group, variant):
    paper = Image.new("RGB", (900, 580), (247-variant*5, 245-variant*5, 235-variant*5))
    if group == "serial":
        label = ("81201936751", "23190542351", "42200133487")[variant]
        ImageDraw.Draw(paper).text((450, 290), label, font=ImageFont.load_default(size=50),
                                   fill="black", anchor="mm")
    return paper


def original(raw, record):
    path = raw / record["name"]
    check(path.parent == raw and not path.is_symlink() and digest(path) == record["sha"], "Source mismatch")
    with Image.open(path) as image:
        oriented = ImageOps.exif_transpose(image).convert("RGBA")
        canvas = Image.new("RGB", oriented.size, "white")
        canvas.paste(oriented, mask=oriented.getchannel("A"))
    canvas.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return canvas


def prepare(folder, output, raw=None):
    check(lock(folder) == load(HERE / "LOCK.json"), "Precommitment mismatch")
    index = {r["key"]: r for g in load(folder / "features.json") for r in g}
    lists = load(folder / "lists.json")
    rows = draw(lists, index)
    check(len(rows) == len({r["id"] for r in rows}) == 91+len(lists["target"]), "Incorrect packet count")
    check(output.resolve().parent == folder and not output.is_symlink(), "Unsafe packet path")
    pages = output / "sheets"
    if raw is not None:
        raw = raw.resolve(strict=True)
        check(not output.resolve().is_relative_to(raw), "Read-only source")
        output.mkdir(mode=0o700)
        pages.mkdir(mode=0o700)
        for r in rows:
            img = original(raw, index[r["key"]]) if "key" in r else control(r["group"], r["variant"])
            img.save(pages / (r["id"] + ".jpg"), "JPEG", quality=94, subsampling=0)
        write(output / "key.json", rows)
        (output / "INSTRUCTIONS.md").write_text(INSTRUCTIONS)
    check(not pages.is_symlink() and load(output / "key.json") == rows
          and (output / "INSTRUCTIONS.md").read_text() == INSTRUCTIONS, "Reader key or prompt changed")
    check(len(list(pages.iterdir())) == len(rows), "Unexpected sheet count")
    hashes, manifest = {}, []
    for r in rows:
        name = r["id"] + ".jpg"
        path = pages / name
        check(path.is_file() and not path.is_symlink(), "Missing sheet")
        with Image.open(path) as im:
            im.load()
            check(im.format == "JPEG" and im.mode == "RGB" and max(im.size) <= 1600
                  and not im.getexif() and all(m == "APP0" and v.startswith(b"JFIF")
                                             for m, v in im.applist), "Invalid reader JPEG")
        sha = digest(path)
        if "key" in r:
            check(hashes.setdefault(r["key"], sha) == sha, "Repeat mismatch")
        manifest.append(dict(file=name, sha256=sha))
    if raw is not None:
        write(output / "manifest.json", manifest)
    check(load(output / "manifest.json") == manifest, "Manifest mismatch")
    return {n: digest(output / n) for n in ("key.json", "INSTRUCTIONS.md", "manifest.json")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("lock", "render", "verify"))
    parser.add_argument("private", type=Path)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    folder = guard(args.private)
    if args.action == "lock":
        write(folder / "lock.json", lock(folder, create=True))
    else:
        check(args.output and bool(args.raw) == (args.action == "render"), "Check render and verify arguments")
        print(prepare(folder, args.output, args.raw))
