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

## Hosted restart remains blocked

The production PostgreSQL identity writers omit the merge receipt. The protected audit table receives a separate best-effort event with the source and event IDs, without the exact face changes required for undo. In an isolated adapter simulation the real batch writer produced canonical column payloads. The real loader reconstructed both people from those rows against a simulated service client. With the audit event available and with it unavailable, undo returned `no_merge_history` both on the first attempt and on retry. The source stayed merged and the target retained both anchors in each case.

A separate native replay used two generated identities, PostgreSQL 16.16, PostgREST 11.2.2 and the real Supabase adapter over loopback. It read one protected merge event after the two canonical rows were saved. Fresh loading left two anchors on the target and returned `no_merge_history` when asked to undo. Its replay and receipt are under `~/Rhodesli-Practice/December-Recognition/evidence/native-merge-reload/`.

A hosted release needs a protected receipt committed with the identity changes and a tested hosted-equivalent restoration path. The browser proof covers the local JSON backend. This checkpoint measures the existing hosted adapter before any candidate persistence change. [Canonical writers and audit events](../../app/supabase_data.py) · [Service-only audit reads](../../supabase/migrations/20261130070000_restrict_audit_and_preserve_archive_date_reviews.sql)

## Replay

```sh
python -m pytest tests/e2e/test_legacy_merge_undo_browser.py tests/test_merge_undo_receipts.py -q
```

The browser test accepts a local copy of FastHTML's pinned HTMX 2.0.7 distribution through `RHODESLI_TEST_HTMX`. On this Mac it is `~/Rhodesli-Practice/December-Recognition/Discovery correction/htmx.js`. Its SHA-256 is `3a46c92f8cfde6fbd1db4852f094b304188e52c8069a4f2f7a37f49108ab1775`. With no override the test fetches only that exact library and checks the same digest. Browser request logs, the original 404, aggregate counts and the adapter simulation outcome are in `~/Rhodesli-Practice/December-Recognition/Legacy merge correction/`.
