"""Build a blinded, local packet from whole images.

Usage: python packet.py PRIVATE_INPUT_JSON RAW_DIR PRIVATE_OUTPUT --seed INT

Supply a nonempty JSON list of {a, group} or {a, b, group} records. Use a
private seed and a new destination outside Git and the source tree. Only
sheets/ and the common instructions go to blinded readers. The custodian
keeps the ordered manifest, key, input records and seed separately.
"""

import argparse
import hashlib
import json
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIDE = 800
MAX_SHEET = 1600
GAP = 16
HEADER = 54
BACKGROUND = (192, 192, 192)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _destination(out, raw):
    if not out.name or ".." in out.parts:
        raise ValueError("Choose a new private output directory")
    resolved = out.parent.resolve(strict=True) / out.name
    for path in (out.absolute(), resolved):
        if path.is_relative_to(raw):
            raise ValueError("The raw input tree is read-only")
        for directory in path.parents:
            git = directory / ".git"
            if git.exists() or git.is_symlink() or (
                (directory / "HEAD").is_file() and (directory / "objects").is_dir()
            ):
                raise ValueError("Private packets cannot be written inside Git")
    if resolved.exists() or resolved.is_symlink():
        raise FileExistsError("The packet directory must be new")
    return resolved


def _validate(rows, root):
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise ValueError("Expected a nonempty JSON list of records")
    paired = "b" in rows[0]
    for row in rows:
        if not isinstance(row, dict) or ("b" in row) != paired:
            raise ValueError("Use either singles or pairs throughout")
        if not isinstance(row.get("group"), str) or not row["group"].strip():
            raise ValueError("Each private record needs a group")
        if row.keys() & {"id", "sheet", "flipped"}:
            raise ValueError("Record already contains packet fields")
        for field in (("a", "b") if paired else ("a",)):
            name = row.get(field)
            if not isinstance(name, str) or name in ("", ".", "..") or any(c in name for c in "/\\\x00"):
                raise ValueError("Only source basenames are permitted")
            source = root / name
            if source.is_symlink() or not source.is_file() or source.resolve(strict=True).parent != root:
                raise ValueError("Source must be a regular file directly inside the raw directory")
    return paired


def _image(path):
    # Recompose pixels onto an entirely new canvas. Carry no EXIF, text or ICC
    # records into the reader images. Never crop or infer orientation.
    with Image.open(path) as source:
        oriented = ImageOps.exif_transpose(source)
        scale = SIDE / max(oriented.size)
        size = tuple(max(1, round(edge * scale)) for edge in oriented.size)
        return oriented.convert("RGBA").resize(size, Image.Resampling.LANCZOS)


def _sheet(rows, paired, root):
    # Keep each label directly above its image or its two comparison images.
    block = 1 if paired else 2
    width = 2 * SIDE + 3 * GAP
    bands = []
    for i in range(0, len(rows), block):
        group = rows[i : i + block]
        if paired:
            keys = ("b", "a") if group[0]["flipped"] else ("a", "b")
            names = [group[0][key] for key in keys]
        else:
            names = [row["a"] for row in group]
        images = [_image(root / name) for name in names]
        bands.append((group, images, max(im.height for im in images)))

    height = GAP + sum(HEADER + h + GAP for _, _, h in bands)
    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=34)
    y = GAP
    for group, images, h in bands:
        for i, row in enumerate(group):
            x = width // 2 if paired else GAP + i * (SIDE + GAP) + SIDE // 2
            draw.text((x, y + HEADER // 2), row["id"], fill="black", anchor="mm", font=font)
        y += HEADER
        for i, image in enumerate(images):
            x = GAP + i * (SIDE + GAP) + (SIDE - image.width) // 2
            canvas.paste(image, (x, y + (h - image.height) // 2), image)
        y += h + GAP
    canvas.thumbnail((MAX_SHEET, MAX_SHEET), Image.Resampling.LANCZOS)
    return canvas


def build(records, raw, output, seed):
    """Write a private packet once and return its integrity manifest."""
    root = Path(raw).resolve(strict=True)
    destination = _destination(Path(output), root)
    rows = json.loads(Path(records).read_text(encoding="utf-8"))
    paired = _validate(rows, root)
    rng = random.Random(seed)
    rng.shuffle(rows)
    count = 3 if paired else 4
    ids = set()
    manifest = {"mode": "pair" if paired else "single", "sheets": []}
    destination.mkdir(mode=0o700)
    try:
        sheets = destination / "sheets"
        sheets.mkdir(mode=0o700)
        for start in range(0, len(rows), count):
            page = rows[start : start + count]
            sheet = f"sheet-{start // count + 1:03d}.jpg"
            for row in page:
                while True:
                    code = "".join(rng.choices(ALPHABET, k=8))
                    if code not in ids:
                        ids.add(code)
                        break
                row.update(id=code, sheet=sheet, flipped=paired and bool(rng.getrandbits(1)))
            image_path = sheets / sheet
            _sheet(page, paired, root).save(image_path, format="JPEG", quality=94, subsampling=0)
            manifest["sheets"].append({
                "sheet": sheet,
                "ids": [row["id"] for row in page],
                "sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
            })
        for path, data in (("key.json", rows), ("manifest.json", manifest)):
            (destination / path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except BaseException:
        # Only this invocation's newly claimed directory may be cleaned up.
        shutil.rmtree(destination)
        raise
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", required=True, type=int)
    args = parser.parse_args()
    build(args.records, args.raw, args.output, args.seed)
