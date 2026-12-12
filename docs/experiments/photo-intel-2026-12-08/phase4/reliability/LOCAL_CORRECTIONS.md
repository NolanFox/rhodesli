# Local restore and date corrections

**Proposal pending review. Keep uploads paused.** These tests use synthetic files, an in-memory object transport, and a local projection of the application writers and readers. There has been no production measurement, deployment or database migration.

## Restore

The [earlier probe](LOCAL_RESULTS.md) counted a truncated object as restored. Each startup backup object now carries the same small manifest. It names the date, expected members, byte lengths and SHA-256 digests. Restore stages files beside the destination and checks the whole set before replacing any member.

| Probe | Reported verified | Equal to input | Previous files preserved |
|---|---:|---:|---:|
| Intact | 5 | 5/5 | 0/5 |
| Truncated | 0 | 0/5 | 5/5 |
| Altered, same size | 0 | 0/5 | 5/5 |
| Missing member | 0 | 0/5 | 5/5 |
| No manifest | 0 | 0/5 | 5/5 |

A pre-manifest snapshot is refused by default. Only the explicit operator option `--allow-unverified` permits recovery of a set with no metadata. The CLI warns before replacement and separates verified from unverified counts in its report. Mixed snapshots, malformed manifests and unsafe paths still fail. No legacy override can establish completeness. Recover to a fresh directory and inspect the result before using it.

This is a corruption check. A writer able to replace both data and manifest can defeat it. The earlier daily writer could leave a mixed snapshot. The proposed startup writer uses unique UTC generations under `volume-backups/`, requires all five inputs, and verifies the remote listing, bytes and manifest before considering expiry. It plans all deletions before pruning. It can leave incomplete new generations after an interruption. Retention can partially fail. The separate `scripts/backup_to_r2.py` writer is unverified and uses `backups/` daily keys. The restore reader retains daily-key compatibility. The new layout needs operator approval and storage-policy review.

Restore rejects empty input and invalid JSON, without validating every schema or decoding binary files. It requires enough room for a complete staged set. Stop other volume users throughout recovery. Per-file replacements can briefly expose a mixed set. An exception or interrupt starts rollback using hard links to the originals. After an interrupted process, keep the journal and run `python scripts/restore_from_r2.py --recover --data-dir DIRECTORY` locally before resuming readers. Recovery refuses to overwrite conflicting edits. Inspect the result and any unverified-restore receipts in the sibling receipt directory. These tests simulate interruption on a local POSIX filesystem. They do not establish power-loss safety or completeness of a database backup.

## Date provenance

The previous single and batch writers each preserved 2/6 cases. Starting each path from an empty synthetic store now preserves 6/6, including a literal range, an unknown date, a model estimate, a legacy device timestamp, a documented date with a separate scan clock and a human date conflicting with an estimate. The separate fixture tests also vary write order.

The existing per-photo JSON document in `date_labels.data` holds the registry fields under `_photo_date`. Estimate readers strip that reserved key and omit rows with no estimate content. Label replacement preserves the stored fields and cannot insert new registry values. Registry loading restores only explicit permitted fields. Ordered pagination resumes after the last unique key and rejects repeated IDs. Page boundaries do not provide a transaction snapshot. No backfill is included.

Registry reads keep authoritative photos, explicit photo date columns and face links during a date-label outage. They discard partial optional results and retry on registry refresh. A save checks every needed date document before writing photos. Errors propagate to the caller and clear local caches. A failed later batch may require an idempotent retry with freshly loaded data.

Conditional merges filter by `photo_id` and `updated_at`, retrying after a conflict. Inserts ignore duplicates and require a returned row or an observed conflict followed by a conditional update. External writers that omit the version change can still lose updates. A stale capture edit made before the initial read cannot be identified from its value alone. The separate photo, date and face operations are not one transaction. Production schema, permissions, live round trips, restore capacity and multi-writer behavior remain unverified. The disposable database run was blocked before startup.

## Reproduce locally

Use the offline command in [the original report](LOCAL_RESULTS.md) to run `local_probe.py`. The corrected backup, restore and date test modules passed 92 cases. An isolated in-memory substitution of the old unverified copy behavior made each of the truncation, altered-byte and missing-manifest controls fail.

The earlier default-environment run (`env -u DATA_SOURCE`) passed 208 focused checks. The ordered query shares the original mock transport, so injected errors still reach the loader. A missing or non-list result blocks upserts, a repeated identifier stops pagination, and a 10,000-page limit catches a server returning endlessly distinct pages. Reaching the limit raises a read failure. The fast suite passed 4,852 with five known upload failures, 17 skips and one expected failure. The ML suite passed 784 with two skips. The offline full application run stopped while starting the browser test server.


The revised recovery and date tests passed 298 focused cases. These include an ignored insert, an interleaved newer capture during each estimate write path, an unavailable second batch before any photo publication, a successful retry and explicit month precision in the photo projection. The table above was reproduced with the journaled reader.

## Third review candidate

The second independent test set exposed 19 failures in 82 checks. The revised candidate passes 81 of those checks and 568 of 569 across the local recovery and date regression run. The fast suite passed 5,151 with the same five upload-page failures, 17 skips and one expected failure. The synthetic round trip still preserved 6/6 dates in each writer and five identical files in the intact restore. Truncation, changed bytes, missing metadata and the old unverified format each left all five destinations intact.

**Single known red in the focused run** is `test_matching_manifest_preserves_good_set[altered-valid]`. The test replaces one valid filename with another and rewrites the manifest consistently. The accompanying numeric array contains no filename. A self-consistent set alone cannot establish which name was original. On a verified backup the writer emits a generation and a SHA-256 digest of its manifest. Retain that pair independently and pass the digest to restore via `--manifest-sha256` with the exact generation. A separate regression verifies that this rejects even a consistent rewrite. This check depends on the provenance of the retained digest. It cannot authenticate historical backups retroactively.

The startup writer now requires a complete set of five, checks the object inventory and reads it back. The restore checks structured fields and array framing before publication. The validator inspects the supported object-array instructions without loading the pickled objects. Older legitimate layouts outside that subset may be refused. The separate legacy daily uploader has no equivalent guarantee. This work does not measure live volume usage or authorize uploads. The last recorded value in the [baseline](LOCAL_RESULTS.md) was 495.7 of 500 MB, leaving about 4.3 MB at that reading.

Registry saves compare capture values to the loaded projection and submit deliberate edits, preserving later unrelated updates. Optional date read failures trigger a retry on the next load. Explicit edits still depend on the version maintained by other writers. A stale legacy JSON copy can differ from the database, and there is no transaction across the three tables. Real database behavior, object storage and available space remain unverified.

## Fourth review candidate

Local review only. The third candidate failed 24 of 107 third-review checks. After the changes, all 107 passed. The pooled second and third review checks passed 188 of 189. The broader run passed 841 of 842. The same internally consistent filename rewrite remains unresolved without a separately trusted digest.

* The writer and restorer check required registry fields before publishing a set. Verification emits a digest before retention runs. Retention protects in-flight generations within a process, bounds the cutoff against observed storage time, and skips uncertain ages on service listings. A bare key-and-size transport still uses calendar age, with only process-local protection against conflicting writer clocks. Do not rely on that transport for multi-process expiry.
* Capture value and source, device time and tag, and the estimate are independent edits. The writer checks affected pairs against their loaded values on each retry. Batch model changes to reviewed dates become separate proposals. The returned projection comes from the acknowledged row.
* Concurrent cold readers share the pending load. Invalidating the cache detaches unfinished reads. Malformed optional documents remain eligible for retry. A date scan needs two consecutive equal traversals in at most three attempts. Continued churn returns unavailable. Identical scans cannot guarantee transaction isolation.

Direct imports have only their preflight read as a baseline. Even with guarded per-row updates, a late failure may follow successful writes to other rows. Reload before retrying. The local backup may still reflect an older projection.

Synthetic replay preserved 6/6 cases for each writer. The intact restore matched 5/5 files. Truncation, alteration, a missing member and an unverified legacy set left 5/5 destinations untouched in each case. The fast run passed 5,297 with five known upload-page failures, 17 skips and one expected failure. The ML run passed 784 with two skips. The full application run stopped at offline Chromium server setup. Uploads remain paused.
