# Whole-image transfer after a simulated oblique rescan

## Question and scope

Can a scale-normalized SIFT descriptor improve the accuracy of transferring all four corners of a rescan to an already supplied original, compared with phase-five ORB? The primary hypothesis is a gain of at least ten percentage points under severe degradation. This is a local, non-biometric registration experiment. No subject labels, landmark coordinates, external services or archive modifications. ADOPT would justify further offline evaluation only.

## Sampling and isolation

1. Reconstruct the phase-five sorted list of top-level regular image paths with case-insensitive suffix in .jpg, .jpeg, .png, .tif, .tiff. Reproduce its 150 synthetic sources via Python Random(20261212).sample(paths, 150) **before** the decode filter. Remove those and every endpoint of the 134 real M2 flags in the saved phase-five run. This excludes their entire connected components. Require 134 distinct unordered pairs with all endpoints present. No reuse of phase-five synthetic queries.
2. Shuffle the remaining sorted paths with Python Random(2026121301). In order, decode using OpenCV grayscale from bytes, skip decode failures, duplicate file SHA-256s and images shorter than 240 pixels on either axis after the phase-five resize. Preserve native size up to 800 pixels on the long side, otherwise round both scaled dimensions to nearest integers with Python round and use INTER_AREA. This resulting 8-bit reference is the source of every query.
3. Reserve the first 24 eligible distinct originals for software checks only. The next 160 are held out. No tuning or pilot-based threshold selection. Two positives and one distinct-file null per held-out source. Use the next reference in circular held-out order with the current severe query for the null. These are presumptive unrelated controls, with no claim that all latent duplicates were removed. Keep all keys, per-source records and transform coordinates private.
4. If fewer than 184 eligible originals exist, report UNDERPOWERED and do not substitute other data. Invalid input inventories, unexpected execution errors and incomplete runs have no verdict pending correction or completion. No early positive stopping.

## Known geometry and degradation

For held-out index i (0 through 159) and condition j (0 light, 1 severe), use a new NumPy Generator(PCG64(2026121400 + 2i + j)). All draws are independent and uniform over the ranges below, continuous half-open unless noted. Reference pixel centers span [0,w−1] × [0,h−1]. Write d=(w−1,h−1).

| Draw in order | Light | Severe |
|---|---:|---:|
| Common retained side fraction f | 0.86–0.94 | 0.54–0.68 |
| Absolute rotation, degrees | 1–4 | 12–22 |
| Sign, integer draw from {0,1} mapped to −1,+1 | both | both |
| Four (x,y) jitter vectors, component bounds | ±0.012 | ±0.045 |
| Two center-placement fractions | 0–1 | 0–1 |
| Query dimension multiplier q | 0.80–0.95 | 0.68–0.82 |
| Gamma g | 0.90–1.10 | 0.70–1.35 |
| Contrast c | 0.92–1.08 | 0.75–1.25 |
| JPEG quality, integer inclusive | 78–92 | 45–70 |

Start with corners (−½,−½), (½,−½), (½,½), (−½,½), in that order. Multiply componentwise by f × d, rotate in pixel coordinates using the ordinary two-dimensional rotation matrix, then add jitter multiplied componentwise by d. Uniformly shrink the resulting quadrilateral by min(1, dₓ/spanₓ, dᵧ/spanᵧ). Subtract the resulting per-axis minima, then translate by the placement fractions times the remaining slack on each axis. This keeps all four corners visible. The geometry, including any shrinkage, is fixed before either fit.

Query width and height are round(qw), round(qh). Map the four source points to the query's four extreme pixel centers in the same order using OpenCV getPerspectiveTransform with float32 points. Warp the reference with bilinear interpolation and replicated edges. On intensities v apply 255 × clip(((v/255)^g − 0.5)c + 0.5, 0, 1) in float64, truncate to uint8, then JPEG encode and decode grayscale. The source quadrilateral is the ground truth. Keep derivatives in memory only.

## Executed methods

Use one OpenCV thread, disable OpenCL and set OpenCV RNG seed 20261213 before each fit. Register the full reference to the query. Execute both systems for every pair, with no retrieval filter.

- **Baseline** uses the phase-five ORB estimator with 1,500 features, brute-force Hamming matching and its original geometric gate.
- **Candidate** uses OpenCV SIFT with 1,500 features and default remaining parameters. Divide each descriptor by its L1 norm (floor 1e−12), take the componentwise square root and match by brute-force L2 distance. This is a comparison of two complete descriptor pipelines.

For both systems, require at least eight keypoints on each side and eight matches after a strict first-to-second distance ratio below 0.75. Use OpenCV findHomography with RANSAC at 5 query pixels and remaining defaults. Accept a finite invertible fit with at least 40 inliers, fraction at least 0.30 and absolute determinant of its upper-left 2×2 block in [0.2, 5]. An absent fit, deficient evidence or undefined inverse corner mapping is an abstention. No threshold search.

## Scoring and decision

Map the four query corners back using the estimated inverse. Take the maximum Euclidean discrepancy from the four known source corners and divide by hypot(w−1,h−1). Success requires **all four** within 0.01, inclusive. Abstentions count as failures. For each condition and method report counts of successes, abstentions and accepted failures out of 160. Report median and p90 maximum errors using nearest ranks ceil(p × n), with abstentions at positive infinity, and separately among returned fits. Explicitly mark infinite or unavailable quantiles. Report accepted nulls out of 160 regardless of their apparent precision. Include two-sided Wilson 95% intervals (z=1.96) on success and null acceptance rates.

Use the same 10,000 resamples of 160 held-out original indices, drawn with replacement using NumPy Generator(PCG64(2026121500)), for both methods and both conditions. Compute paired differences in unconditional success (candidate minus baseline) for each resample. Report two-sided percentile intervals at 2.5% and 97.5% with linear interpolation. The severe comparison is primary. The light condition is a guardrail. No pooling of queries or inference about retrieval or real-world rescan prevalence.

ADOPT only if all five conditions hold using unrounded values. Severe candidate success count minus baseline success count is at least 16. The severe paired lower confidence bound is strictly positive. Light candidate success count is at most four below baseline (a loss of at most 3 percentage points). Severe candidate success count is at least 120. The candidate accepts zero of 160 nulls. Otherwise REJECT on a complete run. Zero observed nulls would still have a positive upper confidence bound.
