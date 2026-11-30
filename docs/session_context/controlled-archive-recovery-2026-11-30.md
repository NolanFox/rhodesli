# Controlled archive recovery

## Production baseline, 2026-11-30 UTC

- Railway shows `7c466f18` active for the web service with one running replica. The preceding web deployment at `7421f313` failed; the next commit constrained Sentry below 3. The separate ML service was sleeping.
- Eleven public smoke checks passed. `GET /upload` returned 503 with the maintenance message. `/health` reported upload processing disabled, 1,127 Postgres photo rows, 980 volume JSON photos, and 147 rows of drift. The volume reported 65 MB free of 433 MB. The `supabase: skipped` field reflects the optional health probe and is separate from the parity response.
- `/api/sync/status` reported 1,824 active identities, 143 confirmed identities, and 980 JSON photos. These are global service counters rather than a rights-cleared inventory of the Rhodes collection.
- The connector surfaced an inactive project. The locally configured active endpoint returned 1,127 photo rows, matching health. The [read-only Supabase management query](https://supabase.com/docs/reference/api/v1-read-only-query) showed RLS enabled and zero anonymous or authenticated write policies on the ten inspected archive and storage tables. The two database roles retain underlying DML grants, so RLS provides the effective restriction. A legacy policy allows public reads of the empty pending-upload table. The candidate includes a transaction to revoke those reads before saving receipt metadata. No writes were attempted. Google sign-in is enabled.
- R2 bucket HEAD returned 200 with existing credentials, and a bounded read listed two backup prefixes. The Railway backup inventory call failed. No restore rehearsal ran. A public photo decoded in the browser from both the production library and its detail page.
- GitHub Actions at the production commit already fails at the upload form test because the new maintenance switch defaults to paused. PR #12 contains an alternate suggestion UI and was last updated in April. Existing shipped review and research-desk routes take precedence until its changes are reconciled.

## Existing architecture and evidence

FastHTML/HTMX uses signed sessions, server-side admin guards and community URL prefixes. Supabase supplies structured data. JSON and NumPy files persist pipeline state and some review queues. Railway hosts the app and a separate ML service. R2 serves public originals and crops. The Research Desk evidence assembler and the Rhodes history inbox already provide starting points for source-backed review. Prior security and growth evaluation is indexed in `docs/assessments/session-169b-security-growth-eval-assessment.md`.

The existing upload path has three independent failure modes. Maintenance currently blocks the endpoint. With processing disabled, intake staged files and updated a volume queue without verifying Postgres received the record. Live schema inspection also found that the existing sync helper used columns absent from production. The table was empty when inspected. It has a sequence-backed primary key and a non-unique job index. The candidate stores complete intake receipts in `processing_result`, uses a deterministic negative primary key for idempotent inserts, and scopes a retry update to the same job. The volume queue can recover these receipts if its local file is absent. The old offline download flattened every batch into one folder, which conflated repeated camera filenames and provenance sidecars. Its full pipeline can go on to a Git-based data push and a staging clear after a publish failure. Use the named-batch preparation workflow below for recovery rehearsals.

The shared deployment was built for public media. Community scoping is inconsistent across direct IDs, API routes, sitemap, cached indexes, and object URLs. Its Supabase service role bypasses RLS. The candidate hides private and unlisted community records in the public directory and closes their prefixed routes. Keep real private inputs in an isolated workspace pending authenticated storage and complete route isolation.

## Current candidate

- Authorizes writes before FastHTML parses uploaded files. Existing account flows, token-authenticated sync, search, and personal notification actions retain their own boundaries. Guest annotation routes are retired. Archive creation requires administrator access. Historical pending records remain available for admin review.
- Preserves validated original bytes and names in a checksummed manifest. Staging appears atomically. The browser retains selection and reuses a batch reference on a retry. The shared intake accepts public-archive requests from administrators.
- Downloads one exact batch and prepares it using local detection. The review bundle contains decoded originals and crops, source citation, an index, per-input duplicate disposition, a receipt, and a static preview. Human decisions support unresolved, confirmed, and retracted revisions outside Git.
- Retains staged originals on rejection and restart. Retires the bulk processing command and excludes staging and metadata sidecars from the legacy R2 inventory. Hosted admins always stage photos even when in-process ML is configured. Intake checks space on the mounted volume.
- Groups public navigation around Photos, Collections, and People. Timeline, Map, Tree, and Connect remain available under Explore on desktop and within the mobile menu. Administrator links retain the review workbench.

## Corpus and ML baseline

The live public Rhodes membership join has 306 linked IDs and 305 matching catalog rows. All 305 paths are distinct and all have recorded dimensions and face rows. Across 14 collection labels, 300 photos have a source label, 271 match a date-label row, and zero have a populated source URL or caption. The 1,221 linked face rows include 118 anchors on 59 photos for 64 active identities in registry state `CONFIRMED`. The remaining 246 photos carry no matching confirmed anchor. These are aggregate registry links. They establish neither documented human identification nor rights to expand or publish the corpus. The unmatched membership should be reconciled against backups and aliases before any repair.

The Git snapshot contains 945 catalog records with 945 distinct paths, 938 populated source labels, 945 collection labels, 610 direct date fields, no source URLs or captions, and 944 records with detector regions. These are field-presence counts. They do not prove original-source custody, date correctness, search coverage, or that the regions were reviewed.

Of 116 active confirmed identity records, 24 lack anchors. Confirmed records contain 635 anchor references and 145 candidate references. The older golden set contains 35 legacy anchor labels and 90 candidate labels. It provides zero explicit human-verified labels. Do not use these counts as independent ground truth for new identity assertions.

The existing recognition path stores 512-dimensional InsightFace embeddings and uses Euclidean distances in the frozen neighbor search. Detection can use the hosted ML service or local ONNX models. The calibration loader includes unreviewed candidates. Reproduce the diagnostic with `python scripts/evaluate_golden_set.py --aggregate-only`; provenance-gated mode adds `--human-verified-only`. In the legacy diagnostic, distance 1.05 accepted 442 of 698 labeled positive pairs and 0 of 7,052 labeled negative pairs. Distance 1.20 accepted 591 of 698 positives and 71 of 7,052 negatives. The data was previously used for threshold selection, contains candidates and lacks independent album-group holdouts.

For a release benchmark, record asset digest, album or duplicate cluster, human region annotations and review decisions. Split on person and capture group where possible; keep unresolved cases out of the truth denominator and report their coverage separately. For detection, use reviewed regions and report per-image false positives, missed-region rate, boundary clipping and readable crop coverage. Report pair false-accept and false-reject rates with denominators and macro per-identity retrieval coverage. Store sample-level assets and results only in the authorized evaluation workspace.

## Named-batch review and integration

```sh
python scripts/download_staged.py --job-id JOB_ID --dest PRIVATE_DOWNLOAD_ROOT
python -m scripts.prepare_staged_upload PRIVATE_DOWNLOAD_ROOT/JOB_ID PRIVATE_REVIEW_ROOT/BUNDLE --execute
python -m scripts.record_photo_review PRIVATE_REVIEW_ROOT/BUNDLE PHOTO_ID --region REGION_ID \
  --reviewer REVIEWER --state unresolved --evidence PRIVATE_SOURCE_REF --execute
```

Use a restricted local directory. Keep the same batch and photo IDs throughout reconciliation. The public archive's registry IDs, view aliases, and filename-derived IDs remain readable. In the private vault, assign an opaque collection ID and asset ID and bind them to the original SHA-256 and any Rhodesli aliases. If the photo is rescanned or re-encoded, record the new artifact digest under the same asset. Use the vault's canonical person ID for an approved association. Preserve region, reviewer, evidence references, uncertainty and supersession history in the private packet.

Photo custody and human observations belong to the permissioned photo workspace. The genealogy vault owns the relationship claims and release decisions. The storytelling workspace consumes reviewed derivatives through the existing manifest-driven exporter and receipt hash check. Export only the specific approved derivative, source credit and consented association. Do not propagate the local review bundle, annotation log, original scan or benchmark inputs as website assets.

For an isolated private pilot, use `python -m scripts.prepare_staged_upload MANIFEST.json PRIVATE_REVIEW_ROOT/BUNDLE --approved-local --execute`. The operator supplies a `private-photo-intake/1` manifest with a stable `collection_ref` and `batch_ref`, approval receipt (`review_approved_by` and `approved_at`), source and collection labels, and an explicit `assets` array. Each item binds `asset_ref`, `path` relative to the manifest (or an authorized absolute path), and `sha256` to one approved original. The tool checks all originals, generates local previews and preserves the vault references in the restricted receipt. Approval for review does not confer publication rights.

For Rhodes expansion, start with rights-cleared items already accepted through the Rhodes history inbox and archive-held originals with clear attribution. Confirm reuse rights for externally shared images separately from documenting the source. Prioritize existing photos with date or caption gaps and clear provenance. Run an exact content duplicate check before any publication.

## Before changing the production switch

1. Rehearse staged-job publication in an authorized reversible environment. Verify Postgres and collection membership, decoded destination originals and crops, fresh browser reads, and an existing public photo. Use the store-and-verify receipt to mark only that batch processed.
2. Rehearse the pending-upload grant migration and verify the two account roles cannot read receipts while the service role can. Enable `RHODESLI_PENDING_RECEIPTS_PRIVATE=true` only after the deployed database restriction is verified. Verify storage writes and restore coverage for originals, structured state and review metadata.
3. Verify the full app and ML suites. Review GitHub CI and deploy from the approved head with the maintenance switch still set. Release the admin intake only after the production browser and capacity checks pass.
4. Keep the private pilot off the public service until storage, app and export boundaries are verified with two synthetic archives. There is no private production ingestion in this candidate.
