"""Compare local Vision rectangle proposals on opted-in, pinned CC0 photographs."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image, ImageDraw

from scripts.rehearsals.archive_album.museum_intake import read_catalog

OVERLAP = 0.4
SMALL_PIXELS = 64


def area(bounds):
    return max(0, bounds[2] - bounds[0]) * max(0, bounds[3] - bounds[1])


def iou(a, b):
    intersection = area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
    union = area(a) + area(b) - intersection
    return intersection / union if union else 0


def unique_tiles(boxes):
    result = []
    for row in sorted(boxes, key=lambda box: (box["score"], area(box["bounds"])), reverse=True):
        if all(iou(row["bounds"], old["bounds"]) < OVERLAP for old in result):
            result.append(row)
    return result


def pair_proposals(whole, tiles):
    candidates = [(iou(a["bounds"], b["bounds"]), i, j) for i, a in enumerate(whole) for j, b in enumerate(tiles)]
    paired = []
    used_whole, used_tiles = set(), set()
    for overlap, i, j in sorted(candidates, reverse=True):
        if overlap >= OVERLAP and i not in used_whole and j not in used_tiles:
            paired.append({"whole": i, "tile": j, "iou": round(overlap, 4)})
            used_whole.add(i)
            used_tiles.add(j)
    return paired, [i for i in range(len(whole)) if i not in used_whole], [j for j in range(len(tiles)) if j not in used_tiles]


def is_small(row):
    left, top, right, bottom = row["bounds"]
    return min(right - left, bottom - top) <= SMALL_PIXELS


def render_sheet(rows, source, output):
    # Adjacent full images show the same pixels under each set of model proposals.
    panel_width, panel_height = 290, 234
    columns = 2
    sheet = Image.new("RGB", (panel_width * 2 * columns, panel_height * ((len(rows) + columns - 1) // columns)), "#f6f3ea")
    draw = ImageDraw.Draw(sheet)
    for index, row in enumerate(rows):
        x = (index % columns) * panel_width * 2
        y = (index // columns) * panel_height
        with Image.open(source / row["filename"]) as displayed:
            w, h = displayed.size
            photo = displayed.convert("RGB")
            photo.thumbnail((panel_width - 22, panel_height - 44))
        for offset, label, boxes, exclusive in (
            (0, "Whole", row["whole"]["boxes"], row["whole_only"]),
            (panel_width, "Tiles", row["tiles_after_merge"], row["tile_only"]),
        ):
            draw.text((x + offset + 8, y + 6), f'{row["filename"]} | {label}: {len(boxes)} proposals', fill="#211e1a")
            left = x + offset + (panel_width - photo.width) // 2
            top = y + 25
            sheet.paste(photo, (left, top))
            for i, box in enumerate(boxes):
                x0, y0, x1, y1 = box["bounds"]
                bounds = (left + x0 * photo.width / w, top + y0 * photo.height / h,
                          left + x1 * photo.width / w, top + y1 * photo.height / h)
                draw.rectangle(bounds, outline="#ffba43" if i in exclusive else "#50e0ad", width=2)
    sheet.save(output)


def run(inventory, output, records):
    started = perf_counter()
    with TemporaryDirectory(prefix="vision-", dir=output) as tmp:
        executable = Path(tmp) / "region-detector"
        subprocess.run([
            "/usr/bin/xcrun", "clang", "-O2", "-fobjc-arc", "-fno-modules", "-mmacosx-version-min=10.15",
            "-framework", "Foundation", "-framework", "Vision", "-framework", "CoreGraphics", "-framework", "ImageIO",
            str(Path(__file__).with_name("vision_face_regions.m")), "-o", str(executable),
        ], check=True, timeout=60)
        compiled = perf_counter()
        payload = subprocess.run([str(executable), *(str(inventory.parent / name) for name in records)],
                                 check=True, timeout=180, capture_output=True)
    finished = perf_counter()
    rows = json.loads(payload.stdout)
    if [row["filename"] for row in rows] != list(records):
        raise ValueError("The detector did not return every selected derivative in order.")
    for row in rows:
        entry = records[row["filename"]]
        if row["size"] != entry["dimensions"]:
            raise ValueError("The detector does not use the pinned displayed pixel dimensions.")
        row["source_sha256"] = entry["sha256"]
        whole = row["whole"]["boxes"]
        tiles = row["tiles_after_merge"] = unique_tiles(row["tiles"]["boxes"])
        row["matched"], row["whole_only"], row["tile_only"] = pair_proposals(whole, tiles)
    whole_count = sum(len(r["whole"]["boxes"]) for r in rows)
    tile_count = sum(len(r["tiles_after_merge"]) for r in rows)
    unmatched_whole = sum(len(r["whole_only"]) for r in rows)
    unmatched_tiles = sum(len(r["tile_only"]) for r in rows)
    whole_small = sum(is_small(box) for r in rows for box in r["whole"]["boxes"])
    tiles_small = sum(is_small(box) for r in rows for box in r["tiles_after_merge"])
    result = {
        "detector": "Apple Vision VNDetectFaceRectanglesRequest revision 3",
        "os": platform.mac_ver()[0],
        "inputs": len(rows), "human_annotated_inputs": 0, "untimed_warmup_calls": 5,
        "whole_calls": len(rows), "tile_calls": len(rows) * 4,
        "whole_boxes": whole_count, "tile_boxes_raw": sum(len(r["tiles"]["boxes"]) for r in rows),
        "tile_boxes_after_merge": tile_count, "whole_only_boxes": unmatched_whole, "tile_only_boxes": unmatched_tiles,
        "matched_boxes": whole_count - unmatched_whole, "proposals_if_keeping_whole_plus_unmatched_tiles": whole_count + unmatched_tiles,
        "images_with_whole_boxes": sum(bool(r["whole"]["boxes"]) for r in rows),
        "images_with_tile_boxes": sum(bool(r["tiles_after_merge"]) for r in rows),
        "whole_small_boxes": whole_small, "tile_small_boxes": tiles_small,
        "tile_only_small_boxes": sum(is_small(r["tiles_after_merge"][j]) for r in rows for j in r["tile_only"]),
        "small_region_short_side_max_display_pixels": SMALL_PIXELS, "overlap_iou_threshold": OVERLAP,
        "whole_seconds": round(sum(r["whole"]["seconds"] for r in rows), 3),
        "tiles_seconds": round(sum(r["tiles"]["seconds"] for r in rows), 3),
        "compile_seconds": round(compiled - started, 3),
        "detector_wall_seconds_including_warmup": round(finished - compiled, 3),
    }
    (output / "aggregate.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / "private-proposals.json").write_text(json.dumps(rows, indent=2) + "\n")
    render_sheet(rows, inventory.parent, output / "private-contact-sheet.png")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="Local source inventory with per-item CC0 rights and exact digests.")
    parser.add_argument("--output", type=Path, required=True, help="New restricted output directory outside Git.")
    parser.add_argument("--execute", action="store_true", help="Opt these pinned derivatives into CPU/device-local proposals.")
    args = parser.parse_args()
    _, records = read_catalog(args.inventory)
    if not 1 <= len(records) <= 30:
        parser.error("Choose no more than 30 explicitly selected images.")
    for name in records:
        with Image.open(args.inventory.parent / name) as image:
            if image.format != "JPEG" or image.getexif().get(274, 1) != 1 or image.width * image.height > 4_000_000:
                parser.error("Choose bounded upright web JPEG derivatives with orientation already applied.")
    if not args.execute:
        print(f"Validated {len(records)} photos. Use --execute to run this local-only comparison.")
        return
    if platform.system() != "Darwin":
        parser.error("The comparison requires the installed macOS Vision framework and command line developer tools.")
    output = args.output.resolve()
    if output.exists() or any((p / ".git").exists() for p in output.parents):
        parser.error("Choose a new private output directory outside Git checkouts.")
    output.mkdir(mode=0o700, parents=True)
    run(args.inventory.resolve(), output, records)


if __name__ == "__main__":
    main()
