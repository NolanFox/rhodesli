# Archive scope and visibility

**Proposal pending owner review.** No service configuration or access policy has been deployed.

## Request and save boundaries

A noncanonical trailing slash on a scoped mutation produces a path-only 307 redirect in the original community. The redirect retains the method, query and body. The initial request cannot execute the mutation. Four existing GET selectors can bind a single local field. Other scoped read bodies are rejected before rendering. Directory links, search and sitemap omit unlisted archives. Direct links can open them. Private or unknown visibility requires the archive owner or an authenticated administrator. Signing in alone gives no such access. Only synthetic or offline rows can inherit the schema default when the field is absent.

Visible photo, person, event and account targets are checked again at synchronous publication. Per-community refresh sequence numbers prevent a slower membership result from replacing a newer result. An event write refreshes its participant and photo links. The local guard cannot serialize writes from other processes. Scoped metadata saves select the authorized registry keys and omit face links. JSON saves merge selected fields into a fresh local index. Postgres persists only the columns defined in the metadata adapter. Optional metadata without a backing column, concurrent changes on the same photo and transactions spanning multiple batches require separate work.

## Visitor behavior

The full print and the person page include a contribution form. Approved stories about shared people require explicit archive attribution. A visitor can submit for review. Approval, review policy and public exposure are separate decisions. The profile and account history omit ambiguous legacy rows. Existing records remain intact.

## Review

The earlier candidate failed 62 of 150 independent checks. Its descendant with six additional restored routes failed 63, including an exact 21-route comparison. The revised ledger check requires all 21 routes to remain and rejects duplicates. The separate inventory test checks each restored method, route policy and test reference, including the six additions. Keep the owner decision and independent review open until all remaining exceptions and write paths have been assessed.

## Pending writes and browser requests

For scoped mutations, a supplied Origin must match the request scheme, host and effective port. Duplicate origins and null values fail closed. With no Origin, the gate checks Referer if present. If neither is present the request can proceed under the existing strict SameSite session cookie policy. The tests pin this setting. This depends on correct upstream host and scheme handling and does not establish safety against every same-site request.

[Proposed SQL](archive_writes.sql) conditions new person and photo story inserts and personal notification updates on archive membership in the same statement. When either function is missing the corresponding operation is unavailable. The connected story handlers in both storage modes refuse to fall back to an unguarded upsert. This guarantee applies to initial scoped story intake. Other annotation types and later moderation have different persistence paths. The synthetic client models membership changes before execution. The tests check the call shape and missing-function behavior. No migration has run. Schema compatibility, transaction isolation, permissions, real concurrent sessions, and the complete deployment and rollback sequence remain unverified. Other writes retain their own local checks.

The prior candidate failed 31 of 123 access probes. All 123 pass locally on the revision with the revised Origin rule. The integrated offline group including both earlier probe sets passes 1,037 checks. Independent acceptance and the owner policy decision remain open.

The SQL proposal is deliberately conservative for legacy data. It requires raw member keys, canonical UUIDs, unmerged targets, a current anchor for a person story, stored photo records for a photo story and the owner for a private write. Some display aliases, redirects and private administrator reads cannot be used for these writes. The synthetic client checks the membership snapshot and duplicate story IDs. It does not prove database collation, UUID checks or concurrent link and ownership changes. Verify these distinctions with schema-shaped integration cases before activation.

## Follow-up on shared records and changes during a request

**Proposal pending owner review.** A second ownership lookup bypasses the display cache when a scoped response is about to start or an edit is about to be committed. A visibility change retires older decisions. The check precedes streaming the body. It cannot recall bytes already sent, stop a transfer after streaming has started or impose a distributed transaction. Store reads and latency increase. Public chrome retains the ordinary unknown-page experience. Prefixed private and missing archives give the same denial. The canonical authority comes from site configuration.

A qualified event retains its originating archive when a shared participant is added. Notes carry both community ID and slug. Untagged older notes need review before scoped display. The public notes panel omits bylines and masks email tokens. Private media links point through app routes. A publicly reachable object store would need a separate origin policy.

Shared metadata changes are projected field by field. Identity updates compare the version, update time and merge state. Loaded photo updates compare the timestamp and affected values at the database. Initial photo registration remains a separate upsert, with the path and explicit edits only. Cross-request edits to the same field before this comparison can still conflict, and a set of multiple writes can partially succeed. Local JSON edits lock and reread the file. Backup failure after a confirmed database edit needs reconciliation.

The [photo column proposal](photo_metadata.sql) is unapplied. The real schema, index behavior, transaction isolation, credentials and cloud services have not been exercised. The local adapter refuses missing columns in the regression case. Database results must confirm pending submissions before publication. Rows with conflicting target or status fields are withheld. Access controls for personal receipts and pending stories have a separate review.

The previous candidate failed 26 of 140 additional checks. All 140 passed on the revised local application. A separate test verifies the local database fixture cannot mistake a JSON backup written after connection for a table. Keep compatibility, concurrency and positive visitor controls alongside the denial checks.


## Sign-in and review continuity

The second access review found 17 failures in 115 additional checks. The revised handlers keep a stashed draft until a verified insert. Both sign-in callbacks check the original archive with the authenticated viewer. A private-archive denial can be retried if access returns. The draft has a stable key on retry. An ambiguous commit can still require manual reconciliation if the server saved the story and the response was lost.

The adapter rejects contradictory status evidence. Older records with no archive columns can supply the status from a nonempty table column when the nested status is absent. Contributor history skips unsupported or missing states. A single Referer URL may include commas in its query.

The in-memory writer checks exercise the real generic, guest, direct, sign-in, moderation and rollback paths. Fault injection covers dropped saves and unreachable calls. A successful synthetic result does not verify database permissions, isolation or the proposed SQL in production.
