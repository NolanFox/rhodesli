"""Validate and prepare administrator uploads without running detection."""

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from PIL import Image

FILE_LIMIT = 50 * 1024 * 1024
BATCH_LIMIT = 500 * 1024 * 1024
ITEM_LIMIT = 200
PIXEL_LIMIT = 40_000_000
IMAGE_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".gif": "GIF",
    ".bmp": "BMP",
    ".webp": "WEBP",
    ".tiff": "TIFF",
    ".tif": "TIFF",
}


class InvalidUpload(ValueError):
    """The batch cannot safely be staged."""


def validate_image(content, suffix):
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format != IMAGE_FORMATS[suffix]:
                raise InvalidUpload("Image bytes do not match the file extension.")
            if image.width * image.height > PIXEL_LIMIT:
                raise InvalidUpload("The image exceeds the 40 megapixel limit.")
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidUpload("The image could not be decoded.") from exc


def validate_upload(content, suffix):
    if suffix in IMAGE_FORMATS:
        validate_image(content, suffix)
        return 1, len(content)
    if suffix != ".zip":
        raise InvalidUpload("File type is not allowed. Choose an image or ZIP archive.")
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            images = [
                item for item in archive.infolist()
                if not item.is_dir()
                and not any(part.startswith((".", "__MACOSX")) for part in Path(item.filename).parts)
                and Path(item.filename).suffix.lower() in IMAGE_FORMATS
            ]
            if not images or len(images) > ITEM_LIMIT:
                raise InvalidUpload(f"Each ZIP must contain between 1 and {ITEM_LIMIT} images.")
            expanded_size = sum(item.file_size for item in images)
            if expanded_size > BATCH_LIMIT:
                raise InvalidUpload("The images in this ZIP exceed the expanded size limit.")
            for item in images:
                if item.file_size > FILE_LIMIT:
                    raise InvalidUpload("An image in this ZIP exceeds the 50 MB limit.")
                validate_image(archive.read(item), Path(item.filename).suffix.lower())
            return len(images), expanded_size
    except (BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
        raise InvalidUpload("The ZIP archive could not be read.") from exc


async def prepare_uploads(files, draft, job_id, *, unique_names):
    """Preserve original bytes and provide a collision-free storage name."""
    if not 1 <= len(files) <= ITEM_LIMIT:
        raise InvalidUpload(f"Select between 1 and {ITEM_LIMIT} files.")
    manifest = []
    total = expanded_total = image_total = 0
    for index, file in enumerate(files):
        original = Path(file.filename.replace("\\", "/")).name
        suffix = Path(original).suffix.lower()
        data = await file.read(FILE_LIMIT + 1)
        total += len(data)
        if len(data) > FILE_LIMIT or total > BATCH_LIMIT:
            raise InvalidUpload("The upload exceeds the file or batch size limit.")
        image_count, expanded_size = validate_upload(data, suffix)
        image_total += image_count
        expanded_total += expanded_size
        if image_total > ITEM_LIMIT or expanded_total > BATCH_LIMIT:
            raise InvalidUpload("The batch exceeds the expanded image count or size limit.")
        stem = re.sub(r"[^\w.-]", "_", Path(original).stem).lstrip(".")[:80] or "photo"
        filename = f"{stem}{suffix}"
        if unique_names or (draft / filename).exists():
            filename = f"{job_id}-{index + 1}-{filename}"
        (draft / filename).write_bytes(data)
        manifest.append({
            "filename": filename,
            "original_filename": original,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    return manifest


def stage_manifest_digest(manifest: list) -> str:
    serialized = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def check_publication_receipt(data: bytes, upload: dict) -> dict:
    """Validate that the operator's receipt covers this complete staged job."""
    receipt = json.loads(data)
    if (
        receipt["schema"] != "rhodesli-publication-receipt/1"
        or receipt["job_id"] != upload["job_id"]
        or receipt["community_id"] != upload["community_id"]
        or receipt["community_slug"] != upload["community_slug"]
        or receipt["stage_manifest_sha256"] != stage_manifest_digest(upload["manifest"])
        or receipt["complete_batch"] is not True
        or not re.fullmatch(r"[0-9a-f]{64}", receipt["approval_sha256"])
    ):
        raise ValueError("The publication receipt does not cover this full batch.")
    photos = receipt["catalog_photos"]
    if not 1 <= len(photos) <= ITEM_LIMIT or [photo["photo_id"] for photo in photos] != receipt["photo_ids"]:
        raise ValueError("The publication receipt has invalid photo references.")
    expected = {photo["path"] for photo in photos}
    expected.update(f"crops/{face['face_id']}.jpg" for photo in photos for face in photo["faces"])
    objects = receipt["objects"]
    if len(objects) != len(expected) or {obj["key"] for obj in objects} != expected or not all(
        re.fullmatch(r"[0-9a-f]{64}", obj["sha256"]) for obj in objects
    ):
        raise ValueError("The publication receipt is missing verified object references.")
    return receipt
