# PROTOCOL_P4 — held-out experiments (phase 4), frozen before any new sample is drawn

Lead: autonomous research lead (Claude Fable 5.2). This file adds to PROTOCOL.md (frozen 2026-12-08,
SHA-256 0d2fc08c...), which is not edited. Hard limits are unchanged: detection, localization, image
quality, dating and document text only; no identity matching, no embeddings, no names from faces, no
label changes; no writes outside this folder; no paid API.

## 0. What the lead has already seen (stated so the reader can judge leakage)

- All phase-3 results (RESULTS.md), including the E1 finding that the stored detector missed most
  faces in one very large stage photo (D025) and that a 2x2 tiled pass recovered them.
- An exploratory, post hoc tile scan (configuration C on strata S3, S4 and part of S1, S2): per-file
  counts of tiled detections that match no stored box. Aggregates seen: among 297 held-out scanned
  files, 46 have >= 1 such detection, 9 have >= 2, 3 have >= 3. No held-out image has been viewed,
  annotated or rated by anyone.
- Frame counts used for design (script `work/scripts/30_p4_frame.py`): 1,020 held-out files with at
  least one stored face; 125 in the domain defined in section 1; 7 files with zero stored faces in
  the indexed archive (all used in E1); 32 files in an un-ingested `pending` folder; 85 unread P-G
  and 27 unread P-G0 photos; 41 unread pool photos whose stored text contains a 4-digit year.

"Held-out" throughout = not in sample D (87 photos) and not a pilot photo. Seeds:
`random.Random(20261210 + k)`, k as numbered below. Matching rule, ground-truth tiers, bootstrap
(10,000 photo-level resamples within strata, percentile 95%, seed 20261210) and blindness rules are
those of PROTOCOL.md section 2 unless stated. Annotator A = Opus, annotator B = Sonnet, both using
the same guide and viewer as E1, blind to detector output and to each other.

## 1. P4-a: is tiling a real fix on held-out crowded / small-face photos? (primary experiment)

**Domain H** (defined from stored boxes only, so membership does not depend on any system under
test): held-out files with n_stored >= 6, or with at least 3 stored faces narrower than 96 px. N = 125.

**Sampling (k=1).** The tile scan is completed for all 125 files (deterministic detector output).
Strata by the number of tiled detections matching no stored box ("extra"): HE = extra >= 2 (census);
HM = extra = 1 (random 9, all if fewer); H0 = extra = 0 (random 15). Stratifying on a system's output
is legitimate because every estimate for domain H is weighted by N_h/n_h; unweighted pooled numbers
are also shown and labelled as enriched. A reserve list (next 6 of H0, next 3 of HM in the same
seeded order) is drawn now and used only to replace a photo that cannot be annotated (unreadable,
or a pure document).

**Systems.** A0 = stored boxes (production: SCRFD-10GF, 640 px). C2 = SCRFD-10GF 640 px full image
plus 2x2 tiles (25% overlap, NMS 0.4), threshold 0.5 (identical to E1 configuration C). C3 = full
image plus 2x2 plus 3x3 tiles, same settings. B = SCRFD-10GF at 1024 px (reported, secondary).

**Ground truth.** Blind double box annotation; GT-primary, GT-all-consensus as in E1. Because E1
showed that two honest boxes on the same small face often overlap below IoU 0.3, a second
inter-annotator matching pass is fixed now: after the IoU >= 0.3 pass, remaining A-only and B-only
boxes are paired when the centre of each lies inside the other (mutual centre containment); such
pairs count as consensus faces (box = mean). Results are shown under both rules; the **primary rule
for P4 is IoU-or-mutual-centre**. Reliability gate: F1 >= 0.85 under the primary rule.
Remaining single-annotator boxes and detections unmatched to any annotated object go to a blind
checker (Opus; never told the source) as in E1; checker-confirmed faces enter GT-extended only.

**Outcomes and decision thresholds.**
- H-tile (primary): population-weighted paired recall difference C2 minus A0 on GT-all-consensus.
  **Tiling is a real fix in domain H** if the gain is >= 3.0 percentage points, the 95% interval
  excludes 0, and checker-confirmed not-a-face detections rise by no more than 0.10 per photo.
  **Not a general fix** if the upper bound of the gain is below 3.0 points. Otherwise inconclusive.
- H-3x3 (secondary): same thresholds for C3 minus C2.
- H-adequate: A0 weighted recall on GT-primary >= 95% with lower bound >= 90% = adequate in domain
  H; point estimate < 90% = inadequate; otherwise inconclusive.
- H-scale (mechanism, pooled over P4-a photos): recall of A0 on GT-all-consensus by face width at
  detector scale (width x 640 / long side): bins < 8, 8-12, 12-16, 16-24, >= 24 px, Wilson
  intervals. Supported if recall for faces under 12 px is below 70% with upper bound below 90% AND
  recall for faces of 16 px and more is at least 95%; "no small faces to test" if fewer than 15
  GT faces under 12 px.
- Reported for every system: pooled and weighted recall on primary / consensus / extended, unmatched
  detections, per-photo table, leave-one-photo-out range of the weighted gain.

**Stopping rule.** One analysis, on the photos both annotators have completed at 15:50 EST on
2026-12-10. If fewer than 20 photos are doubly annotated, numbers are reported without verdicts
("underpowered"). No sample extension after seeing results.

## 2. P4-b: zero-detection files beyond the seven

The indexed archive has exactly 7 files with zero stored faces and all were annotated in E1, so that
population is exhausted; this is reported as such. The only other candidate population is the
un-ingested `raw_photos/pending` folder (32 image files, never processed). Procedure: run the
production configuration (SCRFD-10GF, 640 px, threshold 0.5) on all 32; every file with zero
detections is a new zero-detection file and goes to blind double annotation (census, opaque ids).
Outcome (descriptive, as V3): number of such files, number containing a consensus face, each face's
kind, level and width in px and at detector scale; whether C2 finds it. If no file has zero
detections, that is the result.

## 3. P4-c: adopt or reject a cheap legibility metric, on held-out faces

**Units (k=3).** Stored face boxes in held-out files: 60 per stratum S1-S4 (240 faces), at most 2
per photo, photos and boxes drawn at random. Crops with a 25% margin on contact sheets at fixed
height, opaque ids. Two blind raters (Opus, Sonnet), same 1-5 scale and tags as E2a; they see no
metric, score or file name.
**Primary metric:** Laplacian variance after resizing the crop to 112x112 (the E2a candidate).
**Secondary, fixed now:** face size sqrt(w*h); the rank-average of size and Laplacian-112; detector
`det_score`; stored `quality`; Laplacian variance at native resolution.
**Decision (as E2a):** inter-rater Spearman >= 0.60 or the instrument is unreliable. A metric is
**adopted for triage** if Spearman rho with the mean rating >= 0.60 with bootstrap lower bound
(photo-level) >= 0.50; **rejected** if the upper bound < 0.40; otherwise inconclusive. The pooled
dev + held-out number is shown as exploratory only.

## 4. P4-d: agreed documentary years and CORAL error

**Triage.** The Apple Vision triage is finished for the whole frame (rule of PROTOCOL.md section 4).
**Pools (k=4, k=5).**
- P-T: every triage-flagged file that is not in P-G/P-G0 (all groups; census; expected under 20).
  Photos without a Gemini label are presumed out-of-sample for CORAL.
- P-GD: unread P-G photos whose stored visible text contains a 4-digit year 1850-2029 (41 photos),
  read in seeded random order. This pool is **enriched for dated text on purpose**; it is used only
  to obtain agreed years, never for base rates. Readers never see the stored text.
- Base rate of documentary years is reported only from random-order pools (the 22 phase-3 reads and
  P-T as its own population).
**Reading.** Reader A = Opus, reader B = Sonnet, each reads every photo, blind as in PROTOCOL.md;
same guide. Gold tiers as before: `agreed` (identical non-null `photo_year`) is primary; disputes go
to a third blind reader (Opus) and form the secondary tier.
**Stopping rule.** P-T first, then P-GD in order, until 20 agreed years exist across phases 3 and 4
or the reading cut-off at 15:50 EST, whichever comes first.
**Outcomes.** As PROTOCOL.md E3a: CORAL signed error, MAE, within 5 / 10 years with bootstrap
intervals, split by Gemini-labelled (in-sample) vs not; H-bias (confirmed only with n >= 8 per bin);
display fitness (MAE <= 7 with upper bound <= 10, n >= 20; "not usable" if the MAE lower bound > 10).
Gemini's stored year is reported with the caveat that it read the same text. If agreed years stay
below 20, the result is the base rate and the n achieved, stated as underpowered.

## 5. Order and workers

Priority: P4-a, then P4-c (cheap, parallel), P4-d, P4-b. At most 4 workers at once; batches of
about 8 crowded photos or 10 reading photos per worker; every worker writes one file per image as it
goes. Phase-3 leftovers (adjudication of E1 single-annotator boxes) are completed first and reported
under their original protocol.

## 6. Reporting

Every rate with numerator, denominator and a 95% interval; subgroups under 8 as counts. Negative and
inconclusive results are stated as such and limited to this archive, these samples and these model
annotators. Deviations from this file are listed in RESULTS.md with their reason.
