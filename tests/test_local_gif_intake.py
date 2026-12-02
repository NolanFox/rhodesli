"""Local face extraction consumes the same frame and palette as its saved crops."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from PIL import Image, ImageOps

from app.upload_staging import validate_upload
from core import ingest_inbox as ingest
from core.crop_faces import add_padding, read_scan_bgr


@pytest.mark.parametrize("suffix", ["gif", "jpg"])
def test_full_hybrid_and_crop_share_original_pixels(tmp_path, monkeypatch, suffix):
    source = tmp_path / f"scan.{suffix}"
    rgb = Image.new("RGB", (48, 32), (212, 35, 18))
    rgb.paste((12, 54, 177), (16, 8, 37, 28))
    if suffix == "jpg":
        exif = Image.Exif()
        exif[274] = 6
        rgb.save(source, exif=exif)
    else:
        rgb.save(source)

    with Image.open(source) as photo:
        expected = cv2.cvtColor(np.asarray(ImageOps.exif_transpose(photo).convert("RGB")), cv2.COLOR_RGB2BGR)
    if suffix == "jpg":
        assert np.array_equal(expected, cv2.imread(str(source)))
    full_seen, hybrid_seen = [], []

    def full(image):
        full_seen.append(image)
        return []

    def hybrid(image, **_):
        hybrid_seen.append(image)
        return np.empty((0, 5)), None

    monkeypatch.setattr(ingest, "get_face_analyzer", lambda: SimpleNamespace(get=full))
    monkeypatch.setattr(ingest, "get_hybrid_models", lambda: (SimpleNamespace(detect=hybrid), object()))
    for extractor, seen in ((ingest.extract_faces, full_seen), (ingest.extract_faces_hybrid, hybrid_seen)):
        result, w, h = extractor(source)
        assert result == [] and (h, w) == expected.shape[:2]
        assert np.array_equal(seen[0], expected)

    bounds = [8, 6, 26, 24]
    name = ingest.generate_crop({"filepath": source, "face_id": "example", "bbox": bounds}, tmp_path / "crops")
    x1, y1, x2, y2 = add_padding(bounds, expected.shape)
    ok, encoded = cv2.imencode(".jpg", expected[y1:y2, x1:x2], [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok and (tmp_path / "crops" / name).read_bytes() == encoded.tobytes()


def test_animated_gif_can_be_staged_but_is_not_a_still_region(tmp_path, caplog):
    source = tmp_path / "animated.gif"
    frame = Image.new("RGB", (32, 24), "blue")
    frame.save(source, save_all=True, append_images=[Image.new("RGB", frame.size, "red")], duration=50, loop=0)
    content = source.read_bytes()
    assert validate_upload(content, ".gif") == (1, len(content))
    with pytest.raises(ValueError, match="Could not read image"):
        ingest.extract_faces(source)
    assert ingest.generate_crop(
        {"filepath": source, "face_id": "animated", "bbox": [0, 0, 16, 12]}, tmp_path / "crops"
    ) is None
    assert "single-frame GIF" in caplog.text
    assert source.read_bytes() == content


def test_multiframe_tiff_keeps_existing_opencv_decode(tmp_path):
    path = tmp_path / "pages.tif"
    frame = Image.new("RGB", (32, 24), "blue")
    frame.save(path, save_all=True, append_images=[Image.new("RGB", frame.size, "red")])
    assert np.array_equal(read_scan_bgr(path), cv2.imread(str(path)))
