# Why 250 genuine accepts disappeared under print damage

**B2 baseline, development only.** Across five synthetic child targets, genuine
acceptance fell from **725/1,020 (71.08%) to 475/1,020 (46.57%)**. Of the 250
net losses, **234 (93.6%)** came from crossing the distance cutoff on trials
acquired both ways. The other **16 (6.4%)** came from lost acquisitions.
Recovering every missing damaged comparison as correct, even the ones missing
when clean, could restore at most 27 accepts. At least 223 losses would remain.

**The joint damage × age conclusion is INCONCLUSIVE.** Adult accepts were
already near the ceiling. Child targets crossed the cutoff more often, even
though the average damage effect on distance was *smaller* for child targets
on complete families. This analysis uses only the released baseline aggregates.
It makes no comparison with a challenger.

## What changed on the same trials

The evaluator retained 102 generator lineages. Each had a fixed clean adult
reference, two adult control probes and those same two slots at each of five
child target edits. Each cell has 204 scheduled genuine comparisons. One
unavailable reference removes both slots in each cell. Damage applies only to
probes. All-trial true accept rate (TAR) counts abstentions as failures.

The strict unit Euclidean cutoff was 1.2102867584335188, calibrated once at
nominal 1% on 20,302 evaluable clean adult impostor comparisons out of 20,604.
Conditional false match rate was 1.00% [0.56, 1.60] there and 0.26% [0.10, 0.52]
on 19,802 damaged adult comparisons. Damaged child targets produced 27
false accepts among 100,310 evaluable impostor comparisons (0.027%) out
of 103,020 scheduled. Operating rates vary by cell.

| Clean child outcome | Damaged accept | Reject | Abstain | Clean total |
|---|---:|---:|---:|---:|
| Accept | 471 | 238 | 16 | 725 |
| Reject | 4 | 280 | 1 | 285 |
| Abstain | 0 | 0 | 10 | 10 |
| Damaged total | 475 | 518 | 27 | 1,020 |

* **Acquisition.** Missing comparisons rose from 10 to 27. One new miss was
  already a rejection, so the net cost was 16/1,020 or **1.57 points**.
  Detection, retry and ambiguous detections cannot be separated in the totals.
* **Distance at fixed target.** On the 993 common trials, 238 genuine
  distances crossed upward to rejection and four crossed back. Accepts fell
  from 709 to 475 on this support. The net change contributes **22.94 points**
  on all 1,020 trials. Conditional false nonmatch rate across each condition's
  own acquired set rose from 285/1,010 (28.22%) to 518/993 (52.17%).
  The release measures crossings, without per-target mean distance changes.
  Alignment and changes in image content can both move a feature.
* **Control.** Adults lost six accepts to abstention and recovered one.
  All 195 common trials passed both ways. The five net losses give 2.45 points.
  The excess child loss is 22.94 points from crossings plus **−0.88** from
  acquisition, totaling **22.06 points**.

### Damage within each target

Loss is clean minus damaged TAR in percentage points. Each contribution uses
all 204 scheduled trials. Brackets below are the evaluator's paired 95%
lineage percentile intervals. Rounding can obscure exact sums.

| Target edit | Accepts clean → damaged | Common | Crossing loss | Acquisition loss | Total loss |
|---|---:|---:|---:|---:|---:|
| Adult control | 201 → 196 | 195 | 0.00 [0, 0] | 2.45 [0.49, 5.39] | 2.45 [0.49, 5.39] |
| G0 · 13–16 | 183 → 139 | 198 | 19.61 [13.73, 25.98] | 1.96 [0.49, 3.92] | 21.57 [15.69, 27.94] |
| G1 · 10–13 | 171 → 122 | 199 | 22.55 [16.18, 29.90] | 1.47 [0, 3.43] | 24.02 [17.16, 31.37] |
| G2 · 7–10 | 159 → 103 | 199 | 25.98 [19.61, 32.84] | 1.47 [0, 3.43] | 27.45 [20.59, 34.31] |
| G3 · 4–7 | 129 → 75 | 199 | 25.00 [18.63, 31.86] | 1.47 [0, 3.43] | 26.47 [20.10, 33.33] |
| G4 · 1–4 | 83 → 36 | 198 | 21.57 [15.69, 27.94] | 1.47 [0, 3.43] | 23.04 [16.67, 29.41] |

### Target edit at fixed damage

Subtract each target TAR from adult TAR in the same condition. The increase
in that gap is the interaction. Starting from the clean adult control, the
loss to damaged child targets is 27.45 + 2.45 + 22.06 = 51.96 points.
Starting from clean child targets, the age gap is already present and the
loss is 2.45 + 22.06 = 24.51 points.

| Target | Clean gap, points | Damaged gap, points † | Increase, points |
|---|---:|---:|---:|
| G0 | 8.82 [3.92, 14.22] | 27.94 [13.83, 42.24] | 19.12 [13.73, 25.01] |
| G1 | 14.71 [8.82, 21.08] | 36.27 [21.25, 51.12] | 21.57 [15.20, 28.43] |
| G2 | 20.59 [13.73, 27.94] | 45.59 [29.94, 60.59] | 25.00 [18.63, 31.86] |
| G3 | 35.29 [27.45, 43.63] | 59.31 [43.46, 73.76] | 24.02 [17.65, 30.39] |
| G4 | 57.84 [49.51, 66.67] | 78.43 [63.77, 90.34] | 20.59 [14.22, 26.96] |
| Equal child mean | 27.45 [14.97, 40.61] † | 49.51 [33.72, 64.45] | 22.06 [17.65, 26.67] |

The gap widens with younger edits under both conditions. The extra damage
penalty peaks at G2. Leaving out one lineage at a time gives **21.39–22.48**
points for the mean interaction. Adult TAR is 98.53% clean and 96.08% damaged.
Both exceed the frozen 95% ceiling for interpreting the interaction.

### Why threshold loss and distance disagree

On 95/102 complete lineages the evaluator found **−0.23 [−0.25, −0.22]**
unit Euclidean distance for the average child change minus adult change.
This is a difference of changes. Neither absolute change follows from it.

Could the seven incomplete lineages reverse the sign of the decision effect?
Only 993 − 950 = 43 common child trials fall outside the complete set. Even
if all 43 were lost accepts, 234 − 43 = 191 net losses would remain. The
upper bound retains all 238 lost accepts and excludes the four recoveries.
Adult common losses were zero. On the **same complete families**, excess
acceptance loss must therefore be **191–238 of 950, or 20.11–25.05 points**.
These are arithmetic bounds. Attrition alone cannot reconcile the directions.
A small increase near the cutoff can cause rejection while a larger one
farther below it still passes. The released aggregates cannot locate clean
margins for individual transitions.

The failure mode also depends on the operator. At the same cutoff the isolated
halftone condition left 604/1,020 child comparisons evaluable with 337 accepts.
Downsampling alone to 64 pixels left 1,009 evaluable with 684 accepts.
Component losses cannot be added to predict the combined operator's behavior.

## Uncertainty and scope

† The release omits joint resamples for these entries. Conservative outer
ranges containing at least 95% of the whole-lineage bootstrap distribution
are **13.32–36.81** points for the pooled 24.51-point loss, **12.04–35.02**
for crossings and **0–5.93** for acquisition. The same calculation applies
to all damaged age gaps and the pooled clean gap marked above. These ranges
bound resampling variability conditional on the cutoff. They can be wide
and do not estimate population coverage. Other brackets reproduce
the released paired 95% intervals. No trial-level independence is assumed.

For each contrast code an individual loss as +1, recovery as −1 and the rest
as 0. Let p and q be the fractions of losses and recoveries. Each sampled
lineage contributes the average of its signs. By convexity its exponential
moment is bounded by M(t) = 1 + p(exp(t) − 1) + q(exp(−t) − 1). With unknown
age overlap, the smallest possible count accepted at both ages maximizes
this bound. For 102 independent draws of whole lineages, each positive t
gives an upper tail limit (log M(t) + log(40)/102)/t with tail probability
at most 2.5%. Reverse signs for the other tail. [Replay](b2_mechanism.py)
takes the tightest grid bounds and checks the aggregate schedule.

Source is the evaluator's development report, SHA-256
`61a2cb148661b08077a5c6633b3b9d93de9842f321adf9ce633022311230f446`.
We acknowledge M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024),
[HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505).
Synthetic target edits share latent origins and may share background and hair.
Generator screening can select for quality. Pose is unknown. Upstream training
consent is unverified. Noncommercial research only, no redistribution.
No inference about elapsed years, real subjects or archive performance follows.

## One next hypothesis, unrun

**More than half the child loss will remain when the damaged probe uses its
clean crop geometry.** The [frozen test](B2_GEOMETRY_PROTOCOL.md) specifies
256 fresh synthetic lineages and one paired contrast. It compares residual
loss under fixed geometry with half the loss under native geometry, with
prespecified feasibility, uncertainty and rejection rules. No test was run.
