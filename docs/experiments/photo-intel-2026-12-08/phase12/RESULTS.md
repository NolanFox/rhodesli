# R12 · Pooling a crop and its reflection did not deliver the predicted gain

**NULL for a three-percentage-point improvement on synthetic development
trials.** At exactly 1% conditional false match rate, the native recognizer
accepted 564 of 680 scheduled child probes (82.94%). Pooling each aligned
crop with its horizontal reflection on both sides accepted 551 (81.03%).
The paired change was **−1.91 percentage points, 95% interval −2.50 to
+1.32**. Its upper bound excludes the prespecified useful gain. The interval
includes zero, so a decrease is also uncertain.

**Independent calibration gave the same direction.** We froze each arm's
child cutoff on 34 whole synthetic lineages before processing 68 different
assessment lineages. At these cutoffs, correct accepts fell from 563 to 551
(−1.76 points, interval −2.35 to +1.62). False matches rose from 437 to 453
among 45,560 acquired comparisons between lineages. The difference in false
match rates was +0.035 points (−0.230 to +0.233). Pooling recovered no
correct decisions and lost 12. Nine losses were in the two youngest synthetic
targets. All five target groups and both slots had a negative point estimate.

**Why the operating point matters.** Applying the old adult-calibrated cutoff
of 1.2102867584335188 to those same assessment probes would have suggested
an improvement of eight correct accepts, from 484 to 492. It also admitted
11 extra false matches, from 147 to 158, with achieved child false match
rates of 0.323% and 0.347%. Those are different operating rates from the
primary 1% comparison. The contrast changes sign across these analyses.
Neither the data nor this design identify the physical source of an error.

## What the experiment tests

Earlier combined-damage arithmetic attributed 234 of 250 net lost accepts to
decision crossings among acquired trials. This study asks whether averaging
out sensitivity to left-right orientation reduces cross-age errors. It uses
clean synthetic probes throughout. It does not estimate recovery of the
earlier damaged trials. It fits no nuisance directions and uses no print
simulation. All 680 assessment child trials were acquired in both arms.
Consequently, all differences here arose after acquisition.

One fixed clean adult reference and two probes per target came from each
lineage. G0 to G4 are synthetic edits targeting 13–16, 10–13, 7–10, 4–7
and 1–4 years respectively. The adult probes were a separate control.
The buffalo_l CPU detector ran once per input, with a single padded retry
only on an empty result. Both arms shared the acquisition decision and
112-pixel alignment. The native arm used the original normalized vector.
The pooled arm added the separately normalized response from reversing
that same crop horizontally, then renormalized the sum. Normalized
Euclidean distance was used for both arms. No best-of-two selection.

The SHA-256 of the preregistration was
`f35d292f6f70978e77c5f170c0bd675d2909fb20405beef84172ee628b62e2a5`.
Ordering the 102 development lineages by SHA-256 of UTF-8
`r12-cal-v1/{seed}` assigned the first 34 to calibration. No lineage or
comparison crossed partitions. The calibration partition acquired 33 of
34 references and 407 of 408 probes. It contributed 330/340 genuine child
trials and 65/68 genuine adult trials. The assessment partition acquired
68/68 references and 816/816 probes. All two-slot cells exceeded 90%
coverage. The six clean targets reproduced the original native genuine
counts and denominators at both inherited cutoffs across the partitions.

## How to interpret the two comparisons

* **Assessment ROC** compares true accept rates (TAR) at the same conditional
  false match rate (FMR) using the assessment score distributions. For each
  arm the total false-accept budget was 455.6 of 45,560. Ties at the boundary
  receive the fraction required to reach the budget. The same fraction applies
  to genuine ties. This is a prespecified discrimination statistic. No
  operating cutoff from this calculation was transferred or retained.
* **Transfer** uses only the two independently calibrated cutoffs. The
  native distance boundary was 1.2587899970723948 and the pooled boundary
  1.256439766808076. Both accepted distances below the boundary and assigned
  weight 0.9 to exact ties. Each used 108.9 of 10,890 acquired calibration
  negatives. The hash of all calibration boundaries was recorded before
  assessment inference. The same rule applied to every target and slot.
* **Adult control** retained all 136 genuine accepts. Child-calibrated
  thresholds yielded adult false match rates of 3.106% and 3.084%. The
  child target of 1% therefore offers no general adult error guarantee.

The 5,000 paired bootstrap draws resampled entire lineages independently
within each partition, with all related slots together. Same-lineage trials
are weighted once by multiplicity. Distinct-lineage trials use the product
of the two multiplicities. Copies of one lineage never form a negative pair.
Each draw repeats calibration and recomputes the matched ROC comparison.
The intervals use linear 2.5 and 97.5 percentiles, with no simultaneous
coverage claim. The fixed FMR in the ROC rows is imposed by construction.
The uncertainty in real transfer is visible in the separate transfer rows.

The frozen rule required at least +3 points with a positive lower bound
at matched FMR, positive transfer with a positive lower bound, achieved child
FMRs between 0.5% and 1.5% inclusive, and an upper bound on their increase
of at most 0.50 points. No harm veto fired. The largest transferred target
loss was 3.68 points against a 5-point limit. The child loss of 1.76 and
adult loss of zero stayed within the 2-point limits. Neither FMR increased
by more than 0.30 points. An upper matched bound below zero would also have
counted as harm. The upper bound below +3 instead determined the null.

## Child comparisons at 1% conditional false match rate

TAR uses all scheduled trials. FNMR and FMR use acquired trials. Brackets are paired whole-lineage 95% percentile intervals. Matched counts may be fractional because the boundary tie block receives fractional credit.

| Setting | Arm | Accepts / planned | TAR % | FNMR % | False / valid | FMR % | False / planned % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Assessment ROC | native | 564 / 680 | 82.94 [74.26, 89.12] | 17.06 [10.88, 25.74] | 455.6 / 45,560 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Assessment ROC | pooled | 551 / 680 | 81.03 [74.26, 89.12] | 18.97 [10.88, 25.74] | 455.6 / 45,560 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| Transfer | native | 563 / 680 | 82.79 [71.76, 90.59] | 17.21 [9.41, 28.24] | 437 / 45,560 | 0.959 [0.287, 2.297] | 0.959 [0.287, 2.297] |
| Transfer | pooled | 551 / 680 | 81.03 [71.91, 90.15] | 18.97 [9.85, 28.09] | 453 / 45,560 | 0.994 [0.289, 2.249] | 0.994 [0.289, 2.249] |
| Calibration | native | 282 / 340 | 82.94 [72.65, 90.01] | 14.55 [8.53, 23.94] | 108.9 / 10,890 | 1.000 [1.000, 1.000] | 0.971 [0.913, 1.000] |
| Calibration | pooled | 279 / 340 | 82.06 [71.76, 90.00] | 15.45 [8.79, 24.85] | 108.9 / 10,890 | 1.000 [1.000, 1.000] | 0.971 [0.913, 1.000] |

| Setting | Δ TAR pp | Δ FMR pp | Gained / lost correct | New / removed false |
| --- | --- | --- | --- | --- |
| Assessment ROC | -1.91 [-2.50, 1.32] | 0.000 [0.000, 0.000] | 0 / 13 | 32 / 32 |
| Transfer | -1.76 [-2.35, 1.62] | 0.035 [-0.230, 0.233] | 0 / 12 | 38 / 22 |
| Calibration | -0.88 [-2.65, 1.18] | 0.000 [0.000, 0.000] | 2 / 5 | 14.9 / 14.9 |

## Assessment using only the transferred cutoffs

Targets G0 through G4 span the synthetic age edits from oldest to youngest. Each slot pools those five targets. Differences are pooled minus native, in percentage points. Every arm uses exactly the same acquisitions.

| Target | Acquired / planned | Native TAR % | Pooled TAR % | Δ TAR pp | Native FMR % | Pooled FMR % | Δ FMR pp |
| --- | --- | --- | --- | --- | --- | --- | --- |
| adult | 136 / 136 | 100.00 [100.00, 100.00] | 100.00 [100.00, 100.00] | 0.00 [0.00, 0.00] | 3.106 [1.227, 6.150] | 3.084 [1.259, 5.987] | -0.022 [-0.581, 0.534] |
| G0 | 136 / 136 | 94.12 [87.50, 99.26] | 93.38 [87.50, 99.26] | -0.74 [-2.21, 2.21] | 1.405 [0.470, 3.207] | 1.449 [0.466, 3.209] | 0.044 [-0.301, 0.346] |
| G1 | 136 / 136 | 92.65 [84.56, 98.53] | 91.91 [84.56, 98.53] | -0.74 [-2.94, 2.21] | 1.207 [0.357, 2.867] | 1.251 [0.357, 2.827] | 0.044 [-0.312, 0.345] |
| G2 | 136 / 136 | 90.44 [79.41, 97.79] | 89.71 [79.41, 97.06] | -0.74 [-2.94, 2.94] | 0.999 [0.278, 2.493] | 1.010 [0.278, 2.379] | 0.011 [-0.335, 0.267] |
| G3 | 136 / 136 | 82.35 [64.71, 91.91] | 78.68 [65.44, 91.18] | -3.68 [-4.41, 2.94] | 0.768 [0.212, 1.976] | 0.834 [0.222, 1.886] | 0.066 [-0.267, 0.224] |
| G4 | 136 / 136 | 54.41 [38.24, 69.85] | 51.47 [37.50, 69.12] | -2.94 [-5.15, 2.94] | 0.417 [0.078, 1.093] | 0.428 [0.088, 1.056] | 0.011 [-0.145, 0.156] |
| child | 680 / 680 | 82.79 [71.76, 90.59] | 81.03 [71.91, 90.15] | -1.76 [-2.35, 1.62] | 0.959 [0.287, 2.297] | 0.994 [0.289, 2.249] | 0.035 [-0.230, 0.233] |
| slot0 | 340 / 340 | 88.53 [77.35, 93.54] | 87.06 [77.65, 93.24] | -1.47 [-2.35, 1.47] | 1.326 [0.405, 2.943] | 1.383 [0.406, 2.938] | 0.057 [-0.263, 0.303] |
| slot12 | 340 / 340 | 77.06 [65.59, 88.24] | 75.00 [65.59, 87.94] | -2.06 [-3.24, 2.35] | 0.593 [0.151, 1.776] | 0.606 [0.143, 1.676] | 0.013 [-0.250, 0.211] |

| Target | Valid / planned negatives | Native / pooled accepts | Gained / lost | Native / pooled false | New / removed |
| --- | --- | --- | --- | --- | --- |
| adult | 9,112 / 9,112 | 136 / 136 | 0 / 0 | 283 / 281 | 16 / 18 |
| G0 | 9,112 / 9,112 | 128 / 127 | 0 / 1 | 128 / 132 | 9 / 5 |
| G1 | 9,112 / 9,112 | 126 / 125 | 0 / 1 | 110 / 114 | 8 / 4 |
| G2 | 9,112 / 9,112 | 123 / 122 | 0 / 1 | 91 / 92 | 7 / 6 |
| G3 | 9,112 / 9,112 | 112 / 107 | 0 / 5 | 70 / 76 | 10 / 4 |
| G4 | 9,112 / 9,112 | 74 / 70 | 0 / 4 | 38 / 39 | 4 / 3 |
| child | 45,560 / 45,560 | 563 / 551 | 0 / 12 | 437 / 453 | 38 / 22 |
| slot0 | 22,780 / 22,780 | 301 / 296 | 0 / 5 | 302 / 315 | 30 / 17 |
| slot12 | 22,780 / 22,780 | 262 / 255 | 0 / 7 | 135 / 138 | 8 / 5 |

## Secondary fixed cutoffs on the same assessment lineages

These inherited adult operating points are descriptive. They play no role in the R12 decision.

| Nominal | Group | Accepts native / pooled | Δ TAR pp | False native / pooled | Δ FMR pp |
| --- | --- | --- | --- | --- | --- |
| 1% | child | 484 / 492 | 1.18 | 147 / 158 | 0.024 |
| 1% | adult | 136 / 136 | 0.00 | 98 / 107 | 0.099 |
| 0.1% | child | 315 / 328 | 1.91 | 16 / 17 | 0.002 |
| 0.1% | adult | 136 / 136 | 0.00 | 7 / 9 | 0.022 |

## Scope and next decision

Keep the native method for this benchmark. The evidence does not support
adding a second orientation on both sides. Orientation may still matter on
other distributions. These synthetic edits reuse generated structure and
the clean development cohort had prior quality selection. They cannot
establish a change in recognition on real historical photographs.

Only a separate evaluator could test generalization. The preregistered
proposal requires 128 fresh calibration and 384 fresh assessment lineages,
after removing prior samples, aliases, enrollment overlap and duplicate
components. The evaluator would freeze both thresholds before a single
assessment. No earlier test partition qualifies. No confirmation was requested.

[Arm-level rates](rates.csv) and [paired contrasts](contrasts.csv) include
all targets and slots. Rates are percentages and their differences are
percentage points. The last four contrast fields are counts of gains,
losses, new false accepts and removed false accepts with their intervals.
FNMR divides false nonmatches by acquired genuine trials. FMP divides
false accepts by all scheduled distinct-lineage trials. Blank interval
fields denote secondary point estimates. Only aggregate outputs survive.

We acknowledge M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024),
[HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505).
Noncommercial synthetic research only. No redistribution. Upstream training
consent is unverified.

## Aggregate replay

Run `python -B verify_tables.py` here to reconstruct the decision and
check the two tables against each other. [rates.py](rates.py) contains
the in-memory estimators. The CSV replay checks denominators, rates,
discordant changes, reported interval bounds, secondary baseline parity
and the decision criteria. It cannot regenerate the resampling intervals
from the published totals. The Python tests use only invented trials and
aggregate tables, including an independent enumeration of weighted trials.
