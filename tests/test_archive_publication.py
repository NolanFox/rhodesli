"""Named-batch publication keeps approved bytes and existing catalog rows immutable."""

import hashlib
import io
import json
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from scripts.publish_archive_batch import R2PublicationStore, SupabasePublicationCatalog, build_publication, publish


def _jpeg(path, color="grey"):
    Image.new("RGB", (32, 24), color).save(path, format="JPEG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def approved_batch(tmp_path):
    job_id = "a" * 32
    community = "6cf0f714-7dc1-41af-9b14-7e453ab66a39"
    prepared_id = f"inbox_{job_id}_0_fixture"
    face_id = "inbox_123456789abc"
    bundle = tmp_path / "bundle"
    (bundle / "data").mkdir(parents=True)
    (bundle / "raw_photos").mkdir()
    original = "raw_photos/staged.jpg"
    original_digest = _jpeg(bundle / original)
    (bundle / "data/photo_index.json").write_text(
        json.dumps(
            {
                "photos": {
                    prepared_id: {"path": original, "face_ids": [face_id], "uploaded_by": "fixture-user@example.test"}
                }
            }
        )
    )
    (bundle / "receipt.json").write_text(
        json.dumps(
            {
                "job_id": job_id,
                "community_id": community,
                "batch_manifest": [{"sha256": original_digest}],
                "input_outcomes": [{"photo_id": prepared_id, "sha256": original_digest, "outcome": "prepared"}],
            }
        )
    )
    derivatives = tmp_path / "derivatives"
    derivatives.mkdir()
    approval = tmp_path / "approved.json"
    approval.write_text(
        json.dumps(
            {
                "schema": "rhodesli-publication/1",
                "job_id": job_id,
                "community_id": community,
                "community_slug": "fixture",
                "destination": {
                    "r2_endpoint": "https://fixture.example",
                    "r2_bucket": "rehearsal",
                    "supabase_url": "https://catalog.example",
                },
                "approval": {"scope": "public", "reviewed_by": "Fixture reviewer", "authority_ref": "release-fixture"},
                "photos": [
                    {
                        "prepared_photo_id": prepared_id,
                        "prepared_sha256": original_digest,
                        "public_source": "Public fixture source",
                        "public_collection": "Public fixture collection",
                        "derivative": {"file": "published.jpg", "sha256": _jpeg(derivatives / "published.jpg")},
                        "crops": [
                            {
                                "face_id": face_id,
                                "file": "region.jpg",
                                "bbox": [1, 2, 20, 23],
                                "sha256": _jpeg(derivatives / "region.jpg", "blue"),
                            }
                        ],
                    }
                ],
            }
        )
    )
    return bundle, approval


def test_plan_binds_objects_and_keeps_intake_metadata_private(approved_batch):
    publication = build_publication(*approved_batch)
    (photo,) = publication.photos
    assert photo["path"] == publication.objects[0].key
    assert "fixture-user" not in json.dumps(photo)
    assert "staged" not in photo["path"]
    assert photo["faces"] == [{"face_id": "inbox_123456789abc", "bbox": [1, 2, 20, 23]}]
    assert publication.objects[1].key == "crops/inbox_123456789abc.jpg"


@pytest.mark.parametrize("changed", ("private", "original", "derivative", "unlinked_region", "source_url"))
def test_plan_rejects_unapproved_media(approved_batch, changed):
    bundle, approval_path = approved_batch
    if changed == "private":
        receipt_path = bundle / "receipt.json"
        receipt = json.loads(receipt_path.read_text())
        receipt["batch_manifest"][0]["asset_ref"] = "private-fixture"
        receipt_path.write_text(json.dumps(receipt))
    elif changed == "original":
        _jpeg(bundle / "raw_photos/staged.jpg", "yellow")
    elif changed == "derivative":
        _jpeg(approval_path.parent / "derivatives/published.jpg", "red")
    elif changed == "unlinked_region":
        approval = json.loads(approval_path.read_text())
        approval["photos"][0]["crops"][0]["face_id"] = "inbox_abc456789abc"
        approval_path.write_text(json.dumps(approval))
    elif changed == "source_url":
        approval = json.loads(approval_path.read_text())
        approval["photos"][0]["public_source_url"] = "file:///local-note"
        approval_path.write_text(json.dumps(approval))

    with pytest.raises(ValueError):
        build_publication(bundle, approval_path)


class FixtureStore:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch):
        assert Bucket == "rehearsal"
        assert IfNoneMatch == "*"
        if Key in self.objects:
            raise ClientError({"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
        self.objects[Key] = (Body, ContentType)

    def get_object(self, Bucket, Key):
        assert Bucket == "rehearsal"
        content, content_type = self.objects[Key]
        return {"Body": io.BytesIO(content), "ContentType": content_type}


class FixtureCatalog:
    def __init__(self, storage, publication):
        self.calls = []
        self.storage = storage
        self.publication = publication

    def rpc(self, name, arguments):
        assert name == "publish_archive_batch"
        return SimpleNamespace(execute=lambda: self._apply(arguments))

    def _apply(self, arguments):
        photos = arguments["p_photos"]
        if photos:
            assert set(self.storage.objects) == {obj.key for obj in self.publication.objects}
        self.calls.append((arguments["p_verify_only"], len(photos)))
        return SimpleNamespace(data=len(photos))


def test_publish_reuses_verified_objects_and_checks_catalog_after_commit(approved_batch):
    publication = build_publication(*approved_batch)
    storage = FixtureStore()
    database = FixtureCatalog(storage, publication)
    catalog = SupabasePublicationCatalog(database)
    store = R2PublicationStore(storage, "rehearsal")

    first = publish(publication, store, catalog)
    second = publish(publication, store, catalog)
    assert first["photo_ids"] == second["photo_ids"]
    assert first["objects"] == second["objects"]
    assert database.calls == [(True, 0), (False, 1), (True, 1)] * 2

    key = publication.objects[1].key
    storage.objects[key] = (b"different", "image/jpeg")
    with pytest.raises(ValueError, match="Stored bytes differ"):
        publish(publication, store, catalog)
    assert storage.objects[key][0] == b"different"
    assert database.calls[-1] == (True, 0)


def test_publish_denies_target_before_writing_objects(approved_batch):
    publication = build_publication(*approved_batch)
    storage = FixtureStore()

    def blocked(_):
        raise ValueError("Private destination")

    with pytest.raises(ValueError, match="Private destination"):
        publish(publication, R2PublicationStore(storage, "rehearsal"), SimpleNamespace(check_community=blocked))
    assert not storage.objects
