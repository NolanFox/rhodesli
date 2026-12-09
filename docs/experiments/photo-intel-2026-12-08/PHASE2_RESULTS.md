# Phase 2: implementation, experiments and release readiness (2026-12-08, 17:13-ET start)

Coordinator Opus 5.5 (standard mode). Workers, verified by response or by tool: Sonnet subagents
(literature retrieval, studio lookup, detection experiment, GEDCOM linkage, OCR test), an Opus subagent
(sitting-group dating), Codex `gpt-6.2-sol` high (timeline scoping code; final independent audit),
Fable 5.2 high through the pinned runner (`scripts/model_guard/pinned_claude_run.py`, response-side
model `claude-fable-5-2`; synthesis in FABLE52_SYNTHESIS.md). Nothing deployed, merged or woken; no
paid API; canonical data untouched. Historical findings: PHASE2_HISTORICAL_FINDINGS.md.

## 0. Corrections (2026-12-08 recovery; `receipts/claims_audit.md`)

- Everything here was observed locally (fixture or JSON mode) or read from code. The production
  database and the deployed site were not read: statements about "production" describe the code path on
  `origin/main`, not observed live behaviour.
- The bare `/api/photos/more` leak was reproduced in the local fixture (other-archive photos from page
  14); the same unscoped path exists on `origin/main` by code review.
- Detection numbers are detector self-consistency on photos that already had stored faces; true recall
  is unmeasured. The "one missed face per 23 photos" figure was one reader's judgement and is withdrawn
  as a rate.
- CORAL: 34 of 130 colour-flagged prints are estimated before 1955 (22 before 1950); this suggests a
  possible early bias whose rate and cause are unknown. Copies of one negative differ by up to 8 CORAL
  years; 27 years was within one sitting of several exposures.
- OCR figures are exploratory: most reference readings were made after seeing Gemini's text.
- The 36 documents are 38 entries on 36 photos; the 11 exact date agreements are leads and may share
  sources with the tree.
- The scan-timestamp guarantee was incomplete at 6e5e8649 (14 values like "2013/09/28 17-17-35" were
  treated as documented); fixed in the recovery commit, with all 610 snapshot values now classified as
  device timestamps.

## 1. Credential-free local environment (was the P0 blocker U1)

`app/fixture_supabase.py` is an in-memory stand-in for the Supabase client, activated by
`RHODESLI_FIXTURE_DIR`. It implements the query subset the app uses (select with projection, eq,
neq, in_, gt/gte/lt/lte, ilike, filter, order, range, limit, count; insert, upsert, update, delete),
refuses to start alongside `SUPABASE_URL`, and never persists writes. `scripts/build_local_fixture.py`
turns a JSON snapshot into the tables the loaders read and assigns two communities (`rhodes`,
`fox-family`; Fox = the Fox collection A and Fox collection B collections). The app then
runs the production `DATA_SOURCE=postgres` code path locally.

| Surface | Before (JSON mode; `/c/fox-family` 404 is in phase-1 `receipts/ux_diagnostic.json`, the other two are phase-1 observations recorded in ROADMAP_NEXT U1, not receipts) | After (fixture) |
|---|---|---|
| `/c/rhodes/people` | 0 people | 87 people |
| `/c/fox-family/people` | 404 | 25 people |
| `/c/rhodes/photos` | empty | 307 photos |

The diagnostic now also visits community-scoped routes and may load the site's own CDN files
(`--allow-cdn`, GET only, listed hosts): blocking Tailwind and htmx had produced false overflow
results. With faithful rendering: 0 non-200 pages, 0 mobile overflow, 0 broken links of 300 checked.
(`receipts/phase2/ux_before.json` is the fixture environment before the website changes, not the
JSON-mode baseline.)

## 2. Website changes (all with tests; browser-verified locally on iPhone 13 emulation and 1440x900)

1. **Collections scoped to the archive.** Before, `/c/fox-family/collections` listed all 16
   collections (the other archive's included) and either archive rendered the other's collection pages.
   Now Fox lists 2, Rhodes 14, and a cross-archive collection page says "Collection Not Found". Fails
   closed (no collections) if the scope cannot be computed while the database is reachable.
2. **Root photo grid's later pages scoped** (pre-existing production leak found by the audit round:
   the root `/photos` grid lazy-loads from a bare `/api/photos/more`, which the middleware leaves
   without a community, so later pages could include the other archive's photos).
3. **Timeline scoped to the archive**, including its lazy-load endpoint (the page requests it under
   the `/c/{slug}` prefix, so the community is known). Before, both archives showed the same 53
   Rhodes photos. Code: Codex for the page, Opus for the lazy endpoint after review (Codex's first
   version disabled lazy loading to avoid the leak).
4. **Collection photo grid in batches of 48** with an htmx "Show more" button (48 px tall); without
   JavaScript the same link reloads with one more batch, so nothing becomes unreachable; only rows with
   an image count toward batches, a direct `?partial=` link gets the full page, and pages past the end
   clamp. Fox's 636-photo collection on iPhone (diagnostic, visible targets): images 636 to 48, tap
   targets 666 to 79 (the click receipt's 100 counts all interactive DOM elements).
5. **People search understands surname spelling variants** (reusing `data/surname_variants.json`
   and the sidebar search rule: every word must match, any variant counts). Before: Capeluto 17,
   Capelluto 5, Capelouto 5, Capuano 6 people. After: 35 for each (all four by direct request; the
   browser check typed three spellings and confirmed identical person sets). Multi-word queries now
   match every word in any order instead of one contiguous phrase.
6. **Capture-date provenance** (`core/photo_dates.py`). Scan/EXIF timestamps never become a photo's
   year in sorting or age arithmetic (six call sites, including the training-age writer); a
   human-entered date or a person-corrected date label beats a model estimate; new
   uploads store the file clock as `exif_datetime` and admin forms mark `date_taken_source=human`; the
   photo page labels a scan timestamp "File timestamp ... (scanner or camera clock)". Correction to the
   earlier campaign: in production's Postgres mode the photo loader never reads `date_taken`, so the
   scan-date bug affected JSON mode and snapshots, not the live site; the same gap means human-entered
   photo metadata (date, caption, back transcription) is not read back from Postgres (backlog, needs the
   live schema checked). Limits: the Postgres writer, loader and fixture do not carry `exif_datetime`
   or `date_taken_source`, so the new label is verified in JSON mode and unit tests only; the timeline
   still takes years from search documents (estimates), not from this resolver; a date-only legacy scan
   value would be treated as documented.
7. **Chronology prototype repairs** (`rhodesli_ml/chronology.py`): only documentary sources (a GEDCOM
   xref or `gedcom...` citation, or an explicit `record:`/`document:` citation) make a date "sourced";
   empty, unrecognized, admin-entered-without-citation, model and scan sources never do (an empty source
   used to count). Capture estimates refuse scan/upload sources and inverted ranges. Open-ended births
   ("AFT 1900", "BEF 1900") bound only the side they constrain in the face-age check; two-sided-open
   disagreements claim no bound (they used to invent a lower bound); "1905-1910" parses as a range.

Interactive acceptance (`scripts/ux_interaction_check.py`, real clicks): photo grid, menu, Collections,
collection card, Show more appends 48 in place (URL unchanged), a photo from the second batch opens,
cross-archive collection not found, Rhodes excludes Fox collections, and typing three spellings into
People search returns the same 35 people. All steps pass on both viewports.

Tests: new suites for the fixture client and builder, capture dates, collection scoping and batches,
timeline scoping, People search variants, chronology repairs and detection helpers. Full fast suite:
4,662 passed, 5 failed, all 5 the pre-existing upload-pause tests (uploads return 503 since Nov 28). A
leak in my own new test (stacked `Path.read_text` patches unwound in the wrong order) caused transient
failures elsewhere during the session; fixed, with a regression test.

## 3. Experiments (non-biometric or detection-only)

**Detection recall (300 photos, 1,342 stored faces; no recognition model loaded).** The production
setting (det_size 640) re-finds 504 of 505 stored faces under 96 px (a consistency check of the same
detector, not true recall, which needs hand-annotated photos including ones with no stored face); 1024 px or 640 plus a 2x2 tiled pass
re-find nothing more but add 17-21 new detections at score 0.6 or higher. Of the 17 tiled ones, an eye
check found about 6 clear faces (two in newspaper halftones), about 7 blurred or partial faces, 3
non-faces, 1 uncertain. That one-reader check does not establish a miss rate (withdrawn; the blind
double-annotation measurement is phase 3, E1). Large faces
first appeared to re-find at only 87%; a follow-up geometry audit found no coordinate bug: the
"misses" were 110 duplicate stored copies in the sample (176 duplicate face entries in 15 photos across
the archive, mostly three copies each), and with copies collapsed large faces re-find 727/727. The
duplicate entries are their own data-integrity item (backlog DUP-FACE-ENTRIES-001). Wall time 0.16 s/image at 640, 0.59 s tiled.
The sample excluded photos with no stored face (where misses matter most), and the 0.6/0.8 score cuts
were chosen after the run; the visual review of new detections is one reader's qualitative check.
Verdict: not worth adopting yet; first audit photos with no stored face.

**Dating model vs print color (942 photos; pixel colorfulness and hue spread; the print/slide split is
in the script's receipt).** These are threshold crossings, not measured dating errors. Among 130 color prints
with a CORAL estimate, 34 are dated before 1955 and 22 before 1950; CORAL's median year for color prints
(1962) is barely later than for monochrome prints (1952). Slides are excluded (early color slides are
plausible). With the sitting-group review (CORAL 15-50 years early on 1970s-1990s color prints, 15-20
years late on a 1917-1923 print), this is consistent with, but does not establish, a bias toward the
1940s-1950s. The
pixel test is an unvalidated heuristic (21 photos Gemini calls color it calls monochrome; toning and
scanner casts can inflate it), and the sitting groups were selected because CORAL disagreed and were
reviewed by one reader who saw the CORAL years. Honest claim: if the color flag is precise, 17-26% of
color prints carry a CORAL year that is probably too early. Settling it needs a blind documented-date
gold set (section 5).

**Transcription (12 items):** see the findings document, section 6. Gemini 0.27 pooled CER, Apple Vision
0.49, TrOCR 0.84-0.87; offline OCR is not usable for this material.

**Literature, 2025 to December 2026** (Sonnet retrieval, Fable 5.2 synthesis): no new open backbone or
detector that beats what the archive already tested; no test-time fix for child-to-adult gaps (only
training-time methods); no study of recognition on restored archival photos, so the decision against
restoring before matching (AD-037) stands. Genuinely new and testable here: VLM dating is swayed by
grayscale-versus-color cues ("Seeing Time", arXiv 2606.05702), which matches the color finding above;
VLM-based zero-shot image quality scoring; small-faced archival detection benchmarks for calibration.
Full table: receipts/literature_2025_2026.md.

## 4. Release readiness

Ready for a production release after the owner's review and the repo's production browser check
(none of it changes stored data):
- collections, timeline and root photo-grid scoping; collection batching; People search variants; capture-date
  provenance at the six call sites and the photo page label; ingest `exif_datetime`.
- **Release blocker (audit P1-3 edge, AUDIT_PHASE2 section 3):** the same image registered in two
  archives under different IDs can still cross through the photo grid and timeline alias path.
- Gate still open: that blocker, the fast suite's 5 pre-existing upload-pause failures, the repo's
  production browser check, and the owner's review of AUDIT_PHASE2.md.
- **Urgent for production regardless of this branch (read from code, not observed on the live site):**
  the code on `origin/main` would serve the other archive's photos from the root/Rhodes photo grid's
  later pages (bare `/api/photos/more`); the fix is on this branch.

Ready, offline only (no production surface yet): fixture environment and both browser harnesses;
chronology repairs; detection-recall and color-check scripts.

Blocked or owner decisions:
- **Fox timeline is empty** after scoping: no Fox photo has a date estimate (it previously showed the
  Rhodes photos). Needs dating: CORAL estimates exist offline but are biased (above); a documented-date
  layer first.
- **15 Rhodes historical context events** appear on the Fox timeline; scoping them is a design call.
- **Photo metadata round-trip to Postgres** (date, caption, back transcription) is not read back by
  the photo loader; confirm against the live schema before any fix.
- **Grid images are full-size scans** (1,800-3,800 px, several MB) used as thumbnails; serving
  thumbnails is the next mobile performance win.
- Linking the three most-photographed Fox identities and the 36 archive documents to the tree needs
  owner confirmation.
- 176 duplicate face entries in `embeddings.npy` (14 photos): check whether counts or crops double up.
- Deferred audit items (AUDIT_PHASE2.md): collections still enumerate the JSON photo index in Postgres
  mode; timeline person filter and life events are not community-scoped; fixture semantics are a subset.

## 5. Independent synthesis and how this phase responds (Fable 5.2, FABLE52_SYNTHESIS.md)

Accepted and applied: detection numbers relabelled as consistency, not recall; the CORAL bias claim
downgraded to "probable, pending a blind gold set"; item 06 treated as a lead; caption plus border
inscription counted as one witness; GEDCOM "0 conflicts" noted as true by construction; the
transcription gold set's priming acknowledged. New insights recorded in the findings document: the two
Find a Grave birth alternates (Selma, Big Leon) look like one correlated witness; Mose Capelluto's two
records may be two different men merged into one tree person; Moise's "5 Nov" may be contamination from
the obituary date. Its proposed data model (an append-only claims table with provenance classes D1
documented-on-object, D2 documented-derived, D3 physical bound, E1 pixel-only estimate, E2 estimate made
with family-tree context, U unknown; documented claims intersect, estimates never narrow them, the
chronology checker reads D1-D3 only) is adopted as the design for the next phase (AD-256). Its
pre-registered next experiments are in ROADMAP_NEXT section D.
