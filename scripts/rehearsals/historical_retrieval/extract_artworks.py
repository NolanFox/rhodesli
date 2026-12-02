"""Extract credited Figure 2 examples from the CC BY paper, without network access."""

import argparse
import hashlib
import io
from pathlib import Path

import fitz
from PIL import Image


PAPER_HASH = "86659e40eb9d1ccbe2f412a421f75d37357677d054f42bc74afe93ad388245c0"
# Figure panel, embedded PDF object, column where the right-hand work begins.
PANELS = (("b", 9, 206), ("c", 10, 189), ("d", 11, 220), ("f", 13, 183), ("h", 15, 205))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    with args.paper.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != PAPER_HASH:
            raise ValueError("This extraction requires the pinned Eurographics paper.")
    args.output_directory.mkdir(exist_ok=False)
    with fitz.open(args.paper) as doc:
        for panel, xref, dividing_column in PANELS:
            with Image.open(io.BytesIO(doc.extract_image(xref)["image"])) as raw:
                rgb = raw.convert("RGB")
            for side, (left, right) in (("left", (0, dividing_column)), ("right", (dividing_column, rgb.width))):
                cropped = rgb.crop((left, 0, right, rgb.height))
                cropped.save(args.output_directory / f"figure-2{panel}-{side}.png")


if __name__ == "__main__":
    main()
