"""Validate historical OCR geometry, rights gates and aggregate scoring without local model dependencies."""

import hashlib
import json

import pytest
from PIL import Image

from scripts.curator_ocr_area import normalize_lines
from scripts.evaluate_historical_ocr import FIXTURE, evaluate, words


def test_public_manifest_has_aligned_rights_and_archive_locators():
    manifest = json.loads(FIXTURE.read_bytes())
    assert manifest["rights_scope"] == "public_domain_us"
    assert manifest["rights_url"] == "https://www.loc.gov/rr/print/res/243_wwipos.html"
    assert len({image["sha256"] for image in manifest["assets"]}) == 5
    assert sum(len(image["regions"]) for image in manifest["assets"]) == 13
    for image in manifest["assets"]:
        assert image["item_url"].startswith("https://www.loc.gov/item/")
        assert image["source_url"].startswith("https://tile.loc.gov/storage-services/service/pnp/")
        assert image["reproduction"].startswith("LC-USZC4-")
        for region in image["regions"]:
            assert region["catalog_locator"].startswith(("Title", "Notes"))
            assert " ".join(words(region["query"])) in " ".join(words(region["catalog_reference"]))


def _fixture(root):
    path = root / "fixture.jpg"
    with Image.new("RGB", (100, 75), "white") as image:
        image.save(path)
    return {
        "schema": "rhodesli-historical-ocr-public/1", "rights_scope": "public_domain_us",
        "reference_kind": "independent_loc_catalog_selected_printed_phrases", "assets": [{
            "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "display_size": [100, 75],
            "item_url": "https://www.loc.gov/item/fixture/", "regions": [{
                "region": "sample", "bounds": [15, 20, 75, 70], "catalog_reference": "Source text.", "query": "source text",
            }],
        }],
    }


def test_scoped_ocr_compares_nonempty_and_query_recovery_and_ignores_off_region_baseline(tmp_path):
    data = _fixture(tmp_path)
    dimensions = []

    def synthetic_reader(image):
        dimensions.append(image.size)
        if image.size == (100, 75):
            lines = [{"text": "Unrelated marginal note", "box": [.01, .02, .90, .05]},
                     {"text": "Source test", "box": [.2, .41, .65, .55]}]
        elif image.size == (60, 50):
            lines = []
        else:
            lines = [{"text": "SOURCE TEXT", "box": [.2, .41, .65, .55]}]
        return {"revision": 3, "lines": lines}

    result = evaluate(data, tmp_path, synthetic_reader)
    assert dimensions == [(100, 75), (60, 50), (120, 100)]
    variants = result["variants"]
    assert variants["whole_then_filter"]["word_error_rate"] == .5
    assert not variants["whole_then_filter"]["query_hit"]
    assert variants["crop_native"]["word_edits"] == 2
    assert not variants["crop_native"]["recognized"]
    assert variants["crop_2x"]["query_hit"] == variants["crop_2x"]["exact_lexical_region"] == 1
    assert result["optional_two_reading_review"]["drafts"] == 2
    assert result["optional_two_reading_review"]["any_query_hit"] == 1
    assert "Unrelated marginal note" not in json.dumps(result)


def test_crop_locations_translate_into_original_scan_coordinates():
    readings = {"lines": [{"text": "Text", "box": [.25, .25, .75, .75]},
                          {"text": "Outside", "box": [-.2, .2, .1, .8]}]}
    assert normalize_lines(readings, (20, 30, 60, 110)) == [("Text", (30, 50, 50, 90))]


@pytest.mark.parametrize("change,match", [("rights", "public-domain"), ("digest", "checksum"),
                                           ("bounds", "outside"), ("query", "independently cataloged"),
                                           ("size", "displayed geometry")])
def test_rejects_unapproved_or_inconsistent_fixture(tmp_path, change, match):
    data = _fixture(tmp_path)
    image = data["assets"][0]
    if change == "rights":
        data["rights_scope"] = "unknown"
    elif change == "digest":
        image["sha256"] = "f" * 64
    elif change == "bounds":
        image["regions"][0]["bounds"] = [0, 10, 101, 70]
    elif change == "query":
        image["regions"][0]["query"] = "absent words"
    else:
        image["display_size"] = [100, 76]
    with pytest.raises(ValueError, match=match):
        evaluate(data, tmp_path, lambda _: {"revision": 3, "lines": []})
