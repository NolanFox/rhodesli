# Routing whole scans to document review

Can layout cues increase document capture over a tonal filter while protecting ordinary photographs? A diversion only recommends a separate offline review. No record or original changes. No recognition, transcription, face analysis or image crops.

## Frame and draw

Use sorted regular top-level files with case-insensitive suffix jpg, jpeg, png, tif or tiff. Exclude every endpoint of the 134 distinct real Phase 5 M2 flags, hence all members of every flagged component. Require the flag endpoints to exist. Exclude byte-identical copies of these endpoints and keep the first sorted representative of each remaining SHA-256. Exclude unreadable images. Report exclusions and the eligible population N. Other unrecognized dependencies may remain.

Decode the first frame with Pillow, apply EXIF transpose, convert to RGB and scale with Lanczos to 800 pixels on the longer side. Round each side to nearest integer, ties to even, minimum 1. Let Y be OpenCV RGB-to-gray, and C the mean pixelwise maximum minus minimum RGB channel on 8-bit values. The executed tonal baseline is T = fraction(Y ≥ 185) × max(0, 1 − C/80).

Rank by descending T with ties in ascending file order. The high-tone stratum is the first ceiling(N/4) and the rest form the low-tone stratum. This ranking determines sampling only. Within high then low, shuffle with one Python Random stream seeded 20261221. In each take 24 development, then 72 held-out, then two additional controls. Abort as UNDERPOWERED if either stratum has fewer than 98 files. Each test unit has marginal inclusion probability 72/N_h and weight N_h/72, where N_h is that stratum's size. Development uses 24/N_h and N_h/24. Both estimates target the eligible frame. Files and exact duplicates never cross sets.

## Fixed candidate

Use dark ink from OpenCV Gaussian adaptive threshold on Y, inverted binary, window 25 and C = 15. For each of the unrotated and 90-degree clockwise ink masks of size H by W, compute the following with rectangular kernels and default OpenCV borders. Use 8-connected foreground components.

1. Retain components of area 5 to 900 pixels, width 2 to 40 and height 3 to 40, inclusive. Close their union with a 21 by 3 kernel (width by height). Count components of this result with width ≥ 0.20W, height 5 to 48 inclusive and width ≥ 3 × height. The text-line feature L is the larger count across orientations divided by 6 and capped at 1.
2. Open the original ink mask with a horizontal kernel of width max(12, ceiling(0.22W)) and height 1. Sum foreground pixel counts from both orientations, divide by 1.5 × (original width + original height), and cap at 1 to obtain rule support R.

The structure candidate is S = 0.25T + 0.55L + 0.20R. No features or weights are fitted. Neither classifier sees paths, group labels, metadata or prior judgments.

## Independent truth and threshold lock

Mix 48 development and 144 held-out images with two presentations apiece of the four additional controls. Use the common singles packet generator, Python Random seed 26122191, JPEG quality 94, four images per sheet, sheet long side at most 1600 pixels. All 200 IDs are opaque. Keep input records, keys, scores, membership and individual readings private. Only sheets and identical instructions go to independent readers. Controls measure within-reader repeatability and are excluded from every accuracy estimate.

Two fresh independent readers, Claude Sonnet and Claude Opus, classify the whole image. PHOTO means the photographic scene or print dominates. DOCUMENT_OR_FORM means a document, form or text-bearing page dominates, including a form with an attached photo. OTHER includes blank backs and nonphotographic material without a dominant document. UNSURE means insufficient evidence or ambiguity. No names, text copies or identity judgments. Require one valid label per requested ID with no foreign IDs or duplicates. Incomplete primary readings block a decision.

Use exact primary agreement on DOCUMENT_OR_FORM for a document and exact agreement on PHOTO for an ordinary photograph. All other outcomes, including disagreements, count against diversion precision if flagged. They enter neither class-specific denominator. Report the four-way cross-tabulation and unweighted Cohen's kappa. When a complete independent Gemini read exists, report two-of-three majorities with no majority assigned UNSURE and all three pairwise kappas. This sensitivity analysis cannot affect the lock or decision.

The coordinator releases only the 48 development IDs and their two primary labels before the lock. For each score separately, flag values ≥ threshold. Search j/40 for integer j from 0 through 41. The last threshold diverts nothing. Among rules with weighted development photo false diversion ≤ 0.05, maximize weighted document capture, then precision (zero for no flags), then minimize false diversion, then choose the largest threshold. Use exact count arithmetic. No development documents or no development photos means UNDERPOWERED with both thresholds set to 41/40. Commit code and selected thresholds before the coordinator releases test outcomes. Never retune after the lock.

## Estimation and decision

On held-out files, report raw counts and weighted proportions. Precision is diverted documents divided by all diversions. Capture is diverted documents divided by all documents. Photo false diversion is diverted ordinary photos divided by all ordinary photos. Report S minus T for each. Use 10,000 paired stratified bootstrap replicates with NumPy PCG64 seed 20261222, independently resampling 72 test records with replacement per stratum, high then low. Use 2.5th and 97.5th percentiles with linear interpolation. Omit undefined ratios per metric and count them. Intervals are conditional on the locked thresholds and reader definition.

A bootstrap with no observed errors can falsely report certainty. Also report two-sided Wilson intervals for each single rate with z = 1.959964 and effective denominator (sum w)² / sum(w²) among denominator records. These are approximations. For candidate precision use the smaller lower bound of bootstrap and Wilson. For candidate photo false diversion use the larger upper bound. The baseline and candidate are both selected at the 5% development ceiling. Never reselect a baseline on held-out outcomes.

ADOPT S for offline evaluation only if at least 15 actual held-out diversions, precision lower bound ≥ 0.80, ordinary photo false diversion upper bound ≤ 0.05, point document capture ≥ 0.50 and paired capture gain lower bound > 0. Classify as UNDERPOWERED if development lacks either class, test lacks either class, S flags fewer than 15 or fewer than 9,500 valid replicates remain for any required bound. Otherwise any failed criterion means REJECT. Report baseline results even when the candidate fails. No conclusion extends to flagged components, unreadable inputs or archive-wide recall.
