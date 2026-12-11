# Can a directional edge score reject misleading sharpness?

## Decision frozen before sampling on December 11

The [previous held-out study](RESULTS_QUALITY.md) showed that Laplacian variance after resizing was useful for ordering stored crops. Fine scanning patterns, grain and sharp borders could still make a poor crop look good to this statistic. The earlier gradient energy trial and size composite did not resolve that question.

Compare L, the exact resized statistic, with G, a score for persistent, locally aligned edges. [Zhu and Milanfar](https://users.soe.ucsc.edu/~milanfar/publications/conf/qomex_zhu.pdf) motivate studying the two local gradient strengths under blur and noise. G is our simpler variant using their squared difference, averaged over all valid windows. Lines in screens, scratches, edges of clothing and high contrast are plausible failure modes. [Local phase coherence](https://eceweb.uwaterloo.ca/~z70wang/publications/TIP_LPCSharpness.pdf) offers another route but would introduce more filter and scale choices. A fitted regressor would also require an independent development sample.

Use no new model or copied algorithm code. The CPU implementation uses [OpenCV 4.5 or later](https://opencv.org/license/) under Apache 2.0. No training, face matching or identity fields. Evaluate visible detail only.

## Sampling and controls

* Exclude all source filenames from the recovered D, pilot, H and reserve, documentary pools and previous quality draws. Exclude unreadable or EXIF-rotated files. Discard duplicates using whole-frame 256-bit horizontal difference hashes, Hamming distance ≤6 to an excluded or earlier frame. Very different rescans may survive. Prior metadata scans do not constitute visual ratings.
* Seed Python Random with 20261211. Sort by source filename, choose one stored box per eligible photograph, use the previous 25% margin and resize grayscale to 112 square. No reviewing pixels to select cases. L is the variance of the 4-neighbor Laplacian. For G, smooth at σ=1, apply 3×3 Sobel derivatives and compute each valid 7×7 mean gradient outer product. Take the mean eigenvalue gap. Record trace and smoothed L as ablations.
* Reserve 24 shuffled cases as random controls. On the rest, pair discordant L and G rankings, within the same octave of geometric mean box size. Both scores must separate the crops by at least 10 percentile points, with at least one crop in the upper half of L. Shuffle eligible edges, take up to 72 without replacement. No refill. Add 12 hidden repeats of unique cases. Shuffle opaque codes for rating. At most 180 views per reader.
* On controls, blur at σ=1.5 and then add seeded Gaussian noise of SD 8 on the 0–255 scale. Report how often a degraded crop outscores its own original. Separate artificial robustness from real ratings.

## Primary endpoint

Two independent contexts rate each crop on the existing 1–5 scale with degradation tags, without seeing scores, strata or pairings. First codes only. Require at least 10 of 12 repeats within one point per reader and rank agreement ≥.60 between arms on first codes. Failed checks imply descriptive results only. Report each arm separately as a sensitivity analysis.

Among untied pairs by mean rating, count G wins and compute a two-sided exact 95% binomial interval. Require ≥36 untied pairs, ≥60% wins and lower bound above .50 for further validation. With enough pairs an upper bound below .60 rules out the target in this sample. Otherwise the trial is inconclusive. Count all ties. Intervals describe these selected comparisons under independent photo pairs, with no archive-wide extrapolation.

Secondary analyses compare the smoothing controls on these same pairs, separate cases where only one side has grain or damage flagged by either arm and report clean and both-tagged pairs. No texture-specific claim below 20 untied one-tagged pairs. No change to labels or queues.
