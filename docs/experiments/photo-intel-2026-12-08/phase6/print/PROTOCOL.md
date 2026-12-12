# Whole-image agreement after geometric verification

Research only. Test whether intensity agreement across an aligned exposure removes template and same-occasion false flags without losing too many rescans. The comparison unit is two complete images. Never infer who appears, alter records or infer archive recall. A flag can only recommend human inspection.

## Frame and independence

Recreate the Phase 5 index from read-only top-level originals in its sorted order. Preserve its Python Random seed 20261212 for the rescan sample and transforms and 20261213 for 3,000 distinct random pairs, grayscale decoding, 150 synthetic transforms, joint candidate generation and exclusions. Run its actual M2 verifier and M3 rule (M2 plus at least 250 inliers and hash distance at most 14). Check the 134 nonidentical M2 flags and the original control selection against the private receipts. Any mismatch in the frame stops inference until reconciled.

Use only 60 prior candidate judgments for calibration. Hold out all 74 previously unreviewed candidate pairs. Before looking at images, pair keys show 38 touch neither development endpoint. Of these, 36 are disconnected from all development edges in the graph of 134 flags. Report both subsets. Pairs and shared files can be dependent. The synthetic controls are previously measured comparators, never calibration data.

## Fixed candidate

Apply the following check only to M2 flags, in the original pair order.

1. Refit the Phase 5 homography, preserving feature settings and ordered matches. Resize to at most 800 pixels on the longer side. Bilinearly warp the first image to the second. Missing or invalid geometry scores zero.
2. Blur both in target coordinates with a 7 by 7 Gaussian, sigma 1.2. Use non-overlapping 32-pixel square tiles centered by flooring half the unused margin on each axis. Require the entire tile plus five pixels of halo inside both valid domains. Retain tiles with population standard deviation at least 5 gray levels on either unshifted side.
3. Take maximum signed zero-mean normalized cross-correlation over integer shifts of the second tile up to two pixels on each axis. A comparison with either standard deviation below 2 contributes zero. If fewer than eight tiles survive, score zero. Otherwise let L be the mean of the lowest ceiling(n/10) correlations and M the median. Score equals (2L + M)/3 clipped to [0, 1].
4. Development grid from 0.05 through 0.95 in increments of 0.025. Keep scores at or above threshold. Among thresholds with at least 15 retained and at least 95% observed development precision, maximize true positives, then minimize false positives, then use the lowest threshold. If none qualify, maximize F1, then true positives, then lowest threshold. Commit this selection algorithm and the resulting threshold before releasing reader outcomes. Do not change it based on synthetic scores, controls or held-out results.

## Independent truth

Mix the 74 with ten distinct pairs from the Phase 5 random controls and six from its close rejected pool. Exclude prior reader pairs, all 134 flags and duplicates. Select in that order from canonically sorted pools with Python Random(20261217). Shuffle order and sides with packet seed 26121791. JPEG quality 94, three pairs per sheet, long side at most 1600 px. Show neither filenames, method scores nor group. Two independent blinded readers per pair (fresh Sonnet and Opus) choose SAME_PRINT, SAME_SITTING, DIFFERENT or UNSURE. SAME_PRINT means same underlying exposure or image through cropping, scan, compression or tone changes. Different exposures at one occasion do not qualify. Do not use identities or transcribe text.

Only SAME_PRINT votes from both primary readers make a positive. A third independent Gemini reading is for sensitivity only. Report two-of-three majority counts and all three binary pairwise kappas if complete. No secondary reading enters the decision. Disagreement and abstention count against precision. Missing, duplicate or foreign IDs invalidate a read. Report binary agreement, Cohen's kappa, control results, baseline and candidate precision and recovery among these 74. Report disagreements separately. If either full read is unavailable, report incomplete evidence without adoption.

## Decision and uncertainty

Use two-sided Wilson intervals with z = 1.959964 for proportions. Resample whole components of the flag graph containing held-out pairs with replacement 10,000 times using NumPy PCG64 seed 20261218. Report percentile 95% intervals for precision and paired change from M2. Count undefined draws separately. These intervals describe repeated samples of similar pairs, not uncertainty from reader bias.

ADOPT only as an offline review aid if **all** hold.

- At least 15 retained held-out flags, at least three consensus positives and precision Wilson lower bound at least 0.80.
- Retain at least 75% of held-out consensus positives and achieve point precision at least 0.80 on at least ten retained endpoint-disjoint pairs.
- At least 135 of 150 synthetic rescans retrieved and retained. Zero flags in the 3,000 original random controls. No random reader control with consensus SAME_PRINT.

Apply these criteria to all systems. If the held or disjoint flag denominators are below 15 or 10 respectively, omit the corresponding precision check. If no held consensus positive exists, omit recovery. Report these insufficient denominators as UNDERPOWERED when no other criterion fails. Three positives are required whenever 15 or more flags survive. Otherwise REJECT if any criterion fails. Evaluate all 74 even if a control fails. Selection conditional on M2 cannot discover its misses. The control transform distribution cannot stand in for real archive duplicates.
