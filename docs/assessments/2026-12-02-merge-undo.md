# Undoing a mistaken identity merge

A curator can search for a person, confirm a merge, and use **Undo** to return to the same search results. In two Chromium runs, we stopped the local app after undo and started a new Python process. Both person pages showed the original ownership. The target had one anchor. The source had its own anchor and one tentative face. In the named case the curator deliberately chose the sibling's name during the merge. Reopening the pages restored both original names.

| Browser case | Observed outcome |
| --- | --- |
| Confirmed person and an unidentified scan | The original search returned HTTP 404. The repaired field issued the existing person-search request, rendered its result, and retained the search term after undo. Merge and undo both returned 200. |
| Two named people | The conflict form let the curator choose the sibling's name and kept Undo visible. Initial submission, name resolution and undo all returned 200. A fresh process rendered both separate person pages. |
| Two consecutive merges on the same person | Clicking the older Undo button returned 409 and displayed a warning. Registry bytes stayed identical. The newer button returned 200 and reversed only the newer merge. |

Three browser cases ran against generated registries in temporary directories, with local JSON persistence, staff-mode routes, and zero face images. They used the application's HTMX runtime and actual HTTP handlers. Face ownership, name restoration and audit actions were checked on disk. The permission matrix independently exercises anonymous, signed-in non-admin and admin requests. [Browser replay](../../tests/e2e/test_legacy_merge_undo_browser.py) · [Route permissions](../../tests/test_route_permissions.py)

## What the registry can restore

The old merge record captured the surviving person's name and trust state after changing them. A co-occurrence override that promoted an existing target candidate to an anchor also lost the original candidate. In the generated replay the old undo returned success, kept the sibling's name, and dropped the target's candidate.

New records capture the actual before and after values, including the exact candidate entry and its former position. Undo restores the prior name and trust state when later human review permits it and preserves unrelated later edits. If someone detaches a transferred face to a third person, the earlier merge is held for review. A button identifies its own merge event. A stale button can never unwind a later merge. Older complete records can reverse recorded face additions. A historical backfill stub, missing face deltas, or a source reassigned to a different merge cannot establish the original assignment and is held. [Registry](../../core/registry.py) · [Receipt and later-review regressions](../../tests/test_merge_undo_receipts.py)

## Original PostgreSQL baseline

The original PostgreSQL identity writers omit the merge receipt. The protected audit table receives a separate best-effort event with the source and event IDs, without the exact face changes required for undo. In an isolated adapter simulation the real batch writer produced canonical column payloads. The real loader reconstructed both people from those rows against a simulated service client. With the audit event available and with it unavailable, undo returned `no_merge_history` both on the first attempt and on retry. The source stayed merged and the target retained both anchors in each case.

A separate native replay used two generated identities, PostgreSQL 16.16, PostgREST 11.2.2 and the real Supabase adapter over loopback. It read one protected merge event after the two canonical rows were saved. Fresh loading left two anchors on the target and returned `no_merge_history` when asked to undo. Its replay and receipt are under `~/Rhodesli-Practice/December-Recognition/evidence/native-merge-reload/`.

This baseline predates the atomic receipt in the candidate. The live service has not received that change. [Canonical writers and audit events](../../app/supabase_data.py) · [Service-only audit reads](../../supabase/migrations/20261130070000_restrict_audit_and_preserve_archive_date_reviews.sql)

## PostgreSQL candidate and curator workflow

After a direct two-person merge, open the surviving person's page and choose **Review last merge**. The panel names the absorbed person. **Undo this merge** asks for confirmation and restores the recorded assignments. The action also works from the original merge toast. In skipped-face review, pressing **Z** uses the receipt of the merge that actually succeeded.

We exercised the normal staff browser against disposable PostgreSQL 16.16 and PostgREST 11.2.2 on this Mac. Each application restart used a clean data directory. The three receipts are under `~/Rhodesli-Practice/December-Recognition/evidence/native-merge-repaired/runs/`. Only generated people and face references entered these runs.

| Replay | Observed result |
| --- | --- |
| Merge followed by a forced restart | A fresh staff session found the receipt on the person page. Undo restored both original names, two confirmed assignments and one tentative assignment. Both people retained the merge and undo in their histories. |
| Two tabs and three people | After the second merge the earlier button returned 409. Every stored row, audit event and private receipt remained identical. Reversing the two merges in order restored all three people. |
| A later human rename | Four independent application processes and two forced stops exercised the ordinary person-page rename. The successful rename created one canonical event. A stale form displayed a conflict, and reopening showed the saved name. Undo preserved that newer name and restored the absorbed person and their faces. |

A stale native request initially triggered more than 12,000 automatic serialization retries before the client timed out. Deliberate stale edits now return HTTP 409 with one database rejection. Genuine serialization collisions retain PostgreSQL's retry semantics. Anonymous and signed-in viewer sessions were denied the staff read and write paths. The browser used loopback and locally supplied HTMX.

**OD-020.** Save both identity revisions, both audit events and the private undo receipt together for the direct pair operation. The migration checks the expected face entries, preserves provenance and enforces undo order. Eight injected transaction failures left the prior rows intact. The ordinary writer carries its originally read version when updating a participant. A local mirror updates committed rows under a file lock. [Transaction](../../supabase/migrations/20261202141403_atomic_identity_merge_receipts.sql) · [Native rollback and concurrent-writer regression](../../scripts/rehearsals/identity_merge/run_native.py)

Older merges lack sufficient information for a backfill. Bulk approval and the other legacy merge writers have separate persistence paths. The migration has been exercised only on an isolated compatible schema. Production migration, release and backup remain open. The local JSON mirror contains current catalog rows and ordinary history. Restoring private pending undo receipts requires the PostgreSQL receipt table.

## Replay

```sh
python -m pytest tests/e2e/test_legacy_merge_undo_browser.py tests/test_merge_undo_receipts.py -q
```

The browser test accepts a local copy of FastHTML's pinned HTMX 2.0.7 distribution through `RHODESLI_TEST_HTMX`. On this Mac it is `~/Rhodesli-Practice/December-Recognition/Discovery correction/htmx.js`. Its SHA-256 is `3a46c92f8cfde6fbd1db4852f094b304188e52c8069a4f2f7a37f49108ab1775`. With no override the test fetches only that exact library and checks the same digest. Browser request logs, the original 404, aggregate counts and the adapter simulation outcome are in `~/Rhodesli-Practice/December-Recognition/Legacy merge correction/`.
