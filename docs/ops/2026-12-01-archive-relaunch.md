# Archive relaunch decisions, December 1

## OD-020 · One hosted photo intake

The hosted archive accepts new originals through the reviewed batch uploader when the release switch is open. Legacy Compare, Estimate, streaming and back-image submissions stop before multipart parsing. The local-development tools can still exercise their existing workflows when the switch is open. Existing results and staged bytes remain available under their existing permissions. A separate maintenance toggle for each tool would recreate the incident.

Railway was serving main `7c466f18`. At 12:36 p.m. Eastern the authenticated staging listing contained 364 batches and 728 files totaling 294,727,786 bytes. The prior inventory recorded 350 batches. The live volume reported 32 MB free. A read-only PostgREST count found zero pending-upload rows and 1,127 photos. Health reported 980 photos in the volume catalog. All 15 sidecars with modification times after 07:21 UTC November 30 carried the legacy Compare marker. This modification-time selection and the net change of 14 batches use different boundaries. No ownership or permission can be inferred from those fields.

The connected Railway project listed production only. Its web volume listed zero Railway backups and zero schedules. Other backup systems require separate verification. Keep provider rehearsal, backup/restore, backlog review and production release approval open.

## DD-020 · Reach the first photograph on a phone

Keep the archive search in view and put collection, photo side, sort, decade and topic inside one keyboard-operable filter disclosure. Submit a normal GET in the current archive. Scope filter counts to the browsable catalog and remove the current tag or decade when its filter is toggled. Only anchors on active confirmed identities contribute to the gallery's identified-face count. Candidate face references on a confirmed person still need review.

In read-only Chromium on the deployed gallery, the first card began at y=1,050 on a 390 × 850 viewport and y=364 at 1280 × 850. Eighteen decade and tag controls preceded it. The gallery, People, Collections and collection detail can reuse the shared mobile navigation. Separate hardcoded navigation and URL builders had dropped archive and filter context.

## Reconcile or restore one retained batch

The saved production listing yielded 364 structurally complete directory listings. Each included one metadata sidecar and one media file. Listing sizes and paths do not verify a file's contents, hash, ownership or release rights. The read-only Rhodes membership check found 306 distinct links, 305 exact catalog IDs, and one link matching the unique basename digest of an already-linked catalog row. Resolving the alias still yields 305 distinct photographs. No membership repair was applied.

1. Inspect a saved listing with `python -m scripts.inspect_staged_backlog --listing /restricted/listing.json`. Use physical directory paths. Keep per-job maps, identifiers and filenames in private storage.
2. For one authorized job, use the named-batch download into a new restricted directory. Hold its original volume and staging receipt in place. Record source checksums from the authorized snapshot using `--root /restricted/source --record-snapshot /restricted/checksums.json`. This records the contents of that snapshot, not its historical authenticity.
3. Restore to a different new directory. Run `--root /restricted/restored --compare-backup /restricted/checksums.json`. Stop on any changed, unexpected, missing, ambiguous or unsafe path. Identical bytes in two batches still have separate provenance and permissions.
4. Only a rights-reviewed, named and digest-pinned batch with recorded custody can proceed to offline preparation. Use the separate public-release approval and destination gate for publication. Keep unresolved jobs staged and the live intake switch paused.

The packaged synthetic rehearsal preserves one job identity across browser intake, PostgreSQL pending and processed receipts, restoration, offline preparation, create-only publication, retry and a clean browser reload. The restored pair consisted of the staged original and its metadata. Three assets decoded, including an existing photo and the new crop. The preparation path now suppresses canonical history syncing inside the offline bundle; its local identity history is retained. [Run the rehearsal](../../scripts/rehearsals/archive_publication/README.md)

## DD-021 · Follow an archive from its gallery to a shared photograph

Collections now read the loaded canonical photo registry. The directory, its previews and its people counts use the same archive membership. A named person's public photos, portrait and share preview require an accepted anchor on an active confirmed identity. A proposed face can still be inspected in staff review. Legacy bare photo and person links continue to work for publicly visible archive membership. Explicit archive links retain their scope through the detail page, image download, gallery and lightbox.

Independent Chromium checks at 375, 390, 768 and 1280 pixels found the first photograph 289 pixels from the top in the candidate fixture. The previous production gallery started at 1,050 pixels on the 390-pixel phone and 364 pixels on desktop. The fixtures differ in catalog content; the measurements describe the space consumed by the controls and navigation.

## DD-022 · Review a private collection on the curator's computer

One local workspace holds immutable intake, reversible filing and identifications, source-bound evidence, GEDCOM references and approved recipient copies. A curator opens the desk from Finder, adds a batch and works from the selected scan. Pairing, organization, lookup, and context return to that item. A named downloadable copy needs its own permission because a recipient can retain it after feedback closes. Signed-in hosted private collections would require separate media and database isolation and release approval.

A group photograph can contain a human-marked region for each sitter. Bind its coordinates to the orientation and digest of the source shown. A replacement starts its own review history. Withdrawing a mark preserves earlier decisions and the exact bytes of any explicitly authorized copy.

FamilySearch's selection of private family groups, Immich's permissions and expiry controls, and digiKam's batch metadata tools informed the choices to approve individual derivatives, close replies independently, and file multiple scans together. [FamilySearch visibility](https://articles.familysearch.org/hc/en-us/articles/57918335270427-Guide-to-memory-visibility-settings) · [Immich sharing](https://docs.immich.app/features/sharing/) · [digiKam batch metadata](https://docs.digikam.org/en/batch_queue/metadata_tools.html)

A subsequent read-only pass examined all 364 size-checked metadata sidecars in the saved listing (101,270 bytes total). Every sidecar named its listed job and media, and every one carried the legacy Compare marker. None included the checked manifest/checksum or explicit rights/release fields. No media was downloaded in this pass. Byte duplicates, decodability and rights remain unverified.

## OD-021 · Preserve retained uploads on restart

Treat unmanifested legacy staging as withheld. Verify the already initialized hosted volume and serve without automatic cleanup, reseeding, identity repair or backup rotation. The independent containment patch can be assessed on the live base. A rights decision applies only to its named destination. [Continuation and release dependencies](../assessments/2026-12-01-relaunch-continuation.md)

## DD-023 · Keep album and source context visible

File visually selected scans in reversible groups. Show an approved source title and its institution alongside the original filename. Label identification progress separately from accepted catalog wording. Keep gallery navigation inside the visible filter and sort order.

## AD · Evaluate local OCR alternatives and historical region workload

Offer a second independent reading of a curator-selected area as a pending draft. Keep source-bound human acceptance authoritative. Tiling increased the number of small proposals requiring review, with no exhaustive human truth for those photographs. The recognition model remains frozen. [Measurements and limits](../assessments/2026-12-01-historical-ocr.md)
