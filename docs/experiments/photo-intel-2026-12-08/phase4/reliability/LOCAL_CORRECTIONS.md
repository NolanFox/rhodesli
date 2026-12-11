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

This is a corruption check. A writer able to replace both data and manifest can defeat it. An interrupted same-day overwrite can invalidate a snapshot. Staging needs room for a complete copy. Replacements are atomic per file only. A late filesystem error can leave a partially published set and is reported as such. The five startup inputs are not a full database backup.

## Date provenance

The previous single and batch writers each preserved 2/6 cases. Starting each path from an empty synthetic store now preserves 6/6, including a literal range, an unknown date, a model estimate, a legacy device timestamp, a documented date with a separate scan clock and a human date conflicting with an estimate. The separate fixture tests also vary write order.

The existing per-photo JSON document in `date_labels.data` holds the registry fields under `_photo_date`. Estimate readers strip that reserved key and omit rows with no estimate content. Label replacement preserves the stored fields and cannot insert new registry values. Registry loading restores only explicit permitted fields. Paginated reads advance by the actual count and reject repeated IDs. No backfill is included.

This adds a date read during registry loading. Consumers that bypass these helpers may overcount labels or overwrite fields. The photo and date writes are separate, and concurrent read-modify-write operations can lose updates. Production schema, permissions, live round trips, restore capacity and multi-writer behavior remain unverified. The disposable database run was blocked before startup.

## Reproduce locally

Use the offline command in [the original report](LOCAL_RESULTS.md) to run `local_probe.py`. The corrected backup, restore and date test modules passed 92 cases. An isolated in-memory substitution of the old unverified copy behavior made each of the truncation, altered-byte and missing-manifest controls fail.

The final default-environment run (`env -u DATA_SOURCE`) passed 208 focused checks. The ordered query shares the original mock transport, so injected errors still reach the loader. A missing or non-list result blocks upserts, a repeated identifier stops pagination, and a 10,000-page limit catches a server returning endlessly distinct pages. Reaching the limit raises a read failure. The fast suite passed 4,852 with five known upload failures, 17 skips and one expected failure. The ML suite passed 784 with two skips. The offline full application run stopped while starting the browser test server.
