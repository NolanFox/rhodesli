"""Synthetic only. No OCR, archive access, keying or model calls."""

from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import random

from PIL import Image, ImageDraw, PngImagePlugin
import pytest

spec = importlib.util.spec_from_file_location("inscription_packet", Path(__file__).with_name("packet.py"))
packet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packet)


def read(path):
    return json.loads(path.read_text())


def prepare(private, monkeypatch):
    private.mkdir()
    receipt = []
    for field, name in (("PROTOCOL", "PROTOCOL.md"), ("ADDENDUM", "COORDINATOR_ADDENDUM.md")):
        text = f"fixture {field}".encode()
        fingerprint = sha256(text).hexdigest()
        monkeypatch.setattr(packet, field, fingerprint)
        (private / name).write_bytes(text)
        receipt.append(f"{fingerprint}  {name}")
    (private / "PROTOCOL.sha256").write_text("\n".join(receipt) + "\n")


@pytest.fixture
def source(tmp_path, monkeypatch):
    raw, private = tmp_path / "inputs", tmp_path / "private"
    raw.mkdir()
    prepare(private, monkeypatch)
    for j in range(36):
        image = Image.new("RGB", (250, 100), "white")
        ImageDraw.Draw(image).text((40, 30), f"TEST BLOCK {j:03d}   01/02/2003", fill="black")
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Description", "synthetic-source-marker")
        image.save(raw / f"item{j:02d}.png", pnginfo=meta)
    (raw / "copy.png").write_bytes((raw / "item00.png").read_bytes())
    (raw / "broken.png").write_bytes(b"unreadable")
    (raw / "linked.png").symlink_to(raw / "item01.png")
    return raw, private


def screening(source):
    raw, private = source
    result = packet.build(raw, private, "screen")
    entries = read(private / "screen/key.json")
    votes = []
    i = 0
    for entry in entries:
        if entry["blank"]:
            votes.append(dict(id=entry["id"], layout="SKIP"))
        else:
            votes.append(dict(id=entry["id"], layout=packet.STRATA[i % 3],
                              box=[800, 1000, 9700, 8500], rotation=0))
            i += 1
    return result, entries, votes


def study(source, result, votes):
    raw, private = source
    path = private / "screening.json"
    packet.save(path, votes)
    return packet.build(raw, private, "study", result["commitment"], packet.digest(path))


def check_blind(directory, expected):
    blind = directory / "blind"
    manifest = read(directory / "manifest.json")
    assert len(manifest) == expected
    assert set(p.name for p in blind.iterdir()) == {m["sheet"] for m in manifest} | {"INSTRUCTIONS.md"}
    assert len({m["sheet"] for m in manifest}) == expected
    for record in manifest:
        path = blind / record["sheet"]
        assert len(path.stem) == 10 and set(path.stem) <= set(packet.ALPHABET)
        assert packet.digest(path) == record["sha256"]
        assert b"synthetic-source-marker" not in path.read_bytes()
        with Image.open(path) as im:
            assert im.format == "JPEG" and max(im.size) <= 1600
            assert not im.getexif() and not im.info.keys() & {"comment", "icc_profile", "xmp"}
            im.verify()
    assert directory.stat().st_mode & 0o077 == 0


def test_private_two_stage_custody_and_exact_draw(source):
    raw, private = source
    before = packet.inventory(raw)
    result, entries, votes = screening(source)
    assert result["counts"] == dict(input=38, duplicates=1, presentations=39, unreadable=1, blanks=3)
    check_blind(private / "screen", 39)
    eligible = packet.eligible(entries, votes)
    selected = packet.draw(eligible)
    assert selected == packet.draw(packet.eligible(entries[::-1], votes[::-1]))
    rng = random.Random(2026122702)
    for i, layout in enumerate(packet.STRATA):
        assert [r["sha256"] for r in selected[10*i:10*i+10]] == rng.sample(
            sorted(r["sha256"] for r in eligible[layout]), 10)
    report = study(source, result, votes[::-1])
    assert report["counts"]["presentations"] == 36
    assert report["counts"]["screening_lock"] == packet.digest(private / "SCREENING_LOCK.json")
    check_blind(private / "study", 36)
    key = read(private / "study/key.json")
    assert {r["id"] for r in entries}.isdisjoint(r["id"] for r in key)
    original = [r for r in key if not r["blank"] and not r["repeat"]]
    assert Counter(r["layout"] for r in original) == {s: 10 for s in packet.STRATA}
    assert len({r["sha256"] for r in original}) == 30
    repeated = [r for r in key if r.get("repeat")]
    assert Counter(r["layout"] for r in repeated) == {s: 1 for s in packet.STRATA}
    for repeat in repeated:
        match, = [r for r in original if r["sha256"] == repeat["sha256"]]
        assert packet.digest(private / "study/blind" / (repeat["id"] + ".jpg")) == packet.digest(
            private / "study/blind" / (match["id"] + ".jpg"))
    assert packet.inventory(raw) == before
    with pytest.raises(ValueError, match="replace"):
        study(source, result, votes)


def test_sparse_layout_is_locked_before_quota_and_cannot_be_redrawn(source):
    _, private = source
    result, _, votes = screening(source)
    sparse = [dict(id=r["id"], layout="SKIP") if r["layout"] == "STAMP" else r for r in votes]
    report = study(source, result, sparse)
    assert report["status"] == "UNDERPOWERED" and report["counts"]["eligible"]["STAMP"] == 0
    assert not (private / "study").exists()
    assert (private / "screen/key.json").exists()
    with pytest.raises(ValueError, match="already locked"):
        study(source, result, votes)


@pytest.mark.parametrize("defect", ["missing", "duplicate", "foreign", "metadata", "box", "rotation", "control"])
def test_refuse_bad_screening(defect):
    key = [dict(id="sample", source="synthetic", sha256="0", blank=False), dict(id="ctrl", blank=True)]
    votes = [dict(id="sample", layout="STAMP", box=[0, 0, 9000, 9999], rotation=270),
             dict(id="ctrl", layout="SKIP")]
    if defect == "missing":
        votes.pop()
    elif defect == "duplicate":
        votes.append(votes[0])
    elif defect == "foreign":
        votes[0]["id"] = "unknown"
    elif defect == "metadata":
        votes[0]["text"] = "test"
    elif defect == "box":
        votes[0]["box"] = [0, True, 10, 10001]
    elif defect == "rotation":
        votes[0]["rotation"] = 45
    else:
        votes[1] = dict(votes[0], id="ctrl")
    with pytest.raises(ValueError):
        packet.eligible(key, votes)


@pytest.mark.parametrize("change", ["source", "sheet", "key", "receipt", "response", "addendum"])
def test_mutation_blocks_build(source, change):
    raw, private = source
    result, _, votes = screening(source)
    if change == "response":
        packet.save(private / "screening.json", votes)
        with pytest.raises(ValueError, match="commitment"):
            packet.build(raw, private, "study", result["commitment"], "bad")
    else:
        target = {
            "source": raw / "item10.png",
            "sheet": next((private / "screen/blind").glob("*.jpg")),
            "key": private / "screen/key.json",
            "receipt": private / "PROTOCOL.sha256",
            "addendum": private / "COORDINATOR_ADDENDUM.md",
        }[change]
        target.write_bytes(b"changed")
        with pytest.raises(ValueError):
            study(source, result, votes)
    assert not (private / "study").exists()


def test_scope_and_frozen_receipt(source):
    raw, private = source
    with pytest.raises(ValueError, match="separate"):
        packet.build(raw, raw, "screen")
    (private / ".git").write_text("fixture")
    with pytest.raises(ValueError, match="Git"):
        packet.build(raw, private, "screen")


def test_outward_rounding_and_clockwise_rotation():
    im = Image.new("RGB", (7, 5))
    im.putpixel((1, 1), (255, 0, 0))
    # Left/top round down to (1,1), right/bottom up to (5,4).
    piece = packet.region(im, [1500, 2000, 7000, 7000], 90)
    assert piece.size == (3, 4)
    assert piece.getpixel((2, 0)) == (255, 0, 0)


def test_orientation_is_applied_before_projection_and_metadata_never_reaches_reader(tmp_path, monkeypatch):
    raw, private = tmp_path / "inputs", tmp_path / "private"
    raw.mkdir()
    prepare(private, monkeypatch)
    image = Image.new("RGB", (2000, 500), "white")
    ImageDraw.Draw(image).rectangle((0, 0, 999, 499), fill="black")
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "synthetic-source-marker"
    image.save(raw / "fixture.jpg", exif=exif)
    packet.build(raw, private, "screen")
    check_blind(private / "screen", 4)
    record, = [r for r in read(private / "screen/key.json") if not r["blank"]]
    with Image.open(private / "screen/blind" / (record["id"] + ".jpg")) as rendered:
        assert rendered.size == (400, 1600)
        assert rendered.getpixel((200, 200))[0] < 10
        assert rendered.getpixel((200, 1400))[0] > 245
    original = packet.source(raw, record)
    assert original.size == (500, 2000)
    assert packet.region(original, [0, 0, 10000, 5000], 0).size == (500, 1000)
