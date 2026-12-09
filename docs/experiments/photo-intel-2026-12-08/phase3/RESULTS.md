# RESULTS — historical-photo detection, quality and documentary dating (phase 3 lead)

Protocol: `PROTOCOL.md`, frozen 2026-12-08 19:51:45 EST, SHA-256
`0d2fc08cdd01ef4b7a877f569f9374df8f94a3805c4d897db7cc53332d377e30` (re-verified unchanged 22:54 EST).
This file is written incrementally. Each section carries the time it was last computed. Numbers are
from the scripts under `work/scripts/`; machine-readable results are under `work/results/`.

Scope reminder: detection, image quality, dating and document text only. No face embeddings were
read or computed, no identities were compared or suggested, no labels were changed.

## 0. Status of the run (read first)

The session was interrupted at 20:05 EST by the shared five-hour usage cap (HTTP 429) and resumed at
22:55 EST with a hard stop at 00:35. Much of the planned annotation and reading did not complete.
Every result below states its achieved denominator. Anything marked UNDERPOWERED must not be read as
evidence of absence.

## 1. E1 — face detection recall against blind double annotation

### 1.1 What was annotated (first pass, computed 22:58 EST; superseded by section 1.6 if present)

- Frame: 1,110 readable image files (S1 484, S2 399, S3 146, S4 74 by stored face count; Z = 7 files
  with zero stored faces, a census).
- Sample D: 87 photos (20 per stratum S1-S4 plus all 7 Z). Annotator A = Opus, annotator B = Sonnet,
  both blind to detector output and to each other, using a ruler viewer; box-only, no identities.
- Completed: annotator B 74 of 87 photos; annotator A 22 of 87. **Doubly annotated: 22 photos**
  (S1 4, S2 6, S3 6, S4 4, Z 2 of 7). The frozen analysis uses doubly annotated photos only.

### 1.2 Inter-annotator reliability (22 photos)

| quantity | value |
|---|---|
| faces boxed, A / B | 88 / 86 |
| matched pairs (IoU >= 0.3, one-to-one) | 86 |
| agreement F1 | 0.989 (frozen gate: >= 0.85, passed) |
| median IoU of matched pairs / 10th percentile | 0.72 / 0.53 |
| clear-vs-hard level agreement on matched pairs | 93.0% |
| single-annotator faces | 2 (both A-only; not adjudicated yet) |
| ground truth | 73 primary (both "clear"), 13 consensus-hard, 86 consensus total |

Pilot (3 photos, before the main run): 16 of 16 faces matched, median pair IoU 0.73.

### 1.3 Recall, IoU >= 0.3 (primary matching rule)

Pooled = faces found / faces annotated. Weighted = stratum weights N_h/n_h. Intervals: 95% percentile
bootstrap over photos within strata, 10,000 resamples, seed 20261208.

| system | GT-primary (n=73) | weighted | GT-all-consensus (n=86) | weighted | detections | unmatched |
|---|---|---|---|---|---|---|
| A0 stored archive boxes | 73/73 = 100% | 100% | 85/86 = 98.8% [97.5, 100] | 99.9% [99.7, 100] | 87 | 1 |
| A SCRFD-10GF 640 (re-run) | 73/73 = 100% | 100% | 85/86 = 98.8% [97.5, 100] | 99.9% [99.7, 100] | 87 | 1 |
| B SCRFD-10GF 1024 | 73/73 = 100% | 100% | 85/86 = 98.8% [96.5, 100] | 97.7% [93.1, 100] | 89 | 3 |
| C SCRFD-10GF 640 + 2x2 tiles | 73/73 = 100% | 100% | 85/86 = 98.8% [97.5, 100] | 99.9% [99.7, 100] | 87 | 1 |
| E SCRFD-500MF 640 | 73/73 = 100% | 100% | 84/86 = 97.7% [94.9, 100] | 99.2% [97.9, 100] | 84 | 0 |
| Y YuNet 2023mar, thr 0.6 | 71/73 = 97.3% [93.7, 100] | 94.7% [87.8, 100] | 81/86 = 94.2% [88.5, 98.8] | 92.3% [82.7, 99.4] | 81 | 0 |
| Y9 YuNet, thr 0.9 (zoo demo default) | 34/73 = 46.6% [32.9, 59.4] | 46.8% [32.5, 61.9] | 34/86 = 39.5% [27.9, 50.6] | 40.6% [27.1, 55.5] | 34 | 0 |

Caveat on the 100% rows: when every sampled face is found the bootstrap interval collapses to
[100, 100] and says nothing about uncertainty. The honest bound for 73 of 73 is the Wilson interval
[95.0%, 100%] if faces were independent; they are clustered in 20 photos with faces, so the true
lower bound is lower than that.

Sensitivity to the matching rule (pooled, GT-all-consensus): IoU >= 0.5: A0 84/86, A 84/86, B 84/86,
C 83/86, E 82/86, Y 79/86. Mutual centre containment: A0 85/86, A 85/86, B 86/86, C 85/86, E 84/86,
Y 81/86.

Self-consistency (NOT recall): the re-run detector A re-found 87 of 87 stored boxes on these 22
photos and produced 0 extra boxes. This number says the stored boxes are reproducible. It says
nothing about faces the detector never saw.

The one consensus face missed by A0, A and C is the single face in zero-stored-face photo D015 (both
annotators: one "hard" face, a person lying down). B at 1024 px also misses it under IoU but hits it
under centre containment.

### 1.4 Paired differences against configuration A (same photos)

| system | GT-all-consensus recall difference, weighted [95% CI] | unmatched detections per photo, delta |
|---|---|---|
| B 1024 px | -2.2 pp [-6.8, +0.3] | +0.09 |
| C tiles | 0.0 pp [0.0, 0.0] | 0.00 |
| E 500MF | -0.6 pp [-2.0, 0.0] | -0.05 |
| Y YuNet 0.6 | -7.6 pp [-17.2, -0.6] | -0.05 |
| Y9 YuNet 0.9 | -59.3 pp [-72.8, -44.3] | -0.05 |

### 1.5 Recall by face width and threshold (22 photos, GT-all-consensus)

| face width (px) | A0 | B | E | Y | Y9 |
|---|---|---|---|---|---|
| < 32 | 8/8 | 8/8 | 8/8 | 8/8 | 0/8 |
| 32-48 | 9/9 | 9/9 | 9/9 | 9/9 | 5/9 |
| 48-96 | 25/25 | 24/25 | 25/25 | 23/25 | 7/25 |
| >= 96 | 43/44 | 44/44 | 42/44 | 41/44 | 22/44 |

Score-threshold curve, pooled recall on GT-all-consensus / unmatched detections:

| thr | A (10GF 640) | E (500MF) | Y (YuNet) |
|---|---|---|---|
| 0.3 | 98.8% / 1 | 98.8% / 0 | 95.3% / 11 |
| 0.5 | 98.8% / 1 | 97.7% / 0 | 95.3% / 1 |
| 0.6 | 98.8% / 1 | 95.3% / 0 | 94.2% / 0 |
| 0.7 | 97.7% / 0 | 91.9% / 0 | 89.5% / 0 |
| 0.8 | 82.6% / 0 | 37.2% / 0 | 87.2% / 0 |
| 0.9 | 2.3% / 0 | 0.0% / 0 | 39.5% / 0 |

SCRFD scores are not calibrated probabilities: at threshold 0.9 the production model keeps 2 of 86
faces. Any downstream rule that reads `det_score >= 0.9` as "confident" would discard nearly
everything.

### 1.6 UPDATE 23:15 EST — 47 doubly annotated photos; THIS SUPERSEDES 1.1-1.5

Annotator A finished 25 more photos (rule fixed in advance, deviation D1: lowest ids per stratum up
to 10, plus all zero-face files). Doubly annotated: **47 photos** (S1 10, S2 10, S3 10, S4 10, Z 7).
One of the new S4 photos (D025, a stage group of about 160 people) changes the picture:

- Agreement: A 346 faces, B 334, matched 294, **F1 0.865** (gate 0.85 passed narrowly); without D025
  F1 0.972. GT: 261 primary, 33 consensus-hard, 294 consensus; 92 single-annotator boxes (82 in D025,
  where the two annotators' boxes on the same small face often overlap less than IoU 0.3).
- Recall of the stored boxes (A0), IoU >= 0.3: GT-primary **175/261 = 67.0% pooled, 81.2% weighted
  [61.7, 100]**; GT-all-consensus 199/294 = 67.7%, weighted 81.5% [62.6, 99.8].
- Leave-one-out: without D025, A0 finds 142/144 primary (weighted 99.9%) and 165/172 consensus
  (98.8%). In D025 alone it finds 34 of 122 consensus faces.
- Alternatives on the same 47 photos (GT-primary pooled / weighted): B 1024 px 238/261 = 91.2% /
  95.2% [90.4, 100]; **C tiles 254/261 = 97.3% / 98.8% [97.7, 100]**; E 500MF 144/261 = 55.2% / 74.0%;
  YuNet 139/261 = 53.3% / 70.9% (YuNet finds 0 of 122 in D025).
- Paired gain of C over A on GT-all-consensus: +16.0 pp weighted, 95% CI [0.0, +33.4]; the interval
  touches 0 because the whole gain comes from one photo.
- By face width (A0, consensus): < 32 px 8/8; 32-48 px 9/12; **48-96 px 75/161 = 46.6%**; >= 96 px
  107/113 = 94.7%.
- Zero-stored-face files (census, 7 files): 5 consensus faces in 5 files (3 hard real faces, 2 clear
  halftone portraits); 2 files have no face (a cake, a house). The stored set has none of the 5 by
  construction; no configuration at its operating point finds more than 1.
- Frozen verdicts follow in the final section 1 below once adjudication is merged.

## 2. E2 — image quality

### 2.1 E2a: cheap metrics against blind face-legibility ratings (computed 23:05 EST)

Units: the 86 GT-all-consensus faces from the first 22 doubly annotated photos (21 photos with faces),
cropped with a 25% margin, shown at a fixed height on 8 contact sheets under opaque ids. Rater A =
Opus, rater B = Sonnet; neither saw any metric, score or found/missed status. Ratings 1-5.

| quantity | value |
|---|---|
| inter-rater Spearman rho | 0.89 [0.81, 0.94] (gate >= 0.60: passed) |
| exact agreement / within one point | 75.6% / 100% |
| rating distribution A (1..5) | 4 / 27 / 34 / 17 / 4 |
| rating distribution B (1..5) | 4 / 24 / 28 / 25 / 5 |

Spearman rho of each metric with the mean rating, 95% bootstrap interval resampling photos:

| metric | n | rho | 95% CI | frozen verdict |
|---|---|---|---|---|
| Laplacian variance after resize to 112x112 | 86 | +0.67 | [+0.46, +0.81] | inconclusive (point passes, lower bound < 0.50) |
| face size sqrt(w*h) | 86 | +0.56 | [+0.27, +0.81] | inconclusive |
| detector `det_score` (stored) | 85 | +0.30 | [+0.02, +0.51] | inconclusive |
| Tenengrad at 112x112 | 86 | +0.19 | [-0.16, +0.59] | inconclusive |
| RMS contrast | 86 | +0.02 | [-0.32, +0.37] | **rejected** |
| Laplacian variance at native resolution | 86 | -0.10 | [-0.49, +0.35] | **rejected** |
| stored `quality` scalar | 85 | -0.17 | [-0.40, +0.16] | **rejected** |
| exploratory: rank-average of size and Laplacian-112 | 86 | +0.75 | [+0.57, +0.86] | exploratory only, chosen after seeing the data |

- No single metric is validated for triage at the frozen threshold. Laplacian variance on a
  size-normalized crop is the best single candidate and is underpowered, not refuted.
- The archive's stored `quality` scalar and native-resolution sharpness do not track human-rated
  legibility on this sample (upper bounds 0.16 and 0.35). Negative finding, limited to 86 faces from
  21 photos and two model raters.
- Annotator "clear" vs "hard" level and the legibility rating agree: mean rating 3.16 for 73 clear
  faces, 1.81 for 13 hard faces (AUC 0.89).
- Quality as a predictor of misses: only 1 face was missed by the stored set (rating 2.0), far under
  the 15 needed; AUC not computed.
- Tags given by either rater (of 86): blur 50, exposure 33, low-resolution 31, grain/halftone 23,
  occlusion 14, damage over face 10, profile 7.
- BRISQUE / NIQE / CLIP-IQA: untested (no library installed; `pyiqa` is PolyForm Noncommercial).

### 2.2 E2b: the phase-2 pixel colour flag against two blind raters (computed 23:03 EST)

Frame: 1,110 files; the flag (colorfulness >= 20 and hue spread >= 0.15 on a 256 px thumbnail) marks
224 as colour and 886 as monochrome. Sample C: 60 + 60. Raters (Opus, Sonnet) labelled 9-up contact
sheets with no flag and no date. They agreed on **120 of 120** labels (kappa 1.00). I checked rater
A's own tool trace: it opened only the 14 sheets and wrote only its own file.

| reference label (both raters) | flagged colour (n=60) | flagged monochrome (n=60) |
|---|---|---|
| colour | 59 | 8 |
| bw | 1 | 38 |
| toned | 0 | 7 |
| tinted | 0 | 1 |
| other (document, newsprint) | 0 | 6 |

- Precision of the flag: 59/60 = 98.3% (Wilson 95% [91.1, 99.7]).
- Colour photos hidden in the "monochrome" stratum: 8/60 = 13.3% [6.9, 24.2].
- Population-weighted recall of the flag for colour photos: 65.1% (bootstrap 95% [52.0, 83.3]).
  Estimated colour photos in the frame: about 338 of 1,110 (30%).
- Frozen verdict: **inconclusive as a colour filter** (precision passes; recall point estimate is
  below the 80% requirement). Practical reading: a photo the flag calls colour is colour; a photo it
  calls monochrome is colour about one time in seven or eight.

## 3. E3 — dating

### 3.1 CORAL reproduction (computed 23:03 EST)

The repository ONNX date model was re-run locally on all 1,110 files (original, luma-gray, sepia).
Against the 467 phase-2 values the mean difference is +0.02 years and the largest absolute
difference 0.5 (the phase-2 values are rounded). Reproduction holds.

### 3.2 E3b: colour shortcut probe (computed 23:03 EST)

Sets from E2b: K = 67 photos both raters called `colour`; M = 46 photos both called `bw` or `toned`.
Outcome: CORAL expected year after the transformation minus the original.

| set | transformation | mean shift (years) | 95% CI | median | Wilcoxon p | share shifted earlier |
|---|---|---|---|---|---|---|
| K colour (n=67) | grayscale | -4.77 | [-6.83, -2.66] | -5.40 | 0.0001 | 68.7% |
| K colour (n=67) | sepia | -7.49 | [-9.14, -5.81] | -6.52 | 5e-10 | 85.1% |
| M monochrome (n=46) | grayscale | +2.00 | [+0.86, +3.38] | 0.00 | 0.001 | 6.5% |
| M monochrome (n=46) | sepia | -2.14 | [-3.80, -0.45] | -1.90 | 0.008 | 71.7% |

- Frozen verdict: **partial/inconclusive**. Removing colour moves CORAL's estimate for colour
  photos earlier by about 5 years (interval excludes 0, p < 0.01, n >= 30), but the mean of -4.77 does
  not reach the pre-registered -5.0. Not rejected either (|mean| >= 2). The sepia shift of -7.5 years
  is exploratory under the protocol (control arm).
- Range of individual shifts on K under grayscale: -21.3 to +15.2 years.
- Controls behave as expected in direction: on monochrome photos grayscale changes little at the
  median (0.0) with a few toned prints moving later; sepia moves them earlier by about 2 years.
- Phase-2 claim restated on rater-confirmed colour: CORAL dates 17 of 67 colour photos before 1955
  (25.4%, Wilson [16.5, 36.9]). Median CORAL year for K: 1961.9 original, 1956.8 after grayscale.
  No documentary gold exists for these 67 photos, so this is a plausibility flag, not an error rate.

### 3.3 E3a: blind documentary dates (first pass 23:06 EST; superseded by 3.5 if present)

Reading pools drawn: P-G (104 Gemini-labelled photos with stored visible text) and P-G0 (30 with an
empty text field). Pools P-F, P-F0, P-U were never drawn (the triage that defines them was
interrupted at 301 of 1,110 files). Readings completed: reader A (Opus) 9 photos, reader B (Sonnet)
21 photos, **8 double-read** (5 P-G, 3 P-G0), 22 photos read by at least one reader.

- Double-read agreement on `photo_year`: 7 of 8 identical (all 7 both null). One dispute (R001: A
  null, B 1937), not adjudicated.
- **Agreed documentary gold years: 0.** No estimator can be validated at the primary tier.
- Single-reader years (reader B only; secondary tier, never merged): 3 photos (1932, 1940, 1968).
  CORAL signed errors on these: +8.6, +4.8, -3.0 years. Gemini's stored year equals the reader's year
  on all 3 with ranges 1-2 years wide: Gemini read the same inscription, so this measures reading,
  not visual dating.
- H-bias, display fitness, conformal intervals: **not testable** (n = 0 agreed; n = 3 single-reader).
- Base rate worth knowing for planning: among the 22 photos read, a reader reported a year that dates
  the photograph itself on 4 (18%), even though 19 of the 22 come from the pool selected for having
  stored visible text.

### 3.4 E3c: studio active-year bounds (delegated web research; two sources re-opened by the lead)

| imprint (phase 2) | result | source |
|---|---|---|
| Gus Studio, 156 Rivington St | **bounded: 1925-1946 at this address** | NYPL Photographers' Identities Catalog, constituent 413445 (raw JSON re-opened by the lead: "156 Rivington Street", 1925-1946, source "City or Business Directory"). The proprietor's own entry (354846, Gustave Wittmayer) gives 156 Rivington 1925-1945 and 158 Rivington 1946-1957: a one-year disagreement between the two entries, unexplained. |
| Newman Studio, 152 Rivington St | not found at this address | catalogue has a Samuel Newman at other addresses 1888-1922 only |
| H. Tarr, N.Y. | partial, identity unproven | catalogue entries for "Halley Tarr" (1906), "H. Tarr" (1912), "H. Tarr Co., Inc." (1932) at other addresses |
| Ferrara Studio, 2110 Third Ave | not found | |
| Village Photographers, 75-51 Metropolitan Ave | not found | exchange-name evidence only, unverified |

- **Lane result: fails its criterion** (1 of 5 studios bounded; 3 were required). Negative within
  scope: one free online catalogue plus open web pages; original city directories were not searched.
- The one bound is usable: a print with the Gus Studio / 156 Rivington imprint was made 1925-1946
  (1925-1945 on the stricter entry). No agreed gold inscription exists on that photo to compare.
- The blind readers transcribed two of the five imprints on their own (reader B: Village
  Photographers with the TW 4-7799 number; the Third Avenue "M. Vaccaro, Prop." embossing), and both
  readers saw the partly legible "H.Ia.. N.Y." signature. Agreement on imprints will be re-counted in
  the final reading pass.
