# Next-stage roadmap after photo-intel-2026-12-08

Ranked by expected value per unit of owner and compute time. Every matcher item is gated by the
AD-253 benchmark (age-gap holdout slices + open-set DIR at fixed FPIR), not by aggregate rank-1.

## A. Recognition (backend)

1. **Generation-aware context prior (untested idea; blocked on data linkage).** At >=20/30-year gaps,
   most errors fall on one label pair (64 of 74 and 102 of 115); whether they are relatives at matched ages is not established. Photo year (CORAL/Gemini) plus documented birth
   years plus a per-face age estimate can rule out the wrong generation. Prerequisites: link GEDCOM
   birth years to the confirmed identities (only 31 identities, 110 anchors have one in the
   snapshot; the two dominant identities have none) and an apparent-age signal that works on
   historical photos (InsightFace genderage fails; Gemini per-face ages cover 92 anchors). Test:
   >=20y and >=30y holdout, gate +5 pt with CI excluding 0 and no open-set FPIR increase.
2. **k-reciprocal re-ranking for verification and merge review only.** TAR at FAR 1e-3 rises
   5.2% to 26.0% on pairwise verification. Its identification gain at large gaps is
   inconclusive once queries are identity-stratified and withheld sittings are removed from the graph
   (+2.4 to +3.3 pt, CIs touch 0; RESULTS section 4), so it must not become the auto-cluster scorer yet. Next: a stratified verification check, then an offline shadow signal for
   the compare tool and merge review.
3. **Flip-TTA at embedding time.** Inconclusive (+1.7 pt at >=30y, CI [0, +2.9]). Costs a
   second forward pass per face and requires re-embedding into a shadow table (AD-002). Bundle with
   any future re-embedding, not as its own migration.
4. **Open-set operating point.** The Tier-2 threshold (1.30) gives every unknown face a suggestion
   (63/63 probes). Distance 1.14 holds false suggestions near 5% while keeping 96.8% of correct
   identifications. Owner decision: keep 1.30 for recall but label 1.14-1.30 as "weak", or lower it.
   Re-measure on a larger probe set first (63 probes is thin).
5. **Show the runner-up when the margin is small.** 8 of 15 natural-label misses have the true
   identity at rank 2-5; production surfaces only the best match.
6. **Do not**: swap the recognizer for AdaFace IR-101 (no gain on natural or holdout slices),
   use S-norm (-1.7 pt at >=30y), average anchors into prototypes (-5.5 pt, -16.7 pt on child queries), restore images before matching, or fine-tune
   the backbone (no GPU, 92 labeled identities, heavy skew).

## B. Contextual evidence (issue #16 and provenance)

1. Wire `rhodesli_ml/chronology.py` into an admin review list (read-only flags, owner resolves).
   Needs the app awake; browser-verify per repo rules.
2. Stop using `photo_index.date_taken` as a capture year (598 of 945 snapshot photos would show a
   2010s scan date). Fix at ingest: store EXIF as `scan_datetime` with provenance; keep
   `date_taken` for human-entered capture dates only; backfill by provenance. App fallbacks at
   `app/person_routes.py:427`, `app/page_routes.py:3646`, `app/main.py:2621`.
3. Exposure/sitting grouping as a stored, reviewable relation (97 multi-photo groups in the
   snapshot). Date each sitting once; 10 groups carry estimates up to 27 years apart (within one sitting of several exposures; copies of one negative differ by up to 8).
4. Resolve the 9 self-contradictory birth records (`admin_review_49B` years vs GEDCOM full dates).
5. Fable's ranked ideas not yet run (FABLE_RESEARCH.md): provenance-separated claims ledger lint,
   co-occurrence tie-breaker, offline studio-imprint clustering, offline TrOCR with a 20-caption
   CER test before trusting any output.

## C. UX overhaul: shared root causes found by the bounded diagnostic

Run against a local, credential-free instance (`DATA_SOURCE=json`, copied snapshot) with headless
Chromium at 1440x900 and iPhone 13 emulation (`scripts/ux_diagnostic.py`). 36 page loads.

| # | Root cause | Evidence | Acceptance test |
|---|---|---|---|
| U1 | **No faithful non-production environment.** JSON mode renders community pages empty ("0 people in the archive" on `/c/rhodes/people`), `/c/fox-family` 404s, and crops/some photos exist only in R2. UX changes can therefore only be verified on production. | local run | A seeded local/test database plus fixture assets where `ux_diagnostic.py` sees >0 people, photos and search results for both communities. Prerequisite for U2-U5. |
| U2 | **Context scoping in navigation.** Platform-level routes (`/people`, `/photos`, ...) render without a community and show empty states; global nav links can lead there. | `/people` 0 people | Every nav link resolves inside the current community or to an explicit archive chooser; no empty "0 people" page reachable from nav. |
| U3 | **Unpaginated large lists on mobile.** One collection page renders 636 images and 666 tap targets (5.4 s locally). | `/collection/...` | First paint under a fixed budget on iPhone emulation; pagination or virtualization; image lazy-loading verified. |
| U4 | **Search quality is unverified.** The probe only issued GET requests with `?q=`, which return no results because search runs through JS/API calls; interactive search was not exercised. | `/tools/search?q=` (GET only) | A deterministic search API contract with fixture queries (name variants such as Capeluto/Capelluto) and expected top results, exercised interactively. |
| U5 | **Small tap targets on dense pages.** Compare page: 17 of 25 visible targets under 32 px on iPhone emulation. | `/compare` | No interactive target under 32x32 px on core review flows. |

Not observed locally: horizontal overflow (0 pages), broken same-origin links (0 of 200 checked
out of 953 unique). These need re-checking on the production surface once U1 exists, because the
local data is incomplete.

Fixes deliberately not made in this campaign: none of the above is an isolated one-line defect, and
repo rules require production browser verification for UX changes, which hibernation forbids today.

## D. Phase 2 additions (2026-12-08 evening; PHASE2_RESULTS.md, FABLE52_SYNTHESIS.md)

Pre-registered experiments (non-biometric or detection-only), in order:
1. **Blind documented-date gold set:** at least 60 photos with on-object dates (inscriptions, stamps,
   documents), two readers who never see model output. Success: year agreement at least 90%. CORAL bias
   confirmed only if signed error is positive before 1935 and negative after 1960 with bootstrap 95% CIs
   excluding zero.
2. **Shortcut probe on CORAL:** original vs grayscale vs sepia copies of 130 color and 130 monochrome
   prints. Confirmed if grayscale moves color prints at least 5 years earlier (paired, p < 0.01).
3. **Split-conformal intervals** on the gold set, stratified by color: 85-95% coverage at nominal 90%
   with median width 25 years or less; otherwise show CORAL as "unknown".
4. **Zero-face audit:** adopt tiled re-detection only if an owner audit of 30 photos with no stored face
   finds at least 1 usable face per 20 photos with at most 20% non-faces. (The large-face box question
   is settled: duplicate stored entries, not a coordinate bug; see DUP-FACE-ENTRIES-001.)
5. **Studio active-year bounds** for verified imprints only (Newman 152 Rivington, Gus 156 Rivington
   1925-1946, H. Tarr, Ferrara 2110 Third Ave, Village Photographers), from Trow/Polk directories.
6. **OCR:** offline TrOCR rejected (CER 0.84-0.87); Apple Vision 0.49; route embossed and handwritten
   date-bearing text to people. Re-test only with a double-keyed 30-item set in three strata.

Visitor features this evidence enables (ranked):
1. **"How we know" date badge and evidence drawer** on each photo: documented / estimated / unknown,
   with the inscription crop, transcription and citation. Acceptance: exactly one state per photo, no
   estimate without a range and the word "estimate", 4 of 5 test visitors read the state correctly.
2. **Dedications trail:** transcribed inscriptions on a map and timeline (Buenos Aires 1924, Rhodes
   1938, Lago Albano 1946); signers labelled as signers, never as sitters; illegible parts shown as open
   questions visitors can help answer; owner approval for deportation-related captions.
3. **Same-sitting stacks and studio pages:** duplicate prints collapse into one occasion with one date
   window; studio pages only for verified imprints.

Implementation backlog from this phase (not done):
- Thumbnails for photo grids (grids load full scans of 1,800-3,800 px).
- Fox timeline is empty after scoping (no Fox photo has a date); needs the documented-date layer first.
- Rhodes historical context events also show on the Fox timeline (design decision).
- Photo metadata (date, caption, back transcription) is not read back from Postgres by the photo
  loader; verify the live schema, then fix the round trip.
- Mobile menu "Compare" and "Estimate" links drop the archive prefix (lead to the root archive).
- Owner-confirmed links: the three most-photographed Fox identities and the 36 archive documents that
  state birth dates.
