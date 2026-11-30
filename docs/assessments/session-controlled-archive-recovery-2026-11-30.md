# Controlled archive recovery assessment

The recovery candidate is based on live web deployment `7c466f18` and incorporates the public kickoff. Production remained read-only during verification.

| Priority | Candidate result | Remaining release evidence |
|---|---|---|
| Controlled contributions | Pre-parser administrator enforcement, CSRF checks and account-only signup. Historical pending records are retained. The live inspection found no write policies for ordinary Data API roles on ten relevant tables. | Production still serves the old application head. The application closure must be confirmed after a release. |
| Upload | Authorized browser intake, real staged bytes, exact download, offline preparation and preview. A fresh fixture catalog served the new and preexisting photo artifacts through their normal routes. The receipt writer matches the inspected production schema and preserves a retry or failed registration. The live read-only inventory found 350 staged batches with no Postgres queue rows. | Reconcile and back up the staged backlog. Rehearse named-batch publication to R2 and Postgres in an authorized reversible environment before changing the production pause. |
| UX | Public browse routes simplified. Upload and Pending Uploads were independently rendered at 375, 390, 768, 1024 and 1280 px. Browser tests exercise validation, retained selection, and decoding after refresh. | Confirm the new UI after deployment. |
| Corpus and ML | Live public Rhodes has 305 scoped catalog rows and 59 photos with a confirmed registry anchor. Aggregate catalog coverage, legacy benchmark diagnosis, provenance-gated reporting and crop checks are recorded. A synthetic original ran through the local detector. | A human-verified holdout and rights-cleared corpus export are needed before assessing detection recall or recognition quality on a release benchmark. |
| Private review | The approved-manifest mode keeps originals local, tracks exact duplicates, and records reversible decisions with stable references. | The private inventory handoff was checked. The proposed regions still require documentary or human confirmation and review scope before the pilot. |
| Integration | Defined the vault/asset ID mapping and the existing manifest-and-receipt export boundary. Coordinated the photo request with the research and storytelling leads. | A real approved asset has not been exchanged. Shared hosting is unsuitable for a private archive pilot. |

An independent architectural review traced public routes, caches and media, then inspected the candidate. Its findings led to local-only detection, forced hosted staging, retirement of bulk publication, protection of comparison endpoints that persist records, and explicit duplicate outcomes. Independent UI review addressed mobile menu, action clipping, and tap targets. The session auto-fix reconciled legacy role tests, rejection and restart behavior, and the production queue schema. A local PostgreSQL rehearsal confirmed the grant migration can be reapplied, keeps existing rows, denies anonymous and ordinary-account reads, and preserves scoped service-role receipt retries.

The prior upload UI and broad photo counts hid several different failure points. A browser preview establishes that staged bytes are intact. The pipeline still needs its own publication evidence from object storage, a fresh catalog lookup, and a rendered photo. Captured screenshots and sample outputs stay outside the public repository. No new family claims were made.

## Branch checkpoint, 06:28 UTC

- Fast app suite passed 4,682 tests, with 16 skips and one expected failure. The staging and discovery regression selection passed 121 tests after the last code changes. Seven targeted Chromium checks covered desktop and mobile staging, gallery navigation, and date correction.
- ML passed 723 tests with two skips. The embedded PostgreSQL rehearsal and the local CPU detector rehearsal passed separately.
- The expanded app run had 6,148 passes, 30 skips, one expected failure, and seven source-inspection failures after a file changed during the run. All 36 tests in the affected modules passed on the fixed snapshot. A fresh run of the expanded suite is required for the release receipt.
- The branch checkpoint is for review. Production intake stays paused pending the named-batch Postgres and object-storage publication rehearsal, restore verification, and release approval.

## Retention checkpoint, 06:44 UTC

- Adopted public kickoff PR #14 at `1f59b69`, including the owner’s mandatory campaign stop review. The next unblocked task is a reversible, named-batch publication rehearsal with verified destination media and canonical Postgres membership.
- Retired the legacy sync clear and direct repair-to-public-storage routes. The regression selection verified file retention and token enforcement, 91 passed.
- App checks passed in separate runs. The 6,112 non-browser tests passed with 17 skips and one expected failure after the retention changes. The Chromium group passed 44 tests with 12 skips. The ML suite passed 723 tests with two skips. Isolation resolved the earlier combined run’s Chromium shutdown timeouts.
- Production remains read-only in this session. Reconciliation and backup of the 350 staged batches and approval for real provider writes remain outstanding.

## Publication checkpoint, 06:59 UTC

- Added a dry-run-first publisher for one public-release-approved batch. Separate approval binds the staged originals, exact derivative and crop digests, public metadata, and destination. The service-only catalog function commits photo, region and membership together. Canonical region boxes now render without adding embeddings or assigning identities.
- Disposable PostgreSQL and a local object-store fixture exercised private-target denial, an interrupted object write, catalog rollback on a region collision, and an identical retry. Fresh Chromium reads decoded the new photo, its approved crop, and a preexisting photo. No provider was written.
- App tests passed 6,120 with 18 skips and one expected failure. Chromium passed 44 with 12 skips. ML passed 723 with two skips. The provider rehearsal and backup still gate production release. The next unblocked application fix is durable date review and reviewer-only audit access.

## Date review checkpoint, 07:10 UTC

- An authenticated administrator's date decision now appends to a service-only Postgres ledger and takes precedence over later proposals in the photo, search and timeline views. The change retains historical audit rows and requires the ledger and audit grant migration before deployment.
- A disposable PostgreSQL database denied client-role audit reads, rejected stale and unrelated review submissions, and preserved an accepted date after updating the model proposal and restarting. The Chromium correction test confirmed that the verified state remains visible after refresh.
- App tests passed 6,125 with 17 skips and one expected failure. Chromium passed 44 with 12 skips. ML passed 723 with two skips. The next unblocked task is a checksummed, one-batch recovery path for approved pre-manifest uploads. The oldest and newest sampled production sidecars have no checksums; we recorded their structure only.

## Legacy custody and completion checkpoint, 07:21 UTC

- Added approved pre-manifest recovery and SHA-pinned aggregate detection and crop evaluation. Synthetic tests cover custody preservation, stale bytes, one-to-one overlap matching, coverage denominators and crop decodability. Historical holdout inputs still need human review and use authorization.
- The admin queue checks the complete publication receipt against the staged manifest and canonical catalog. The local end-to-end rehearsal covered interrupted storage, catalog rollback, retry, Chromium decoding after refresh and marking the exact batch processed. Stage files remained available.
- App passed 6,127 with 18 skips and one expected failure. Chromium passed 44 with 12 skips. ML passed 723 with two skips. The connected deployment inventory exposed no nonproduction provider target. An authorized provider rehearsal, backup and restore evidence, and review of the retained legacy backlog still gate changing the live upload switch.
