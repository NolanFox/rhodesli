# R13 · A teenage reference improved matched-rate acceptance, with uncertain false-match costs

**INCONCLUSIVE under the preregistered rule.** At a matched 1% false
match rate, adding a synthetic teenage reference raised child acceptance
from **439 to 500 of 544**. Adding a second adult reference yielded 436.
The extra teenage view helped on this synthetic development cohort. With
independently calibrated cutoffs, however, **false matches rose from 322
to 391 of 36,448**. The upper bound on that increase was **+0.858
percentage points**, above the prespecified +0.50 limit. Retain the
single-adult baseline pending independent evidence.

| Assessment at exactly 1% false matches | Correct / scheduled | True accept rate | Paired change vs one adult |
|---|---|---|---|
| One adult (A) | 439 / 544 | 80.70% | Reference |
| Two adults (D) | 436 / 544 | 80.15% | −0.55 pp [−3.49, +2.02] |
| Adult and teenager (T) | 500 / 544 | 91.91% | +11.21 pp [+5.33, +17.65] |

At the same false-match rate, T outperformed D by **11.76 points**
[+6.62, +18.38]. T recovered 65 correct decisions and lost four against
A. It recovered 64 and lost none against D. All three arms acquired every
assessment trial. The matched comparison therefore measures a change in
discrimination in this sample with reference count controlled by D.
The preregistered claim of a teenage-specific advantage also required
reliable calibration transfer. That requirement remains unmet.

## What happened when the cutoffs were frozen

We set one distance boundary per method using the same 34 calibration
lineages, targeting 1% child false matches. We froze all boundaries before
processing the other 68 lineages. These 68 are a disjoint assessment
partition within a previously studied development cohort.

* **Genuine trials.** Compared with A, T recovered 68 accepts and lost four.
  The change was +11.76 points [+4.78, +20.41]. T also exceeded D by
  12.13 points [+5.51, +20.59]. The point estimate was positive on both
  slots and all four child target groups.
* **False matches.** T introduced 169 and removed 100 relative to A. The
  achieved child false match rate (FMR) moved from 0.883% to 1.073%,
  a +0.189-point difference [−0.594, +0.858]. Against D, T introduced
  137 and removed 103. The difference was +0.093 [−0.639, +0.822].
  Both upper bounds exceed +0.50. Neither interval excludes zero.
* **Where the risk appeared.** In the two youngest groups, G3 and G4,
  T added 41 of the 64 net correct accepts and 57 of the 69 net false
  accepts relative to A. In G4 alone, correct accepts rose from 75 to
  99 of 136, while false accepts rose from 39 to 70 of 9,112. The G4
  FMR change was +0.340 points [−0.167, +1.201]. The +0.30-point harm
  veto applied to pooled child and adult FMR, not individual strata.
* **Adult control.** All three methods accepted 136 of 136 genuine trials.
  T reduced false accepts from 297 to 107 of 9,112 relative to A, a
  −2.085-point change [−4.767, −0.869]. Six new false accepts and 196
  removals contributed to that net reduction. These are child-calibrated
  cutoffs. A 1% child target gives no 1% adult guarantee.

The two comparisons answer different questions. Matching FMR sets the same
false-accept budget on the assessment distributions. Transferring the
independently calibrated thresholds tests what happens without access to
the next distribution. The first result is encouraging. The second leaves
too much uncertainty about adverse errors to declare a gain.

## Study design and controls

The [previous study](../phase12/RESULTS.md) pooled orientations of each
crop. Here every distance comes from unchanged native vectors. The
intervention is one additional source of evidence. We use the same 102
synthetic lineages and partition as that study, with a different child
denominator. G0, the synthetic teenage target (13–16), is reserved for
enrollment. Child probes are G1–G4 (10–13, 7–10, 4–7 and 1–4).
Direct comparison with the previous five-target aggregate would mix
different schedules.

For every lineage there is a fixed adult reference. In each of two schedules
the extra reference comes exclusively from the slot opposite the probe.
A slot 0 probe always uses a slot 12 extra reference, including comparisons
between different lineages, and conversely for slot 12 probes. D adds
the corresponding adult variant and T adds G0. Neither receives both
additional views in any comparison. Adult variants can change roles across
schedules. G0 never appears as a scored probe. Younger targets never serve
as references.

Each arm uses the same clean 256-pixel inputs, fixed buffalo_l detector
and recognizer, a single aligned 112-pixel crop per acquisition and unit
Euclidean distances. The detector uses a 640 square, threshold 0.5 and
one padded retry only on an empty result. Exactly one detection is required.
A uses the adult distance alone. D and T use the arithmetic mean of two
distances with equal weights. If either extra view is missing, both methods
fall back to A for that reference. An unavailable fixed reference or probe
makes every arm abstain. There was one fallback slot in calibration and
none in assessment.

Whole lineages were sorted by SHA-256 of UTF-8 `r12-cal-v1/{seed}`,
retaining the original 34/68 partition. Every probe is compared with its
same-lineage reference and each other reference once inside the partition.
Both schedules use the same partition. Native acquired counts and genuine
and false accepts matched the previous study in all 20 eligible group,
partition and strict-cutoff cells. All G0 views were acquired.

The 1% assessment ROC ordinate and calibration boundaries use the first
distance block reaching the negative budget. Distances below it count
fully. Equal values receive the fraction needed to reach exactly 1% in
expectation, including any tied genuine trials. Paired transitions use
common randomization at ties. The assessment ROC boundary is never used
for transfer. At matched FMR each arm has 364.48 expected false matches.
The zero-width interval for this rate is imposed by the calculation.

Intervals are linear 2.5 and 97.5 percentiles of 5,000 paired whole-lineage
bootstrap draws with replacement. PCG64 seed 130612 generates all calibration
draws first, then all assessment draws. Every draw recalibrates the three
methods and recomputes matched rates. Each genuine trial is weighted once
per copy of its lineage. Distinct-lineage trials receive the product of
the two multiplicities. Copies of one lineage never form a negative pair.
Slots, groups and methods remain together. Intervals have no simultaneous
coverage guarantee. The 36,448 child negatives share 68 lineages.

## Why the decision is inconclusive

Preregistration SHA-256
`c1f907079edfda05feb37fe51ac7498f730adda3bcb0d454f28b98e51e7fc6d0`
preceded measurement. Both the 90% acquisition and paired extra availability
requirements passed. No harm veto fired. The matched T−A interval was above
zero. Neither adult nor child true acceptance fell by over two points,
no child target or slot lost over five, and neither pooled child nor adult
FMR rose by over 0.30 points.

The matched T−A gain cleared three points with a positive lower bound.
The transferred lower bound was positive and both achieved child FMRs
were in the required 0.5–1.5% range. Only the upper limit on the transferred
FMR increase failed. The matched upper bound exceeded three points, so
the result also fails the rule for a null. The T−D upper bound on the
matched change was +18.38 points, well above the two-point target.
The age-specific claim required the primary gain and the same transfer
safeguard versus D. Neither requirement was satisfied.

Rates below are percentages. True accept rate (TAR) uses all scheduled
genuine trials, including abstentions. False nonmatch rate (FNMR) and FMR
use acquired trials only. False accepts per planned negative also include
unavailable trials in the denominator. Brackets show 95% intervals.
Differences were calculated before rounding.

## Child acceptance and errors

A uses one adult reference. D adds an adult reference. T adds a teenage reference. All three arms use the same probes. Matched denotes the assessment ROC at exactly 1% FMR. Transfer uses the independently calibrated thresholds unchanged.

| Comparison | Arm | Correct / planned | TAR % | FNMR % | False / valid | FMR % | False / planned % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Matched | A | 439 / 544 | 80.70 [72.06, 88.05] | 19.30 [11.95, 27.94] | 364.48 / 36,448 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Matched | D | 436 / 544 | 80.15 [71.14, 87.13] | 19.85 [12.87, 28.86] | 364.48 / 36,448 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Matched | T | 500 / 544 | 91.91 [88.24, 95.22] | 8.09 [4.78, 11.76] | 364.48 / 36,448 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Transfer | A | 436 / 544 | 80.15 [68.01, 89.52] | 19.85 [10.48, 31.99] | 322 / 36,448 | 0.883 [0.259, 2.271] | 0.883 [0.259, 2.271] |
| Transfer | D | 434 / 544 | 79.78 [67.64, 88.97] | 20.22 [11.03, 32.36] | 357 / 36,448 | 0.979 [0.270, 2.347] | 0.979 [0.270, 2.347] |
| Transfer | T | 500 / 544 | 91.91 [85.85, 96.14] | 8.09 [3.86, 14.15] | 391 / 36,448 | 1.073 [0.203, 2.524] | 1.073 [0.203, 2.524] |
| Calibration | A | 217 / 272 | 79.78 [68.75, 88.24] | 17.80 [10.29, 28.31] | 87.12 / 8,712 | 1.000 [1.000, 1.000] | 0.971 [0.914, 1.000] |
| Calibration | D | 209 / 272 | 76.84 [66.18, 86.76] | 20.83 [11.76, 30.68] | 87.12 / 8,712 | 1.000 [1.000, 1.000] | 0.971 [0.914, 1.000] |
| Calibration | T | 240 / 272 | 88.24 [79.78, 94.49] | 9.09 [4.55, 16.18] | 87.12 / 8,712 | 1.000 [1.000, 1.000] | 0.971 [0.914, 1.000] |

## Paired changes

Each row subtracts the second arm from the first. Changes in rates are percentage points. The two count columns distinguish new accepts from previous accepts that were lost.

| Comparison | Arms | Δ TAR | Δ FMR | Gained / lost correct | New / removed false |
| --- | --- | --- | --- | --- | --- |
| Matched | T-A | 11.21 [5.33, 17.65] | 0.000 [0.000, 0.000] | 65 / 4 | 127 / 127 |
| Matched | D-A | -0.55 [-3.49, 2.02] | 0.000 [0.000, 0.000] | 10 / 13 | 57 / 57 |
| Matched | T-D | 11.76 [6.62, 18.38] | 0.000 [0.000, 0.000] | 64 / 0 | 118 / 118 |
| Transfer | T-A | 11.76 [4.78, 20.41] | 0.189 [-0.594, 0.858] | 68 / 4 | 169 / 100 |
| Transfer | D-A | -0.37 [-3.68, 3.12] | 0.096 [-0.258, 0.366] | 10 / 12 | 79 / 44 |
| Transfer | T-D | 12.13 [5.51, 20.59] | 0.093 [-0.639, 0.822] | 66 / 0 | 137 / 103 |
| Calibration | T-A | 8.46 [3.68, 15.07] | 0.000 [0.000, 0.000] | 23 / 0 | 36.12 / 36.12 |
| Calibration | D-A | -2.94 [-6.62, 1.84] | 0.000 [0.000, 0.000] | 1 / 9 | 15.12 / 15.12 |
| Calibration | T-D | 11.40 [4.78, 17.66] | 0.000 [0.000, 0.000] | 31 / 0 | 37 / 37 |

## Unchanged cutoffs on the assessment groups

The slot rows each pool four child targets. Each slot is the probe slot. The additional reference always comes from the opposite slot. Target and slot summaries overlap.

| Group | Valid / planned | Correct A / D / T | T−A TAR pp | T−D TAR pp | D−A TAR pp |
| --- | --- | --- | --- | --- | --- |
| adult | 136 / 136 | 136 / 136 / 136 | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| G1 | 136 / 136 | 126 / 126 / 136 | 7.35 [0.74, 14.71] | 7.35 [0.74, 15.44] | 0.00 [-3.68, 2.94] |
| G2 | 136 / 136 | 123 / 122 / 136 | 9.56 [1.47, 18.38] | 10.29 [2.21, 19.12] | -0.74 [-4.41, 2.94] |
| G3 | 136 / 136 | 112 / 111 / 129 | 12.50 [3.68, 24.26] | 13.24 [5.15, 24.26] | -0.74 [-5.88, 5.15] |
| G4 | 136 / 136 | 75 / 75 / 99 | 17.65 [8.09, 29.41] | 17.65 [8.09, 28.68] | 0.00 [-5.88, 5.88] |
| child | 544 / 544 | 436 / 434 / 500 | 11.76 [4.78, 20.41] | 12.13 [5.51, 20.59] | -0.37 [-3.68, 3.12] |
| slot0 | 272 / 272 | 235 / 237 / 265 | 11.03 [5.51, 22.79] | 10.29 [4.78, 20.22] | 0.74 [-1.47, 5.15] |
| slot12 | 272 / 272 | 201 / 197 / 235 | 12.50 [2.94, 20.23] | 13.97 [5.15, 23.16] | -1.47 [-7.35, 2.57] |

| Group | Valid / planned negatives | False A / D / T | T−A FMR pp | T−D FMR pp | D−A FMR pp |
| --- | --- | --- | --- | --- | --- |
| adult | 9,112 / 9,112 | 297 / 306 / 107 | -2.085 [-4.767, -0.869] | -2.184 [-4.860, -0.767] | 0.099 [-0.777, 0.834] |
| G1 | 9,112 / 9,112 | 113 / 125 / 115 | 0.022 [-1.044, 0.612] | -0.110 [-1.122, 0.590] | 0.132 [-0.434, 0.481] |
| G2 | 9,112 / 9,112 | 97 / 106 / 107 | 0.110 [-0.803, 0.823] | 0.011 [-0.847, 0.777] | 0.099 [-0.345, 0.447] |
| G3 | 9,112 / 9,112 | 73 / 86 / 99 | 0.285 [-0.512, 1.050] | 0.143 [-0.601, 0.961] | 0.143 [-0.245, 0.413] |
| G4 | 9,112 / 9,112 | 39 / 40 / 70 | 0.340 [-0.167, 1.201] | 0.329 [-0.189, 1.158] | 0.011 [-0.189, 0.323] |
| child | 36,448 / 36,448 | 322 / 357 / 391 | 0.189 [-0.594, 0.858] | 0.093 [-0.639, 0.822] | 0.096 [-0.258, 0.366] |
| slot0 | 18,224 / 18,224 | 231 / 271 / 288 | 0.313 [-0.629, 1.337] | 0.093 [-0.910, 1.218] | 0.219 [-0.184, 0.689] |
| slot12 | 18,224 / 18,224 | 91 / 86 / 103 | 0.066 [-0.649, 0.475] | 0.093 [-0.447, 0.522] | -0.027 [-0.473, 0.201] |

## Reference availability and calibration

The availability denominator counts two possible reference slots per acquired fixed adult. Fallback applies to both additional-reference arms. Fallback trial counts include adult controls.

| Partition | Fixed acquired | Adult extras | Teen extras | Both / possible | Fallback slots | Fallback genuine / negative trials |
| --- | --- | --- | --- | --- | --- | --- |
| Calibration | 33 / 34 | 65 | 66 | 65 / 66 | 1 | 5 / 165 |
| Assessment | 68 / 68 | 136 | 136 | 136 / 136 | 0 | 0 / 0 |

| Arm | Transferred distance boundary | Boundary tie fraction |
| --- | --- | --- |
| A | 1.2602130316972469 | 0.12 |
| D | 1.2704282537796705 | 0.12 |
| T | 1.2475496932683316 | 0.12 |

## Secondary strict cutoffs on assessment

These earlier adult-calibrated cutoffs serve as baseline checks. They do not control the decision.

| Nominal | Group | Correct A / D / T | False A / D / T | T−A TAR pp | T−A FMR pp |
| --- | --- | --- | --- | --- | --- |
| 1% | child | 364 / 341 / 484 | 99 / 63 / 156 | 22.06 | 0.156 |
| 1% | adult | 136 / 136 / 136 | 98 / 63 / 40 | 0.00 | -0.637 |
| 0.1% | child | 227 / 198 / 379 | 11 / 10 / 15 | 27.94 | 0.011 |
| 0.1% | adult | 136 / 136 / 135 | 7 / 4 / 2 | -0.74 | -0.055 |

## Scope and decision for follow-up

Age, appearance, background and other generator properties can covary even
across different slots. The second-adult control holds reference count, slot
assignment and fusion rule constant. It cannot isolate chronological age
from every property of the synthetic edits. No result here supports a
historical identification or a change in an archive workflow.

Any confirmation would require a separate custodian, exclusion of all
previous draws, aliases, duplicate components and overlapping enrollments,
then 128 fresh calibration and 384 fresh assessment lineages. The evaluator
would freeze all three boundaries before one assessment under the same
rules. The question is whether the benefit persists while the upper bound
on excess false matches stays within +0.50 points. No confirmation was
requested. No previous test partition was opened.

Run `python -B verify_tables.py` here to check [rates](rates.csv),
[paired contrasts](contrasts.csv), [availability](availability.csv),
baseline parity and the decision. Availability rows are calibration then
assessment. In both main tables the two strict control settings per partition
are point estimates only. Blank interval fields are deliberate. FMP denotes
false accepts per planned negative. The replay cannot regenerate bootstrap
intervals from totals. [Schedule code](crossing.py) and [estimators](rates.py)
are accompanied by tests on invented arrays and aggregate values.

We acknowledge M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024),
[HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505).
Synthetic research only, noncommercial, no redistribution. Upstream
training-data consent is unverified.
