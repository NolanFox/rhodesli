# Next-stage roadmap after photo-intel-2026-12-08

Ranked by expected value per unit of owner and compute time. Every matcher item is gated by the
AD-253 benchmark (age-gap holdout slices + open-set DIR at fixed FPIR), not by aggregate rank-1.

## A. Recognition (backend)

1. **Generation-aware context prior (highest value; blocked on data linkage).** At >=20/30-year gaps,
   86-89% of errors are one father/son pair confused at matched ages. Photo year (CORAL/Gemini) plus documented birth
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
   snapshot). Date each sitting once; 10 groups carry estimates up to 27 years apart.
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
