---
name: controlled-archive-recovery
description: Verifies Rhodesli upload recovery, archive isolation, and reversible photo review. Use when changing upload intake, storage, archive access, or a photo-evidence handoff.
---

# Controlled archive recovery

Read `docs/architecture/PERMISSIONS.md` and `docs/session_context/controlled-archive-recovery-2026-11-30.md` for the current release boundary. Use `route-safety-audit` for route changes.

1. Compare production deployment metadata, read-only public smoke results, and Postgres/volume counts. Report each source with its date and scope. A successful status endpoint alone does not demonstrate photo availability or healthy data parity.
2. Exercise unauthenticated, signed-in viewer, and signed-in administrator requests against every upload entry point. Test prefixed routes, cross-origin requests, and a hosted instance with missing auth configuration. Denied requests should leave the intake directory, queue, and storage untouched.
3. With a synthetic fixture, select a file in the browser, stage it, follow it to Pending Uploads, reload, and verify the decoded image. Include a failed decode, an identical retry, and a duplicate filename across imports. Save screenshots outside Git.
4. Download one job by ID with the sync token. Verify its SHA-256 manifest. Prepare it outside the application checkout using the offline worker. Review the source record, decoded originals and crops, and `receipt.json`. Use the append-only review tool for documentary evidence and human labels.
5. Rehearse the named publisher with approved synthetic derivatives, a private-target denial, a partial media write, a catalog rollback and an identical retry. Verify decoded destination objects, committed photo, region and community rows, and fresh browser reads for the new and existing photos. Repeat against provider storage only in an authorized environment. Preserve the staged originals and record browser evidence alongside the publication receipt.
6. Keep access verification separate from collection URLs. A restricted page does not protect a publicly served original, crop, shared index, export, or cache. Use an isolated private workspace until those boundaries are demonstrated.
7. Report benchmark label provenance and denominators before quality rates. Confirmed identities can still contain unreviewed candidates. Use aggregate-only output and keep individual diagnostics outside Git.
