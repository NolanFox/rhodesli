"""Read a source-bound scan area with the desk's existing local OCR engine."""

from io import BytesIO
import json
import math
import time
import unicodedata

from PIL import Image, ImageOps

from scripts.curator_reading import ASSETS, LANGUAGES, has_ocr, run_local

LIMIT = 3600


def normalize_lines(reading, original_box):
    """Map tool locations from the supplied raster back to full displayed pixels."""
    left, top, right, bottom = original_box
    result = []
    for row in reading["lines"]:
        text = row["text"].strip()
        source = row["box"]
        if not text or len(source) != 4 or not all(math.isfinite(value) and 0 <= value <= 1 for value in source):
            continue
        x1, y1, x2, y2 = source
        if x1 >= x2 or y1 >= y2:
            continue
        result.append((text, (left + x1 * (right - left), top + y1 * (bottom - top),
                              left + x2 * (right - left), top + y2 * (bottom - top))))
    return result


def region_lines(observations, box):
    x1, y1, x2, y2 = box
    filtered = [(text, bounds) for text, bounds in observations
                if x1 <= (bounds[0] + bounds[2]) / 2 < x2 and y1 <= (bounds[1] + bounds[3]) / 2 < y2]
    return sorted(filtered, key=lambda row: ((row[1][1] + row[1][3]) / 2, row[1][0]))


def read_raster(reader, raster, source_bounds, scale):
    start = time.perf_counter()
    if scale > 1:
        factor = min(scale, LIMIT / max(raster.size))
        if factor > 1:
            raster = raster.resize(tuple(round(length * factor) for length in raster.size), Image.Resampling.LANCZOS)
    raster.thumbnail((LIMIT, LIMIT))
    reading = reader(raster)
    elapsed = time.perf_counter() - start
    return normalize_lines(reading, source_bounds), elapsed, reading["revision"]


def vision_reader(work, language="en-US"):
    if language not in LANGUAGES:
        raise ValueError("Choose a supported printed language or transcribe by hand.")
    if not has_ocr():
        raise ValueError("Local area reading requires Apple Vision and macOS command line tools.")
    binary = work / "read-scan"
    run_local(["/usr/bin/xcrun", "clang", "-fobjc-arc", "-fno-modules", "-mmacosx-version-min=10.15",
               "-framework", "Foundation", "-framework", "Vision", "-framework", "CoreGraphics",
               str(ASSETS / "read_scan.m"), "-o", str(binary)], timeout=45, cwd=work)

    def read(raster):
        input_path = work / "scan.png"
        raster.save(input_path, format="PNG")
        result = json.loads(run_local([str(binary), str(input_path), language], timeout=90, cwd=work))
        if "unsupported_language" in result:
            raise ValueError("This Apple Vision installation does not support that printed language.")
        return result

    return read


def display_image(original):
    with Image.open(original) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("Choose a still, single-frame scan for area reading.")
        return ImageOps.exif_transpose(source).convert("RGB")


def display_size(original):
    with display_image(original) as image:
        return image.size


def checked_area(bounds, size):
    x1, y1, x2, y2 = bounds
    if not (0 <= x1 < x2 <= size[0] and 0 <= y1 < y2 <= size[1]):
        raise ValueError("Choose a valid rectangle inside the displayed scan.")
    return bounds


def inspection_jpeg(original, bounds=None, *, expected_size=None):
    """Return an on-demand preview in displayed coordinates, never modify the source."""
    with display_image(original) as image, BytesIO() as output:
        if expected_size is not None and image.size != expected_size:
            raise ValueError("The displayed scan dimensions no longer match the saved area.")
        if bounds is None:
            image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            image.save(output, "JPEG", quality=90)
        else:
            with image.crop(checked_area(bounds, image.size)) as crop:
                crop.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                crop.save(output, "JPEG", quality=94)
        return output.getvalue()


def draft_options(baseline, alternate):
    """Keep source text in nonblank review options, with the whole scan first."""
    options, seen = [], set()
    for key, observations in (("whole_then_filter", baseline), ("crop_2x", alternate)):
        text = "\n".join(text for text, _ in observations)
        signature = " ".join(unicodedata.normalize("NFC", text).split())
        if signature and signature not in seen:
            options.append((key, text))
            seen.add(signature)
    return options


def compare_area(original, bounds, expected_size, work, language):
    with display_image(original) as image:
        if image.size != expected_size:
            raise ValueError("Scan dimensions changed. Reopen the text area and try again.")
        checked_area(bounds, image.size)
        reader = vision_reader(work, language)
        whole, _, first = read_raster(reader, image.copy(), (0, 0, *image.size), 1)
        crop, _, second = read_raster(reader, image.crop(bounds), bounds, 2)
    if first != second:
        raise ValueError("The local OCR version changed while reading the scan.")
    return first, draft_options(region_lines(whole, bounds), region_lines(crop, bounds))
