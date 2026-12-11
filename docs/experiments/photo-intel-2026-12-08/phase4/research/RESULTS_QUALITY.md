# Legibility on previously unrated photographs

**Use resized sharpness for research triage of stored crops.** It met the threshold on the held-out sample. Do not remove crops or use the result to infer which missed faces are legible. A single large group photo strongly affected the earlier development study.

## Decision

The two independent model readers rated all 240 crops from 150 photographs. Their rank correlation was .869 [.827, .904], clearing the .60 reliability requirement. The preselected primary metric was Laplacian variance after resizing to 112 × 112. Its correlation with mean legibility was **.768 [.689, .829]**, above both decision thresholds (.60 for the point estimate, .50 for the lower endpoint).

| Measurement | Held-out Spearman rho [95% interval] | Decision |
|---|---|---|
| Laplacian variance at 112 × 112 | .768 [.689, .829] | Meets triage threshold |
| Geometric mean of width and height | .571 [.455, .670] | Inconclusive |
| Average of size and resized sharpness ranks | .745 [.661, .811] | Meets triage threshold |
| Detector score | .216 [.076, .354] | Reject |
| Stored quality | .067 [−.069, .202] | Reject |
| Laplacian variance at native resolution | .187 [.038, .330] | Reject |

Every row has the same 240 crops and 150 photos. An upper bound below .40 rejects a metric. Two measures cleared the threshold. Their difference was not a prespecified comparison. There is no calibrated pass/fail cutoff for an individual crop.

## What was measured

The [held-out protocol](PROTOCOL_P4.md) sampled 60 stored boxes from each of four strata with at most two per photo. The first stratum supplied 60 photos and the other three supplied 30 each. Each crop had a 25% margin, an opaque code and fixed display height. The 20 metadata-free sheets carried 12 crops each. The two arms independently rated visible detail from 1 (indistinct) to 5 (sharp). Neither saw filenames, scores or other ratings.

**Deviation.** Independent Gemini 4 Neon and Astra readers replaced the original Opus and Sonnet pair. Both arms used the recovered scale and tag list. All 240 codes occurred exactly once per arm. The target is what these readers could see. Sheet layout, resampling and correlated reader errors may affect the result. Twelve photos also appeared in the localization study. Distinct tasks on common material cannot establish independent replication.

The 95% percentile intervals come from 10,000 photo resamples within strata, seed 20261210. A sampled photo contributes every eligible crop on each draw. Ties receive average ranks. The combined predictor re-ranks its components and their mean in each resample. The distribution deliberately balances strata, so the estimates do not convey the archive frequency of poor images.

## Why this differs from the earlier report

The [corrected development result](QUALITY_CORRECTION.md) includes 294 consensus faces across 45 images, of which 95 lacked stored matches. The held-out draw starts with stored boxes. Those differing eligibility rules matter. On the corrected development sample the resized metric was inconclusive, and the stored score among the 199 eligible matches was also inconclusive. This new held-out test rejects the stored score for triage of detected crops.

Exploratory pooling of both phases yields resized sharpness .534 [.344, .776] on 534 crops from 195 photographs and stored quality .162 [−.025, .338] on 439 crops from 190 photographs. These heterogeneous results support keeping the use narrow. No model, label, queue or website behavior changed.
