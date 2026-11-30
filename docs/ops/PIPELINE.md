# Archive upload processing

The controlled-archive recovery workflow preserves staged originals. The former bulk command now inventories batches only. See the [recovery baseline and release checks](../session_context/controlled-archive-recovery-2026-11-30.md).

## Review a named batch

```sh
python scripts/download_staged.py --dry-run
python scripts/download_staged.py --job-id JOB_ID --dest PRIVATE_DOWNLOAD_ROOT
python -m scripts.prepare_staged_upload PRIVATE_DOWNLOAD_ROOT/JOB_ID PRIVATE_REVIEW_ROOT/BUNDLE --execute
```

Open the bundle's `review.html` and inspect its provenance and duplicate disposition in `receipt.json`. Retain originals while checking storage and Postgres publication in the authorized rehearsal environment. A staged or prepared job is still awaiting publication. Mark only the selected job processed after independently verifying its publication receipt.

For a pre-manifest batch, keep the downloaded directory intact. A separate approval with `schema` set to `rhodesli-legacy-intake/1` and `scope` set to `public-archive-review` must bind `job_id`, `batch_dir`, `community_id`, `sidecar_sha256`, `reviewed_by`, `authority_ref` and the exact `files` list of filenames and SHA-256 values. Keep these records in the review workspace. Apply the same rights and provenance review as for new intake before considering publication.

```sh
python -m scripts.prepare_staged_upload LEGACY_APPROVAL.json PRIVATE_REVIEW_ROOT/BUNDLE --approved-legacy --execute
```

The legacy path verifies the whole pinned batch and builds a new review bundle. The original directory and sidecar stay available for reconciliation. The later public release manifest remains required for publication.

## Access and storage

The download command uses the existing `RHODESLI_SYNC_TOKEN`. Offline preparation uses local InsightFace model files. It does not require an R2 write key or a remote ML service. Use an approved restricted directory with enough free space for the compressed originals and expanded image bytes.

A 401 at download means the operator token was not accepted. A 507 at hosted intake means the staging volume lacks space for the batch plus its operating reserve. Preserve staged originals and review backup coverage before reclaiming space.

The legacy sync clear and repair routes return 410 after authentication. Named-batch downloads remain available for inventory and recovery.

## Publish a reviewed public batch

Use a separate release manifest with `schema` set to `rhodesli-publication/1`. Pin the hosted `job_id`, community UUID and slug, and the exact destination R2 endpoint, bucket and Supabase URL. Record the public release decision in `approval.scope`, `approval.reviewed_by` and `approval.authority_ref`. The `photos` list selects the prepared photo IDs and source SHA-256 values to release. Each selected item supplies `public_source`, `public_collection`, an optional `public_source_url`, and a `derivative` entry with a relative `file` and `sha256`.

Put reviewed JPEGs without embedded metadata in the `derivatives` sibling directory. Optional `crops` list `face_id`, `file`, and `sha256` for each approved region. A crop may include an approved `bbox` in the published photograph’s coordinates. A local-only private intake receipt cannot be published through this workflow. Use the synthetic fixture in `tests/test_archive_publication.py` for the full manifest shape.

```sh
python -m scripts.publish_archive_batch BATCH_BUNDLE RELEASE.json
python -m scripts.publish_archive_batch BATCH_BUNDLE RELEASE.json --execute --receipt OWNER_ONLY_RECEIPT.json
```

The first command verifies the local inputs. Execution requires a release-authorized destination and explicit `RHODESLI_PUBLICATION_*` configuration. It verifies that the catalog confirms a public destination, creates immutable media objects, reads them back, and commits the photo, region, and community rows in one transaction. Identical retries reuse the stored media. A conflicting destination object or catalog row stops the batch. Approved objects may remain after a rollback of the catalog transaction.

Use a fresh application process or invalidate its existing archive caches in the approved environment. Open the normal photo routes and decode the newly published photo, its approved crops and an existing archive control. Then attach the script's publication receipt to the selected job in Pending Uploads. Rhodesli reads the committed catalog rows again and marks a checksummed batch processed only when the receipt covers the whole batch. A partial batch remains staged. Preserve the originals and keep the live maintenance switch in place until the release checks are complete.

## Recovery rehearsal

Inventory the available backups and verify their source, date, and hashes in a separate workspace. Exercise restoration into an authorized reversible environment. Compare the restored Postgres rows, object bytes, and normal archive views before using a backup for a production change. A volume JSON copy does not establish that the live catalog or R2 originals can be restored.
