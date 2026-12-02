#!/usr/bin/env python3
"""Compare scoped local OCR on catalog-matched public historical print scans."""

import argparse
import hashlib
import json
import platform
import re
import tempfile
import unicodedata
from pathlib import Path

from PIL import Image, ImageOps

from scripts.curator_ocr_area import read_raster, region_lines, draft_options, vision_reader


FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/historical_ocr_loc.json"
VARIANTS = ("whole_then_filter", "crop_native", "crop_2x")


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold(), re.UNICODE)


def distance(left, right):
    """Levenshtein distance using one row of memory per token sequence."""
    row = list(range(len(right) + 1))
    for index, token in enumerate(left, 1):
        next_row = [index]
        for j, other in enumerate(right, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (token != other)))
        row = next_row
    return row[-1]


def contains(tokens, phrase):
    return bool(phrase) and any(tokens[index:index + len(phrase)] == phrase for index in range(len(tokens)))


def _box(value, size):
    width, height = size
    if len(value) != 4 or not all(type(coordinate) is int for coordinate in value):
        raise ValueError("A scored region needs four displayed integer bounds.")
    x1, y1, x2, y2 = value
    if not 0 <= x1 < x2 <= width or not 0 <= y1 < y2 <= height:
        raise ValueError("A scored region is outside its pinned displayed scan.")
    return tuple(value)


def open_public(asset, root):
    name = asset["file"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.jpg", name):
        raise ValueError("A fixture source must use its trusted local JPEG filename.")
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Public image {name} is unavailable. Download it from the published fixture source.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != asset["sha256"]:
            raise ValueError(f"Cached public image {name} differs from the fixture checksum.")
        stream.seek(0)
        with Image.open(stream) as image:
            displayed = ImageOps.exif_transpose(image).convert("RGB")
    if tuple(asset["display_size"]) != displayed.size:
        raise ValueError("A source image differs from the declared displayed geometry.")
    return displayed


def _metrics(case, observations):
    reference, query = words(case["catalog_reference"]), words(case["query"])
    if not reference or not contains(reference, query):
        raise ValueError("A historical case needs an independently cataloged phrase and one query in that phrase.")
    actual = words(" ".join(text for text, _ in observations))
    return {
        "reference_words": len(reference), "reference_characters": len(" ".join(reference)),
        "word_edits": distance(reference, actual), "character_edits": distance(" ".join(reference), " ".join(actual)),
        "recognized": bool(actual), "exact_lexical_region": reference == actual, "query_hit": contains(actual, query),
    }


def evaluate(fixture, root, reader):
    if (fixture.get("schema") != "rhodesli-historical-ocr-public/1" or fixture.get("rights_scope") != "public_domain_us"
        or fixture.get("reference_kind") != "independent_loc_catalog_selected_printed_phrases"):
        raise ValueError("A public-domain fixture with independent catalog text is required.")
    totals = {key: {"engine_calls": 0, "elapsed_seconds": 0.0} for key in VARIANTS}
    details, revisions, digests = [], set(), set()
    for asset in fixture["assets"]:
        if asset["sha256"] in digests:
            raise ValueError("Duplicate image bytes cannot enter the historical benchmark twice.")
        digests.add(asset["sha256"])
        with open_public(asset, root) as image:
            src_box = (0, 0, image.width, image.height)
            baseline, elapsed, revision = read_raster(reader, image.copy(), src_box, 1)
            revisions.add(revision)
            totals["whole_then_filter"]["engine_calls"] += 1
            totals["whole_then_filter"]["elapsed_seconds"] += elapsed
            for case in asset["regions"]:
                bounds = _box(case["bounds"], image.size)
                primary = region_lines(baseline, bounds)
                variants = {"whole_then_filter": _metrics(case, primary)}
                for key, scale in (("crop_native", 1), ("crop_2x", 2)):
                    observations, elapsed, revision = read_raster(reader, image.crop(bounds), bounds, scale)
                    revisions.add(revision)
                    totals[key]["engine_calls"] += 1
                    totals[key]["elapsed_seconds"] += elapsed
                    selected = region_lines(observations, bounds)
                    variants[key] = _metrics(case, selected)
                options = draft_options(primary, selected)
                query = words(case["query"])
                reference = words(case["catalog_reference"])
                review = {
                    "drafts": len(options), "added_alternatives": sum(key == "crop_2x" for key, _ in options),
                    "any_query_hit": any(contains(words(text), query) for _, text in options),
                    "any_exact_lexical_draft": any(words(text) == reference for _, text in options),
                }
                details.append({"item": asset["item_url"], "region": case["region"], "variants": variants, "review": review})
    if not details or len(revisions) != 1:
        raise ValueError("Evaluation needs cataloged regions scored with one consistent OCR revision.")
    for key, values in totals.items():
        sums = {measure: sum(row["variants"][key][measure] for row in details)
                for measure in details[0]["variants"][key]}
        values.update(sums, word_error_rate=sums["word_edits"] / sums["reference_words"],
                      character_error_rate=sums["character_edits"] / sums["reference_characters"])
        values["elapsed_seconds"] = round(values["elapsed_seconds"], 3)
    review = {key: sum(row["review"][key] for row in details) for key in details[0]["review"]}
    review["engine_calls"] = totals["whole_then_filter"]["engine_calls"] + totals["crop_2x"]["engine_calls"]
    review["elapsed_seconds"] = round(totals["whole_then_filter"]["elapsed_seconds"] + totals["crop_2x"]["elapsed_seconds"], 3)
    return {"schema": "rhodesli-historical-ocr-metrics/1", "reference_kind": fixture["reference_kind"],
            "assets": len(digests), "regions": len(details), "vision_revision": revisions.pop(),
            "variants": totals, "optional_two_reading_review": review, "cases": details}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Directory with five cached public fixture JPEGs")
    args = parser.parse_args(argv)
    try:
        fixture_bytes = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory(prefix="rhodesli-public-ocr-") as temp:
            report = evaluate(json.loads(fixture_bytes), args.root, vision_reader(Path(temp)))
    except (KeyError, TypeError, OSError) as error:
        parser.error(f"The historical fixture could not be evaluated ({type(error).__name__}).")
    except ValueError as error:
        parser.error(str(error))
    report.update(fixture_sha256=hashlib.sha256(fixture_bytes).hexdigest(), macos=platform.mac_ver()[0],
                  language="en-US", language_correction=False)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
