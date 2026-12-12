# R11 · Verification under a periodic print screen

**Development study.** The [earlier analysis](../phase8/B2_MECHANISM.md) attributed
234 of 250 net lost accepts under combined damage to crossings of the decision
cutoff on trials that were acquired in both conditions. That result left the
source of the crossings unresolved. Here the question is whether selectively
attenuating two periodic components of a simulated print can recover correct
decisions at a fixed operating point. A competing explanation is that any
smoothing of the same probes would work as well.

The preregistration was recorded before development extraction. Its SHA-256 is
`19f8545173c66759df375870cb51ad1bfa06e295c6b0eb36dc13cf10d8328fd4`.
This document summarizes that protocol and describes the aggregate replay.
The experiment uses no previously sealed split, retraining, fitted embedding
transform or additional enrollment.

## Sample and conditions

We acknowledge M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024),
[HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505).
Noncommercial research only. No data redistribution. The 102 development
lineages are synthetic. The edits target G0 through G4, respectively ages
13–16, 10–13, 7–10, 4–7 and 1–4. These labels describe generator settings.
No real age progression, family relationships or historical archive data
enter the measurements. Selection for quality, generator effects and
unverified upstream training consent limit generalization.

Each lineage has one fixed clean adult reference. Adult controls and all
five edits have two probe slots apiece, 0 and 12. A slot row pools the
five child targets. Every probe is paired with the reference from its own
lineage and each of the other 101 references once. This gives 204 same-lineage
and 20,604 distinct-lineage comparisons per target per condition. The child
total is 1,020 and 103,020. Probes, references and pairs recur across
conditions. The table rows overlap.

Inputs are decoded as RGB, resized to a 256-pixel square with Lanczos if
needed and passed as BGR. [screen.py](screen.py) defines the unaltered clean
control, the new synthetic condition via `screened`, and the two interventions
via `treatments`. Each lineage and slot receives an independently seeded
orthogonal dot lattice shared across its six targets. The print combines
40% blurred binary dots with 60% of the original grayscale image.
This stress model includes grayscale conversion. The clean-to-print gap
therefore cannot isolate a causal effect of the dots alone. All treatment
contrasts compare methods on the same input within a condition.

## Matched acquisition

The fixed CPU buffalo_l detector uses a 640 square and threshold 0.5. It
retries an empty result once with gray padding of 40% of the input width
on each side. Exactly one detection is required. For each input all three
arms use the same detected landmarks, padding and 112-pixel alignment.
Intervention is on the unpadded probe after detection and before the warp.
The reference remains untouched.

* **native** uses the unchanged input.
* **selective** looks for strong, nearly perpendicular spectral peaks of
  similar frequency. It estimates and subtracts their local sine and cosine
  components using only that image.
* **smooth** applies Gaussian smoothing with σ = 1.2 pixels when the same
  peak detector activates. Both methods pass the image through otherwise.

All arms use the same recognizer. Unit-normalized Euclidean distance must
be strictly below 1.2102867584335188 (primary) or 1.1196898003127194
(descriptive). These cutoffs come from clean adult development calibration
at nominal 1% and 0.1% false match rates. Achieved rates can differ.

## Decision fixed before extraction

The primary contrast is selective minus native true accept rate on all
scheduled printed child trials. A missed acquisition counts as an unsuccessful
trial. All differences below are in percentage points. Apply the rules in order.

1. A custody, numerical, schedule, denominator or baseline reproduction
   failure, or genuine coverage below 70% in a pooled two-slot cell, makes
   the result inconclusive. Check clean evaluable totals and genuine accepts
   for each target at both cutoffs.
2. Harm takes priority if conditional printed child false match rate rises
   by more than 0.30, true accept rate falls by more than 2 on clean child,
   clean adult or printed adult probes, any printed child target loses more
   than 5, or the primary interval lies entirely below zero.
3. A development gain requires at least 5, a lower bound above zero, an
   upper bound on the false match increase at most 0.50 and an observed
   printed child false match rate at most 1%. Absent harm, an upper primary
   bound below 5 is a null for useful gain. Other outcomes are inconclusive.
4. The separate claim for selectivity requires at least 2 over smoothing
   on the primary schedule with a lower bound above zero. Failing this
   comparison leaves the added complexity unjustified.

[aggregate.py](aggregate.py) uses 10,000 paired whole-lineage draws with
replacement, PCG64 seed 110612 and lexicographically ordered source keys.
In each draw, a genuine trial receives its lineage multiplicity once. A
distinct-lineage trial receives the product of the two multiplicities.
Replicas of a single lineage never become distinct-lineage comparisons.
Intervals use linear 2.5 and 97.5 percentiles of the draw-specific estimate
or paired difference. They hold cutoffs fixed. They do not account for
selection, calibration uncertainty or simultaneous comparisons. Intervals
of zero width on sparse errors cannot establish zero population risk.

## Reading and checking the tables

[rates.csv](rates.csv) gives counts, percentages and bounds by arm.
[paired.csv](paired.csv) gives first arm minus second in percentage points.
The four discordance columns count genuine gains and losses, then new and
removed false accepts. Columns ending in `_lo` or `_hi` are interval bounds.

| Field | Definition |
|---|---|
| planned_g, valid_g | Scheduled and acquired same-lineage trials |
| planned_i, valid_i | Scheduled and acquired distinct-lineage trials |
| accepts, false_accepts | Accepted same-lineage and distinct-lineage trials |
| tar | Accepts divided by planned_g |
| coverage | Valid_g divided by planned_g |
| fnmr | Rejections among valid_g divided by valid_g |
| fmr | False accepts divided by valid_i |
| fmp | False accepts divided by planned_i |

Run `python -B verify_counts.py` here for a standard-library audit of
clean parity, denominators, point estimates, paired transitions, nested
cutoffs, totals by slot and target, and the decision. It checks interval
bounds for consistency. The aggregate tables alone cannot regenerate
bootstrap quantiles. The trial arrays existed only in memory.

Run `python -B operating_points.py` for the post-hoc interpolation in
[the report](RESULTS.md). It uses only the two saved aggregate points.

Run `python -B -m pytest -q test_print.py` for invented-array checks and
a replay of the published tables. The tests compare the weighted matrix
calculation to [an independent enumeration](enumeration.py) of every
replicated trial. The run used Python 3.11, NumPy 1.26.4, OpenCV 4.10.0,
InsightFace 0.7.3 and ONNX Runtime 1.23.2 on CPU.
