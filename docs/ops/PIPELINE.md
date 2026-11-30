# Archive upload processing

The controlled-archive recovery workflow preserves staged originals. The former bulk command now inventories batches only. See the [recovery baseline and release checks](../session_context/controlled-archive-recovery-2026-11-30.md).

## Review a named batch

```sh
python scripts/download_staged.py --dry-run
python scripts/download_staged.py --job-id JOB_ID --dest PRIVATE_DOWNLOAD_ROOT
python -m scripts.prepare_staged_upload PRIVATE_DOWNLOAD_ROOT/JOB_ID PRIVATE_REVIEW_ROOT/BUNDLE --execute
```

Open the bundle's `review.html` and inspect its provenance and duplicate disposition in `receipt.json`. Retain originals while checking storage and Postgres publication in the authorized rehearsal environment. A staged or prepared job is still awaiting publication. Mark only the selected job processed after independently verifying its publication receipt.

## Access and storage

The download command uses the existing `RHODESLI_SYNC_TOKEN`. Offline preparation uses local InsightFace model files. It does not require an R2 write key or a remote ML service. Use an approved restricted directory with enough free space for the compressed originals and expanded image bytes.

A 401 at download means the operator token was not accepted. A 507 at hosted intake means the staging volume lacks space for the batch plus its operating reserve. Preserve staged originals and review backup coverage before reclaiming space.

The legacy sync clear and repair routes return 410 after authentication. Named-batch downloads remain available for inventory and recovery.

## Recovery rehearsal

Inventory the available backups and verify their source, date, and hashes in a separate workspace. Exercise restoration into an authorized reversible environment. Compare the restored Postgres rows, object bytes, and normal archive views before using a backup for a production change. A volume JSON copy does not establish that the live catalog or R2 originals can be restored.
