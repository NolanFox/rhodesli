# R11 · Inconclusive under print damage, with more false matches

**Inconclusive on synthetic development data.** Coverage on every printed
target fell below the preregistered 70% floor. The detector and reference
together yielded 673 of 1,020 scheduled child comparisons (65.98%, 95% interval
59.41–72.35%) and 122 of 204 adult comparisons (59.80%, 52.94–66.67%).
The decision rule uses observed coverage. No held-out result, recognition
improvement on historical photographs or change in practice follows.

**At the fixed nominal 1% cutoff, false matches rose from 60 to 105
(+75%) on child probes and from 49 to 91 (+86%) on adult probes.
Adult correct accepts stayed at 122 of 204.** A shift toward smaller
distances for both genuine and unrelated comparisons could explain more
accepts of both kinds. The fixed-cutoff change cannot establish better
recognition or distinguish a calibration shift from improved discrimination.

Across 1,020 scheduled child trials, selective filtering recovered 68
correct accepts and lost one. The observed true accept rate moved from
38.92% to 45.49%, a paired **+6.57 percentage points** (95% interval
+4.41 to +9.02). It also exceeded ordinary smoothing by 2.25 points
(+1.08 to +3.53). Both numerical contrasts clear the planned effect
thresholds. The coverage rule takes priority.

Child false matches increased by 45 among 67,805 acquired comparisons
between lineages. On adult probes every acquired genuine trial already
passed. Selective filtering introduced 51 false matches and removed nine
among 12,301 acquired comparisons. Adult conditional false match rate
rose from 0.398% to 0.740%, a change of +0.341 points (+0.103 to +0.665).
Smoothing gave 66 false accepts on the same adult schedule. The registered
0.30-point veto applied to the child schedule. The adult increase is an
adverse observation in its own right.

## POST-HOC DESCRIPTIVE · development only

Only two fixed operating points survive. They cannot recover the full
ROC or DET curve, the deterministic threshold at a matched false match
rate, or a paired interval for that comparison. No new scoring took place.

[Two-point arithmetic](operating_points.py) gives one limited comparison.
Within each printed schedule, use the native false match count at nominal
1% as the target. The hypothetical mixture uses the looser cutoff with probability
(target − strict false accepts) / (loose − strict false accepts) and
otherwise uses the stricter one. The table gives the mathematical expectation
of this hypothetical randomization. Acquisition is identical across arms.
The weights are descriptive and specific to each row. They do not specify
a shared operating policy.

| Schedule and target FMR | Arm | Loose weight | Expected TAR | Δ vs native | Possible Δ between endpoints |
|---|---|---|---|---|---|
| Child 60/67,805 | Selective | 19/34 | 38.57% | −0.35 pp | −9.12 to +6.57 pp |
| Child 60/67,805 | Smooth | 59/82 | 38.75% | −0.17 pp | −11.67 to +4.31 pp |
| Adult 49/12,301 | Selective | 23/44 | 59.80% | 0.00 pp | 0.00 to 0.00 pp |
| Adult 49/12,301 | Smooth | 48/65 | 59.80% | 0.00 pp | 0.00 to 0.00 pp |

For example, the child selective arm has three false matches and 304 true
accepts at the strict cutoff, versus 105 and 464 at the loose one. Matching
60 false matches in expectation gives 393.41 expected true accepts versus
397 native. The last column gives monotonicity bounds for an intermediate
threshold, if attainable. These are not confidence intervals. The sign of
the child contrast at a single matched threshold remains unknown. This
calculation changes neither the frozen decision nor either cutoff.

## What the acquisition failures tell us

The [earlier combined-damage baseline](../phase8/B2_MECHANISM.md) left
993 acquired child trials and 475 correct accepts. The new print simulation
left 320 fewer acquired trials and 78 fewer correct accepts before filtering.
These are different stress conditions on the same development cohort. The
new simulation changes the grayscale rendering as well as the dot pattern.
The experiment did not measure either change separately.

The clean child baseline reproduced 725 accepts across 1,020 trials.
Even perfect decisions on all 673 acquired printed trials would leave a
shortfall of **52 accepts**. Acquisition therefore limits what a filter
applied after detection can recover. Of the 347 unavailable printed child
trials, 342 lacked an acquired probe and five more had an acquired probe
but no usable reference. All three arms share those losses. The filter
triggered on all 801 acquired printed probes and zero of 1,223 acquired
clean probes. The clean control checks that the gate stayed off here.
It gives no evidence about false triggers on real patterned material.

The clean baseline matched all six preregistered genuine and distinct-lineage
denominators and genuine acceptance counts at both cutoffs. The observed
clean adult false match rate was 204/20,302 (1.005%) at nominal 1%.
The [methods and decision rules](METHODS.md) describe the controls and
10,000 paired whole-lineage resamples. Brackets below are 95% percentile
intervals. TAR counts every scheduled trial, FNMR and FMR condition on
acquisition, and the final rate column divides false accepts by all
103,020 scheduled distinct-lineage child trials. Differences use unrounded
rates. See [all arms](rates.csv) and [all contrasts](paired.csv) for counts
and intervals including clean controls.

### Printed child trials at nominal 1%

| Arm | Accepts / planned | TAR % | FNMR % | False / valid | FMR % | False / planned % |
| --- | --- | --- | --- | --- | --- | --- |
| native | 397 / 1,020 | 38.92 [32.25, 45.69] | 41.01 [33.38, 48.83] | 60 / 67,805 | 0.088 [0.016, 0.206] | 0.058 [0.011, 0.137] |
| selective | 464 / 1,020 | 45.49 [38.82, 52.06] | 31.05 [24.13, 38.43] | 105 / 67,805 | 0.155 [0.049, 0.312] | 0.102 [0.031, 0.208] |
| smooth | 441 / 1,020 | 43.24 [36.57, 50.00] | 34.47 [27.16, 42.07] | 83 / 67,805 | 0.122 [0.034, 0.255] | 0.081 [0.022, 0.169] |

| First minus second | Gained / lost | TAR Δ pp | New / removed false | FMR Δ pp |
| --- | --- | --- | --- | --- |
| selective − native | 68 / 1 | +6.57 [+4.41, +9.02] | 53 / 8 | +0.066 [+0.005, +0.158] |
| smooth − native | 46 / 2 | +4.31 [+2.55, +6.27] | 32 / 9 | +0.034 [-0.009, +0.089] |
| selective − smooth | 25 / 2 | +2.25 [+1.08, +3.53] | 30 / 8 | +0.032 [-0.010, +0.094] |

### Printed child trials at nominal 0.1%

| Arm | Accepts / planned | TAR % | FNMR % | False / valid | FMR % | False / planned % |
| --- | --- | --- | --- | --- | --- | --- |
| native | 236 / 1,020 | 23.14 [17.45, 29.12] | 64.93 [57.08, 72.69] | 0 / 67,805 | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| selective | 304 / 1,020 | 29.80 [23.33, 36.37] | 54.83 [46.60, 63.16] | 3 / 67,805 | 0.004 [0.000, 0.026] | 0.003 [0.000, 0.018] |
| smooth | 278 / 1,020 | 27.25 [21.18, 33.63] | 58.69 [50.67, 66.67] | 1 / 67,805 | 0.001 [0.000, 0.009] | 0.001 [0.000, 0.006] |

| First minus second | Gained / lost | TAR Δ pp | New / removed false | FMR Δ pp |
| --- | --- | --- | --- | --- |
| selective − native | 68 / 0 | +6.67 [+4.61, +8.92] | 3 / 0 | +0.004 [+0.000, +0.026] |
| smooth − native | 42 / 0 | +4.12 [+2.75, +5.69] | 1 / 0 | +0.001 [+0.000, +0.009] |
| selective − smooth | 29 / 3 | +2.55 [+1.27, +3.92] | 3 / 1 | +0.003 [-0.007, +0.025] |

### Checks by target and slot at nominal 1%

True accept rates are percentages of scheduled trials. The paired change compares selective removal to the unchanged input. Slots pool the five child targets.

| Input | Group | Valid / planned | Native | Selective | Smooth | Paired Δ pp | Gained / lost | FMR Δ pp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clean | Adult | 201 / 204 | 98.53 | 98.53 | 98.53 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | Child | 1,010 / 1,020 | 71.08 | 71.08 | 71.08 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | G0 | 202 / 204 | 89.71 | 89.71 | 89.71 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | G1 | 202 / 204 | 83.82 | 83.82 | 83.82 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | G2 | 202 / 204 | 77.94 | 77.94 | 77.94 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | G3 | 202 / 204 | 63.24 | 63.24 | 63.24 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | G4 | 202 / 204 | 40.69 | 40.69 | 40.69 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | Slot 0 | 505 / 510 | 76.27 | 76.27 | 76.27 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| clean | Slot 12 | 505 / 510 | 65.88 | 65.88 | 65.88 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.000 [+0.000, +0.000] |
| print | Adult | 122 / 204 | 59.80 | 59.80 | 59.80 | +0.00 [+0.00, +0.00] | 0 / 0 | +0.341 [+0.103, +0.665] |
| print | Child | 673 / 1,020 | 38.92 | 45.49 | 43.24 | +6.57 [+4.41, +9.02] | 68 / 1 | +0.066 [+0.005, +0.158] |
| print | G0 | 131 / 204 | 49.02 | 55.39 | 52.94 | +6.37 [+2.94, +10.29] | 13 / 0 | +0.091 [+0.008, +0.207] |
| print | G1 | 133 / 204 | 47.55 | 54.41 | 50.98 | +6.86 [+3.43, +10.78] | 14 / 0 | +0.112 [+0.021, +0.248] |
| print | G2 | 137 / 204 | 43.14 | 50.00 | 47.06 | +6.86 [+3.92, +10.29] | 14 / 0 | +0.065 [+0.000, +0.184] |
| print | G3 | 136 / 204 | 32.84 | 40.69 | 39.71 | +7.84 [+4.41, +11.76] | 17 / 1 | +0.044 [-0.036, +0.151] |
| print | G4 | 136 / 204 | 22.06 | 26.96 | 25.49 | +4.90 [+1.96, +8.33] | 10 / 0 | +0.022 [-0.045, +0.106] |
| print | Slot 0 | 328 / 510 | 43.92 | 49.80 | 48.82 | +5.88 [+3.14, +9.22] | 30 / 0 | +0.116 [+0.023, +0.256] |
| print | Slot 12 | 345 / 510 | 33.92 | 41.18 | 37.65 | +7.25 [+4.12, +10.59] | 38 / 1 | +0.020 [-0.049, +0.109] |

### Acquisition and filter activation

One of 102 adult references was unavailable. Each target has 204 probes. Both interventions share acquisition with their baseline. Every cell below reports activations divided by acquired probes, including probes whose reference was unavailable.

| Input | Adult | G0 | G1 | G2 | G3 | G4 | All child | All probes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clean | 0 / 203 | 0 / 204 | 0 / 204 | 0 / 204 | 0 / 204 | 0 / 204 | 0 / 1,020 | 0 / 1,223 |
| print | 123 / 123 | 132 / 132 | 134 / 134 | 138 / 138 | 137 / 137 | 137 / 137 | 678 / 678 | 801 / 801 |

## Decision and next question

Do not advance this filter on the development result. There was no retuning
or second run. The next falsifiable question is whether attenuation **before**
detection can restore acquisition and increase scheduled child acceptance
at a matched false match rate. A separate study would need an independent
calibration set, the same operating target across arms, fresh test lineages,
paired ROC counts and adult adverse-error limits. It remains untested.

The frozen confirmation design for the original question would require a
separate evaluator and 256 fresh synthetic lineages, with no overlap by
source, duplicate component or prior enrollment. No previously sampled or
sealed partition qualifies. No confirmation run was requested.

We acknowledge [HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505),
M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024). Synthetic targets
only. Noncommercial research, no redistribution. Upstream training consent
is unverified.
