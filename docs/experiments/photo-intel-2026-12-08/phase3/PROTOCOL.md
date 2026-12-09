# PROTOCOL: phase-3 historical-photo research (detection, quality, documentary dating, inscriptions)

Drafted 2026-12-08 19:50 EST by the research lead (Claude Fable 5.2). **Frozen** at the time and
SHA-256 recorded in `PROTOCOL_FREEZE.txt` (from `date` and a hash of this file), before any sample
was drawn, any detector or dating model was run, or any annotator or reader was launched. Anything
decided after the freeze is listed in RESULTS.md under "Deviations" with its reason; thresholds and
metrics below are not changed after the freeze.

What was already known when this was written (recon only, no outcomes): the phase-1/2 reports; the
file and field inventory of the data snapshot; counts per stratum (below); that Apple Vision OCR can
be called locally; that the CORAL date model is an ONNX file in the review worktree. One image
(`02165_p_...`) was opened to see what a Fox scan looks like; it is excluded from every sample.

## 0. Hard limits (apply to every step and every worker)

- Detection, localization, quality and dating only. No face embeddings are computed or read, no
  recognition model is loaded, nobody is named from a face, no label is changed. `embeddings.npy` is
  used only for `bbox`, `filename`, `det_score` and the scalar `quality`.
- Read-only outside `p3/lead/`. No paid API, no production service. CPU jobs run under `nice`, at
  most 4 threads each, at most two heavy jobs at once.
- Working files may contain names as written on photographs. RESULTS.md and LITERATURE.md, which are
  meant for the repository, name only people born more than 100 years ago or with a documented death.

## 1. Sampling frame and denominators

Frame F: image files directly in `raw_photos/` that PIL can open: **1,110** (1,112 image-named files;
2 "back" files cannot be opened and are listed, not sampled). Stored detections: 3,285 rows in
`embeddings.npy`, **3,081** after collapsing byte-identical duplicate boxes within a file.

| Stratum (stored unique faces per file) | Files | Stored faces |
|---|---|---|
| Z (0) | 7 readable (9 listed) | 0 |
| S1 (1) | 484 | 484 |
| S2 (2-3) | 399 | 912 |
| S3 (4-7) | 146 | 739 |
| S4 (8+; max 43) | 74 | 946 |

Collection group by `photo_index.json`: Fox 638, Rhodes 304, not indexed 170. Gemini date labels:
271 (all Rhodes); 204 carry a `visible_text` field (104 non-empty, 100 empty); 67 were re-analyzed
with family-tree context. Phase-2 CORAL years exist for 467 photos (410 Fox).

Fact about the frame, stated in advance: only 7 readable files have zero stored faces. They are
all included (census). No larger pool of face-less photos exists in this snapshot, so the "zero-face"
result will be a small census, not a rate.

All random draws use `random.Random(20261208)` over lexicographically sorted file names, in the
order the samples are listed in this document (one generator per sample, seeded
`20261208 + k`, k = 1, 2, ... in order of appearance).

## 2. E1: face-detection recall against independent box annotations

**Question.** What fraction of the human faces visible in archive images does the archive's stored
detection set contain, and does any detection-only alternative find more?

**Sample D (k=1).** Z: all 7. S1 to S4: 20 files each, simple random within stratum. 87 photos.
**Pilot set (k=2):** 3 further files (one each from S1, S3, S4) outside D, used only to check the
annotation tool and instructions. After the pilot only tool behaviour, instruction wording and batch
size may change; no pilot photo enters any result.

**Blindness.** Two annotators work independently, each a separate set of subagents with no access
to the other's output. They receive only opaque ids (D001...) and a viewer tool that shows the
image with a pixel ruler, zooms, and re-draws the annotator's own boxes. They are never shown
stored boxes, detector output, scores, face counts, strata, file names or collection names, and the
brief forbids opening any other file. Annotator A = Opus 5.5, annotator B = Sonnet 5.5 (different
models so that their errors are less correlated; both are model annotators, not people, and this
limit is reported).

**What is annotated.** Every human face of which at least half is visible, at any size and pose,
as a box `[x1,y1,x2,y2]` in original-image pixels from forehead/hairline to chin and cheek to cheek.
Each face gets `level`: `clear` (eyes and mouth region can be made out) or `hard` (clearly a face or
head seen from the front or side, but features are barely discernible: tiny, heavily blurred, more
than half hidden, or badly damaged); and `kind`: `real`, `pp` (a photograph inside the image: framed
portrait, ID photo on a document, newspaper halftone) or `art` (drawing, painting, statue, doll).
Backs of heads are not faces. Crowds too blurred to separate into individuals are marked as
`ignore_regions`.

**Ground truth (GT).** A and B boxes are matched one-to-one within a photo (greedy by IoU,
IoU >= 0.3). GT sets:
- **GT-primary:** matched pairs of kind `real` or `pp` where both annotators said `clear`. Box = mean
  of the two boxes.
- **GT-all-consensus:** all matched pairs of kind `real` or `pp` (clear or hard).
- **GT-extended:** GT-all-consensus plus single-annotator faces that a third blind adjudicator
  (Opus, shown only the image region with the proposed box, never detector output) confirms as a
  face (`real`/`pp`).
`art` faces and ignore regions are excluded from GT; a detection matching an `art` face or centred
in any ignore region is neither a hit nor a false positive.

**Annotation reliability gate.** Inter-annotator F1 on `real`+`pp` faces (IoU >= 0.3 matching),
before adjudication. If F1 < 0.85, recall numbers are reported but labelled "annotation instrument
unreliable" and no adequacy verdict is given.

**Systems (detection only).**
- A0: the archive's stored boxes (duplicates collapsed). This is the primary system: it is what the
  archive has.
- A: det_10g (SCRFD-10GF), det_size 640, threshold 0.5, re-run (expected to reproduce A0; any
  difference is reported).
- B: det_10g at 1024, threshold 0.5. C: det_10g 640 plus a 2x2 tiled pass (the phase-2 code path),
  threshold 0.5. E: det_500m (buffalo_sc; the ingest "hybrid" detector) 640, threshold 0.5.
- Y: OpenCV YuNet (`face_detection_yunet_2023mar.onnx`), only if the weights can be obtained through
  a sanctioned download and their license is recorded; long side resized to 640, score threshold 0.6
  (and the model zoo's demo default as a second fixed point). If not obtainable: "untested".
- Descriptive only: recall and unmatched detections for A, B, C over thresholds 0.3 to 0.9.

**Metrics.** A GT face is found if a detection matches it one-to-one at IoU >= 0.3 (primary;
lenient on purpose because annotator and detector box conventions differ). Sensitivity: IoU >= 0.5,
and mutual centre containment. Recall is reported (a) pooled over the sample and (b)
population-weighted (stratum weight N_h/n_h, ratio estimator), with 95% intervals from a stratified
photo-level bootstrap (10,000 resamples, percentile). By GT face width (<32, 32-48, 48-96, >=96 px in
original pixels) and by stratum: counts with Wilson intervals, descriptive. Self-consistency
(A re-finding A0) is reported in its own row and never called recall.

**Unmatched detections (precision side, not blind).** Stored boxes in D that match no face of either
annotator (IoU >= 0.3) and are not centred in an ignore region go to a post-hoc checker (Opus) who
sees the region with a box but not which system or score produced it: `face-clear`, `face-hard`,
`art`, `not-a-face`. This is labelled post-hoc verification. Faces found this way do NOT enter the
recall denominators above (that would pool the detector's own output into its ground truth); a
"pooled" recall including them is shown separately as a sensitivity row.

**Pre-registered verdicts.**
- V1 (adequacy of the stored set): "adequate" if population-weighted recall on GT-primary >= 95% and
  the 95% lower bound >= 90%; "inadequate" if the point estimate < 90%; otherwise "inconclusive".
- V2 (alternative config worth adopting): for B, C: paired recall gain over A on GT-all-consensus
  >= 3.0 percentage points with a bootstrap 95% interval excluding 0, AND post-hoc-checked
  not-a-face detections rise by no more than 0.10 per photo. Otherwise "not worth adopting on this
  evidence". For E and Y the same comparison is reported as a loss or gain relative to A.
- V3 (zero-face files): descriptive census: number of GT faces in the 7 files, each listed by kind.

## 3. E2: image quality

**E2a. Does any cheap no-reference metric track blind ratings of face legibility?**
Units: GT-all-consensus faces from E1 (box = annotator mean; if more than 400, a random 400, k=3).
Each face is cropped with a 25% margin and shown on contact sheets (fixed display height) to two
independent raters (Opus, Sonnet) who see no metric value, detector score, or found/missed status.
Rating 1-5: 5 sharp, fine detail; 4 good, slight softness; 3 features visible but soft, grainy or
partly damaged; 2 features barely visible; 1 face-shaped blob. Plus tags (blur, low-resolution,
grain/halftone, damage over face, exposure, occlusion, profile).
Candidate metrics on the same crop: face size sqrt(w*h); Laplacian variance at native resolution;
Laplacian variance and Tenengrad after resizing to 112x112; RMS contrast; for faces the stored set
found: `det_score` and the stored `quality` scalar. BRISQUE/NIQE/CLIP-IQA only if a library and
weights are available without bypassing a restriction; otherwise "untested".
- Reliability gate: inter-rater Spearman rho >= 0.60; otherwise the rating instrument is unreliable
  and E2a is inconclusive.
- A metric is **validated for triage** if Spearman rho with the mean rating >= 0.60 and the bootstrap
  95% lower bound (photo-level resampling) >= 0.50; **rejected** if the upper bound < 0.40; otherwise
  inconclusive. The best pair of metrics combined by rank-average is reported as exploratory.
- Does quality predict a miss? AUC of mean rating (and of each metric) for "missed by A0" among
  GT-all-consensus faces, reported only if at least 15 faces are missed; otherwise counts only.

**E2b. Is the phase-2 pixel colour flag accurate?** Sample C (k=4): compute the phase-2 flag
(colorfulness >= 20 and hue spread >= 0.15 on a 256 px thumbnail) for all of F; draw 60 flagged
"colour" and 60 flagged "monochrome" at random. Two blind raters (Opus, Sonnet) label each photo from
a 9-up contact sheet: `bw` (neutral monochrome), `toned` (sepia or other single-hue monochrome,
including yellowed prints), `colour` (photographic colour, faded or not), `tinted` (hand-coloured
monochrome), `other` (document, newsprint, mixed). They see no flag and no date. Reference = labels on
which both raters agree; disagreements are reported and excluded. Reported: precision of the flag
(P(reference colour | flagged colour)), population-weighted recall and false-positive composition,
Wilson 95% intervals. The flag is "usable as a colour filter" if precision >= 90% (lower bound >= 80%)
and weighted recall >= 80%; "not usable" if precision < 80%; otherwise inconclusive.

## 4. E3: documentary dating

**E3a. Blind documentary-date gold set and validation of the date estimates.**
Reading pools (k=5..8 in this order):
- P-G: all 104 Gemini-labelled photos whose stored `visible_text` is non-empty (census).
- P-G0: 30 random of the 100 Gemini-labelled photos whose `visible_text` field is present and empty.
- P-F: Fox-group photos flagged by an offline triage (Apple Vision text recognition on the full
  image; flagged if a recognized string contains a 4-digit year 1850-2029, a month name or 3-letter
  month abbreviation next to a number, or a numeric date pattern); 50 random of the flagged (all if
  fewer). P-F0: 30 random unflagged Fox photos (to estimate what the triage misses).
- P-U: photos outside the Fox group and outside P-G/P-G0 flagged by the same triage; 30 random (all
  if fewer).
The triage is a selection tool only; its output is not shown to readers.

**Blindness.** Readers get opaque ids (R001...) and a viewer (full view, zoom, contrast enhancement,
rotation). They never see Gemini or CORAL output, stored visible text, triage output, file names,
collection names, pools, or each other's readings. Reader A = Opus 5.5 reads every pool photo.
Reader B = Sonnet 5.5 reads every photo for which A reported any text or date evidence plus a random
25% of the rest (k=9), in shuffled order without being told which is which.

**What readers record.** Every piece of visible writing or print (verbatim transcription, kind,
legibility); for full-page documents only headings, date-bearing lines and photographer imprints;
each explicit date with class (inscription, stamp or camera imprint, compiled caption, dated document,
dated object in the scene), verbatim text, year/month/day as read, and bound type (exact,
on-or-before, on-or-after); and `photo_year`: the documentary year of the photograph, only when the
evidence dates the photograph itself to a year, else null. Readers are told not to estimate from
clothing, print style or faces, and not to name anyone from a face.

**Gold tiers.** `agreed`: both readers give the same non-null `photo_year` (primary gold).
`adjudicated`: readers differ, or one is null and the other not, and a third blind reader (Opus,
shown the image and the two candidate readings but no model estimate) decides (secondary; never
merged into the primary numbers). Reader agreement itself is a result: share of double-read photos
with identical `photo_year` (including both null), and Cohen's kappa on "has a documentary year".

**Estimates validated.** (i) CORAL `expected_year`, recomputed locally with the repository's ONNX
file and documented preprocessing (reproduction of phase-2 values on overlapping photos is checked
first). (ii) Gemini `best_year_estimate` and `probable_range` as stored.
Stratifiers fixed now: CORAL results are split into photos with a Gemini label (the CORAL training
labels came from Gemini, so these are presumed in-sample) and photos without (presumed out-of-sample).
Gemini results are split by `reanalyzed_with_gedcom`, and carry the caveat that Gemini could read the
same inscription, so they measure reading-plus-estimation, not visual dating.

**Metrics.** Signed error (estimate minus gold year): median, mean, MAE, share within 5 and 10
years; Gemini range coverage; bootstrap 95% intervals (photo level). OLS slope of estimate on gold
year (a slope well below 1 is regression toward the middle).
- H-bias (the phase-2 claim that CORAL pulls toward mid-century): **confirmed** if mean signed error
  is > 0 for gold years before 1935 AND < 0 for gold years after 1960, both bootstrap 95% intervals
  excluding 0, each bin n >= 8; **contradicted** if either bin (n >= 8) has an interval excluding 0 in
  the opposite direction; otherwise **inconclusive**, with the n that was available.
- Fitness for display: an estimator is "usable as a displayed estimate" if MAE <= 7 years with the
  95% upper bound <= 10 (n >= 20); "not usable as a point estimate" if the MAE lower bound > 10;
  otherwise inconclusive.
- Split-conformal intervals are computed only if the out-of-sample `agreed` gold set has n >= 60;
  otherwise "not attempted (n)".

**E3b. Colour shortcut probe on CORAL (local compute).** Photos: sample C from E2b restricted to
photos both raters labelled `colour` (set K) and both labelled `bw` or `toned` (set M).
Transformations: G = luma grayscale replicated to 3 channels; S = G with a fixed sepia matrix.
Outcome: paired shift in CORAL expected year (unrounded), transformed minus original.
- **Shortcut confirmed** if on K the mean shift under G is <= -5.0 years, bootstrap 95% upper bound
  < 0, Wilcoxon signed-rank p < 0.01, n >= 30. **Rejected** if |mean shift| < 2.0 years and the 95%
  interval lies inside (-5, +5). Otherwise "partial/inconclusive" with the measured size.
- Controls: shift under G on M (expected near 0) and under S on both sets, reported with intervals.
- Restated phase-2 claim on a validated flag: share of rater-confirmed colour prints with CORAL year
  before 1955 (Wilson interval), descriptive.

**E3c. Studio active-year bounds (web research, delegated).** Inputs: imprints verified in phase 2
(Newman Studio, 152 Rivington St; Gus Studio, 156 Rivington St; H. Tarr, N.Y.; Ferrara Studio, 2110
Third Ave, M. Vaccaro prop.; Village Photographers, 75-51 Metropolitan Ave, Middle Village) plus any
imprint both blind readers transcribe identically in E3a. A studio is "bounded" only if a cited
source that the worker actually opened (directory scan, catalogue entry citing directories, dated
advertisement, trade listing) gives years at that address, with URL and quoted passage. Lane succeeds
if >= 3 studios are bounded; each bound is then compared with any gold inscription on the same photo
(contradictions listed). I re-open at least two cited sources myself.

## 5. E4: inscription and document-text extraction

Gold text = text items from E3a on which the two blind readers agree: normalized (lowercase,
a-z0-9 only) exact match = **exact-agreed** (primary); normalized edit distance <= 0.2 of the longer
= **near-agreed** (secondary; reader A's string is the reference). Items only one reader reports are
counted and excluded.
Systems: Gemini stored `visible_text` (P-G and P-G0 only; no new call); Apple Vision on the full
image (all pools; accurate level, language correction off, orientations 0/90/270, all orientations'
strings concatenated: no oracle choice).
Metrics, per gold item against a system's whole output (best-substring edit distance, as in phase 2,
stated as generous): pooled CER with photo-level bootstrap interval; share of items with CER <= 0.1;
**date-token recall**: share of agreed date evidences whose every digit group appears in the system
output; text-presence recall: share of photos with at least one agreed item for which the system
output is non-empty; and for P-G0, the share of photos where both readers found agreed text although
Gemini's field is empty.
- A system is "reliable for date tokens" if date-token recall >= 90% with lower bound >= 80%;
  "unreliable" if < 75%; otherwise inconclusive. Same thresholds for text-presence recall as a
  lead-finder.
Not tested here (stated in advance): open VLM OCR models and any paid API; they are covered in the
literature review only.

## 6. Literature and licenses (delegated, then checked)

Workers must open primary pages (arXiv/DOI/publisher, official repository LICENSE or model card) and
quote the license sentence with URL and access date; anything not opened is marked UNVERIFIED.
Scope: face detection on historical/small/degraded faces and the licenses of SCRFD/InsightFace
weights and alternatives; no-reference and face image quality assessment; photo dating from images;
OCR/HTR for inscriptions including open VLM OCR. I re-open the license sources for the production
detector and for every model recommended in RESULTS.md.

## 7. Reporting rules

- Every rate carries its numerator, denominator and a 95% interval; subgroups under n = 8 get counts
  only. Negative findings are limited to what was tested (this archive, these samples, these model
  annotators and readers).
- "Recall" is used only against the independent annotations; re-finding stored boxes is
  "self-consistency".
- Model annotators and readers are not humans. Where the owner's eye is the only real arbiter, the
  result says so.
- WORKERS.md records each delegated task, the model requested, what came back and how it was used.
