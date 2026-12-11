# Archive scope and visibility

**Proposal pending owner review.** No service configuration or access policy has been deployed.

## Request and save boundaries

The archive gate dispatches the canonical spelling of a route inside the original community. A trailing slash retains the method, query and body. Four existing GET selectors can bind a single local field. Other scoped read bodies are rejected before rendering. Directory links, search and sitemap omit unlisted archives. Direct links can open them. Private or unknown visibility requires the archive owner or an authenticated administrator. Signing in alone gives no such access. Only synthetic or offline rows can inherit the schema default when the field is absent.

Visible photo, person, event and account targets are checked again at synchronous publication. Per-community refresh sequence numbers prevent a slower membership result from replacing a newer result. An event write refreshes its participant and photo links. The local guard cannot serialize writes from other processes. Scoped metadata saves select the authorized registry keys and omit face links. JSON saves merge selected fields into a fresh local index. Postgres persists only the columns defined in the metadata adapter. Optional metadata without a backing column, concurrent changes on the same photo and transactions spanning multiple batches require separate work.

## Visitor behavior

The full print and the person page include a contribution form. Approved stories about shared people require explicit archive attribution. A visitor can submit for review. Approval, review policy and public exposure are separate decisions. The profile and account history omit ambiguous legacy rows. Existing records remain intact.

## Review

The earlier candidate failed 62 of 150 independent checks. Its descendant with six additional restored routes failed 63, including an exact 21-route comparison. The revised ledger check requires all 21 routes to remain and rejects duplicates. The separate inventory test checks each restored method, route policy and test reference, including the six additions. Keep the owner decision and independent review open until all remaining exceptions and write paths have been assessed.

## Follow-up on shared records and changes during a request

**Proposal pending owner review.** A second ownership lookup bypasses the display cache when a scoped response is about to start or an edit is about to be committed. A visibility change retires older decisions. The check precedes streaming the body. It cannot recall bytes already sent, stop a transfer after streaming has started or impose a distributed transaction. Store reads and latency increase. Public chrome retains the ordinary unknown-page experience. Prefixed private and missing archives give the same denial. The canonical authority comes from site configuration.

A qualified event retains its originating archive when a shared participant is added. Notes carry both community ID and slug. Untagged older notes need review before scoped display. The public notes panel omits bylines and masks email tokens. Private media links point through app routes. A publicly reachable object store would need a separate origin policy.

Shared metadata changes are projected field by field. Identity updates compare the version, update time and merge state. Loaded photo updates compare the timestamp and affected values at the database. Initial photo registration remains a separate upsert, with the path and explicit edits only. Cross-request edits to the same field before this comparison can still conflict, and a set of multiple writes can partially succeed. Local JSON edits lock and reread the file. Backup failure after a confirmed database edit needs reconciliation.

The [photo column proposal](photo_metadata.sql) is unapplied. The real schema, index behavior, transaction isolation, credentials and cloud services have not been exercised. The local adapter refuses missing columns in the regression case. Database results must confirm pending submissions before publication. Rows with conflicting target or status fields are withheld. Access controls for personal receipts and pending stories have a separate review.

The previous candidate failed 26 of 140 additional checks. All 140 passed on the revised local application. A separate test verifies the local database fixture cannot mistake a JSON backup written after connection for a table. Keep compatibility, concurrency and positive visitor controls alongside the denial checks.
