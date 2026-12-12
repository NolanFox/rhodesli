"""Exercise the offline packet builder with synthetic blocks of colour."""

import hashlib
import json

import pytest
from PIL import Image, PngImagePlugin

import packet


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(packet, "SIDE", 180)
    raw = tmp_path / "raw"
    raw.mkdir()
    for name, colour in (("red.png", "red"), ("blue.png", "blue")):
        info = PngImagePlugin.PngInfo()
        info.add_text("Description", "private-source-metadata")
        Image.new("RGB", (40, 20), colour).save(raw / name, pnginfo=info)
    return raw, tmp_path / "input.json", tmp_path / "blind"


def _read(path):
    return json.loads(path.read_text())


def _make(files, rows, seed=51):
    raw, records, output = files
    records.write_text(json.dumps(rows))
    return packet.build(records, raw, output, seed)


def test_pairs_anonymous_order_side_and_digest(files):
    raw, records, out = files
    data = [{"a": "red.png", "b": "blue.png", "group": f"hidden-{i}"} for i in range(11)]
    result = _make(files, data)
    assert result == _read(out / "manifest.json")
    assert set(result) == {"mode", "sheets"} and result["mode"] == "pair"
    sheets = result["sheets"]
    assert [len(entry["ids"]) for entry in sheets] == [3, 3, 3, 2]
    assert {p.name for p in (out / "sheets").iterdir()} == {entry["sheet"] for entry in sheets}
    key = _read(out / "key.json")
    assert {row["group"] for row in key} == {row["group"] for row in data}
    assert [row["group"] for row in key] != [row["group"] for row in data]
    assert {row["flipped"] for row in key} == {True, False}
    ids = [code for sheet in sheets for code in sheet["ids"]]
    assert ids == [row["id"] for row in key]
    assert len(set(ids)) == len(data)
    assert all(len(code) == 8 and set(code) <= set(packet.ALPHABET) for code in ids)
    for entry in sheets:
        assert set(entry) == {"sheet", "ids", "sha256"}
        path = out / "sheets" / entry["sheet"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        for secret in (b"red.png", b"blue.png", b"private-source-metadata", b"hidden-"):
            assert secret not in path.read_bytes() and secret not in (out / "manifest.json").read_bytes()
        with Image.open(path) as sheet:
            assert sheet.format == "JPEG" and path.suffix == ".jpg"
            assert max(sheet.size) <= 1600 and not sheet.getexif()
            assert not ({"exif", "icc_profile", "comment", "xmp"} & sheet.info.keys())
            for i, code in enumerate(entry["ids"]):
                row = next(r for r in key if r["id"] == code)
                assert row["sheet"] == path.name
                h = packet.SIDE // 2
                y = (packet.GAP + packet.HEADER + h) * i + packet.GAP + packet.HEADER + h // 2
                x = packet.GAP + packet.SIDE // 2
                colours = [sheet.getpixel((x, y)), sheet.getpixel((x + packet.GAP + packet.SIDE, y))]
                if row["flipped"]:
                    colours.reverse()
                assert colours[0] == pytest.approx((255, 0, 0), abs=4)
                assert colours[1] == pytest.approx((0, 0, 255), abs=4)
    duplicate = out.with_name("replay")
    assert packet.build(records, raw, duplicate, 51) == result
    assert _read(duplicate / "key.json") == key
    fresh = out.with_name("fresh")
    assert packet.build(records, raw, fresh, 52) != result


def test_single_whole_frame_rotation_and_aspect(files):
    raw, _, out = files
    image = Image.new("RGB", (40, 20), "red")
    image.paste("blue", (20, 0, 40, 20))
    exif = Image.Exif()
    exif[274] = 6  # Portrait after clockwise rotation.
    image.save(raw / "blocks.png", exif=exif)
    rows = [{"a": "blocks.png", "group": "sample"}] * 5
    manifest = _make(files, rows)
    assert manifest["mode"] == "single"
    assert [len(e["ids"]) for e in manifest["sheets"]] == [4, 1]
    assert all(row["flipped"] is False for row in _read(out / "key.json"))
    with Image.open(out / "sheets" / manifest["sheets"][0]["sheet"]) as page:
        assert not page.getexif()
        assert page.height == 2 * (packet.SIDE + packet.HEADER) + 3 * packet.GAP
        for column in range(2):
            x = packet.GAP + packet.SIDE // 2 + column * (packet.SIDE + packet.GAP)
            y = packet.GAP + packet.HEADER
            assert page.getpixel((x, y)) == pytest.approx((255, 0, 0), abs=12)
            assert page.getpixel((x, y + packet.SIDE - 1)) == pytest.approx((0, 0, 255), abs=12)
            assert page.getpixel((x - packet.SIDE // 4 - 1, y + 4)) == pytest.approx(packet.BACKGROUND, abs=12)
            assert page.getpixel((x - packet.SIDE // 4, y + 4)) == pytest.approx((255, 0, 0), abs=12)


@pytest.mark.parametrize("paired", [False, True])
def test_long_side_includes_all_margins_and_headers(files, monkeypatch, paired):
    raw, _, out = files
    monkeypatch.setattr(packet, "SIDE", 800)
    Image.new("RGB", (20, 30), "green").save(raw / "upright.png")
    row = {"a": "upright.png", "group": "sample"}
    if paired:
        row["b"] = "blue.png"
    manifest = _make(files, [row] * (3 if paired else 4))
    page, = manifest["sheets"]
    with Image.open(out / "sheets" / page["sheet"]) as sheet:
        assert max(sheet.size) == 1600
        assert not sheet.getexif()


@pytest.mark.parametrize("name", ["", ".", "..", "../red.png", "/red.png", r"..\red.png", "absent.png"])
def test_rejects_non_basenames_and_missing_inputs(files, name):
    with pytest.raises(ValueError):
        _make(files, [{"a": "blue.png", "b": name, "group": "sample"}])
    assert not files[2].exists()


@pytest.mark.parametrize("rows", [
    [],
    [{"a": "blue.png"}],
    [{"a": "red.png", "group": "sample", "id": "existing"}],
    [{"a": "red.png", "group": "sample"}, {"a": "blue.png", "b": "red.png", "group": "other"}],
])
def test_rejects_invalid_manifest(files, rows):
    with pytest.raises(ValueError):
        _make(files, rows)
    assert not files[2].exists()


def test_rejects_symlinked_input_and_output_inside_raw(files):
    raw, records, out = files
    (raw / "alias.png").symlink_to(raw / "blue.png")
    with pytest.raises(ValueError):
        _make(files, [{"a": "alias.png", "group": "sample"}])
    with pytest.raises(ValueError):
        _make((raw, records, raw / "bad"), [{"a": "blue.png", "group": "sample"}])
    assert not out.exists() and not (raw / "bad").exists()


@pytest.mark.parametrize("marker", ["folder", "file", "bare"])
def test_rejects_git_tree_even_via_symlink(files, marker):
    raw, records, out = files
    repo = out.parent / "repo"
    (repo / "sub").mkdir(parents=True)
    if marker == "folder":
        (repo / ".git").mkdir()
    elif marker == "file":
        (repo / ".git").touch()
    else:
        (repo / "HEAD").touch()
        (repo / "objects").mkdir()
    out.symlink_to(repo / "sub", target_is_directory=True)
    with pytest.raises(ValueError):
        _make((raw, records, out / "bad"), [{"a": "blue.png", "group": "sample"}])
    assert not (repo / "sub" / "bad").exists()


def test_no_overwrite_and_no_partial_delivery(files):
    raw, _, out = files
    (raw / "broken.png").write_bytes(b"invalid")
    with pytest.raises(OSError):
        _make(files, [{"a": "broken.png", "group": "sample"}])
    assert not out.exists()
    out.mkdir()
    sentinel = out / "keep"
    sentinel.write_text("private")
    with pytest.raises(FileExistsError):
        _make(files, [{"a": "blue.png", "group": "sample"}])
    assert sentinel.read_text() == "private"
