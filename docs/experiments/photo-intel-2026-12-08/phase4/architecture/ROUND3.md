# Archive scope and visibility

**Proposal pending owner review.** No service configuration or access policy has been deployed.

## Request and save boundaries

A trailing slash produces a path-only 307 redirect in the original community. The redirect retains the method, query and body. The initial request cannot execute the mutation. Four existing GET selectors can bind a single local field. Other scoped read bodies are rejected before rendering. Directory links, search and sitemap omit unlisted archives. Direct links can open them. Private or unknown visibility requires the archive owner or an authenticated administrator. Signing in alone gives no such access. Only synthetic or offline rows can inherit the schema default when the field is absent.

Visible photo, person, event and account targets are checked again at synchronous publication. Per-community refresh sequence numbers prevent a slower membership result from replacing a newer result. An event write refreshes its participant and photo links. The local guard cannot serialize writes from other processes. Scoped metadata saves select the authorized registry keys and omit face links. JSON saves merge selected fields into a fresh local index. Postgres persists only the columns defined in the metadata adapter. Optional metadata without a backing column, concurrent changes on the same photo and transactions spanning multiple batches require separate work.

## Visitor behavior

The full print and the person page include a contribution form. Approved stories about shared people require explicit archive attribution. A visitor can submit for review. Approval, review policy and public exposure are separate decisions. The profile and account history omit ambiguous legacy rows. Existing records remain intact.

## Review

The earlier candidate failed 62 of 150 independent checks. Its descendant with six additional restored routes failed 63, including an exact 21-route comparison. The revised ledger check requires all 21 routes to remain and rejects duplicates. The separate inventory test checks each restored method, route policy and test reference, including the six additions. Keep the owner decision and independent review open until all remaining exceptions and write paths have been assessed.

## Pending writes and browser requests

For scoped mutations, a supplied Origin must match the request scheme, host and effective port. Duplicate origins and null values fail closed. With no Origin, the gate checks Referer if present. If neither is present the request can proceed under the existing strict SameSite session cookie policy. The tests pin this setting. This depends on correct upstream host and scheme handling and does not establish safety against every same-site request.

[Proposed SQL](archive_writes.sql) conditions pending story inserts and notification updates on archive membership in the same statement. When either function is missing the corresponding operation is unavailable. There is no fallback to a direct write. The synthetic client models membership changes before execution. The tests check the call shape and missing-function behavior. No migration has run. Schema compatibility, transaction isolation, permissions, real concurrent sessions, and the complete deployment and rollback sequence remain unverified. Other writes retain their own local checks.

The prior candidate failed 31 of 123 access probes. All 123 pass locally on the revision with the revised Origin rule. The integrated offline group including both earlier probe sets passes 1,037 checks. Independent acceptance and the owner policy decision remain open.

The SQL proposal is deliberately conservative for legacy data. It requires raw member keys, canonical UUIDs, unmerged targets, a current anchor for a story and the owner for a private write. Some display aliases, redirects and private administrator reads cannot be used for these writes. The synthetic client checks the membership snapshot and duplicate story IDs. It does not prove database collation, UUID checks or concurrent link and ownership changes. Verify these distinctions with schema-shaped integration cases before activation.
