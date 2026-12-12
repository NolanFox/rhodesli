# What removing close-date references cost

**At least 100 of 302 queries lost a correct first choice under the 30+ estimated-year restriction.**
The ordinary test had only 15 errors in total. Even if all 15 were in those 302 queries,
the ordinary run got at least 287/302 (95.03%) right on that subset. The restricted run
got 187/302. The same-query decline is bounded by **33.11 to 38.08 percentage points**.
Sample composition alone cannot explain the drop. The test changed both gallery size
and reference content, so it cannot isolate aging. No improvement or deployment claim follows.

## Reconciliation of the March 31 snapshot reported December 8

| C0 gallery | Rank 1 | Reported 95% interval | Rank 5 | Labels | Weight-equivalent labels¹ | Leading error pair | Minimum lost vs ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ordinary | 546/561 (97.33%) | 94.06–98.90% | 554/561 | 29 | 4.32–4.42 | unavailable | — |
| 10+ estimated years | 499/516 (96.71%) | 92.19–98.66% | 511/516 | 21 | 3.66–4.62 | 8/17 | 2 |
| 20+ | 405/479 (84.55%) | 75.96–98.53% | 466/479 | 11 | 3.16–4.48 | 64/74 | 59 |
| 30+ | 187/302 (61.92%) | 46.84–92.32% | 281/302 | 9 | 1.49–7.10 | 102/115 | 100 |

Subtracting the headline rates gives 35.41 points on different denominators.
The restricted sets are nested. Even between 20+ and 30+, at least 115 − 74 = 41 of
302 lost correctness. Neither this argument nor the ordinary comparison requires
knowing which queries failed. The leading pair can change between rows. No evidence
here establishes a family relationship. The child-to-adult 19/19 came from one label.

**The losses themselves must be concentrated.** Only 13 of the 115 errors at
30+ involved any other pair. For L ≥ 100 lost correct choices, at least L − 13
involved the leading pair, hence at least **87 losses and 87% of all losses**.
At 20+ the corresponding floor is 49/59 (83.05%). The precise count of lost
choices within either pair remains unknown.

A remedy that leaves all leading-pair errors untouched could improve rank 1
by at most 13/302 (4.30 points) at 30+ or 10/479 (2.09 points) at 20+, even
if it fixed every other error and caused none. A five-point pooled gain here
would necessarily depend on that slice's leading pair. To assess breadth of
benefit, report results with whole independent labels given equal weight.

C0 uses stored, normalized vectors with minimum Euclidean distance per label.
The runner starts from ordinary eligible queries, excludes the query group and
removes **only same-label** references for the gap test. At least one reference
group must survive. A group needs one dated same-label member and every dated
same-label member must meet the gap. Undated members of a passing group can remain.
An undated query drops out. Other labels retain their ordinary references.
In the ordinary gallery, 548/561 had a reference within 10 estimated years and
only two had a minimum estimated gap of at least 20 years.

### Selection and dependence

* Of 3,285 stored faces, the evaluation used 635 stored confirmed anchors for
  92 labels, excluding 145 model candidates as labels. The assignments have no
  independent adjudication in this run. Only labels spanning multiple estimated
  groups enter closed retrieval. Equal-label ordinary rank 1 was **85.63%**.
  The low-norm third scored 176/187 (94.12%) per query and 74.7% per label.
* The 420 inferred groups used shared photographs, exact files and similarities
  that include baseline features. Two positive checks cannot rule out missed
  copies, split sittings or transitive overmerging. Fourteen anchors lack a
  photo mapping. The repaired group rule reduces leakage. Sources and albums
  were not independently held out. Reported dev/test query slices share a gallery.
* The 271 stored Gemini years and 430 CORAL fills are estimates. Phase 2 found
  34/130 color prints assigned pre-1955 by CORAL, including 22 pre-1950. This
  is a warning about date quality, not a measured error rate. A year threshold
  can move an entire group when a single estimate changes.
* Intervals above are the original percentile bootstrap over labels, 500 draws,
  seed 7. Each draw retains query weighting. Shared galleries, label errors and
  estimated dates remain unaccounted for. Nine clusters give fragile inference.
  The code audit preceded the repair. Neither it nor this aggregate replay
  independently reproduced model outputs.

¹ **Effective N for weight concentration only.** For counts q per label, K = (Σq)²/Σq².
The table rounds outer bounds outward. Exact counts and a variance-equivalent sample
size are unavailable. Do not use K as a binomial denominator.

Of C(635,2) pairs, 35,395 same-label and 165,154 different-label pairs cross
groups, leaving 746 within groups. All cross-group same-label pairs come from
closed labels. The 74 excluded anchors occupy 63 single-group labels, using
at least 11 within-group pairs. Thus Σq² = 561 + 2(35,395 + u), with 0 ≤ u ≤ 735,
so K lies between 314,721/72,821 and 314,721/71,351.

For the gap rows we use the published four large labels (each ≥54, one 241,
four totaling 431). All are closed because no excluded label can exceed 12.
The remaining 25 have 130 ordinary rows. The largest must survive each gap,
since excluding it leaves at most 320 − 2(28 − k) queries for k retained labels.
The replay enumerates retained totals across these three strata (241, 190, 130).
Each omitted label costs at least two rows. Within strata, balancing minimizes
squared counts and concentrating all surplus on one maximizes them. The upper
bound also subtracts the largest label's exact squared loss and at least the
squared discarded counts elsewhere from 72,821. These bounds can be loose.

## Errors when abstention is allowed

| Strict distance cutoff | Known correct | Known wrong | Known withheld | False suggestions / simulated unknown | Unknown withheld |
|---|---:|---:|---:|---:|---:|
| 0.85 | 409 | 2 | 150 | 0/63 | 63 |
| 1.30 | 546 | 15 | 0 | 63/63 | 0 |
| 1.1408813 (fitted) | 543 | 2–15 | 3–16 | 3/63 | 60 |

The strictest cutoff withheld 26.74% of 561 known queries and returned two
incorrect results among 411 suggestions. Each simulated unknown had its label
removed. Those same 63 probes set and evaluated the fitted cutoff. Its 18 known
misses include between two and 15 wrong suggestions by nesting the cutoffs.
Gap-specific abstention, unknown risk and independent calibration are unavailable.

Pair verification is a different task. Among 35,395 genuine comparisons the
true accept counts were 1,833 (5.18%) and 12,263 (34.65%) at nominal false accept
rates of 0.001 and 0.01. Corresponding false nonmatch rates were 94.82% and
65.35%. The 165,154 reused impostor pairs supplied the thresholds. Achieved
false matches and their age breakdown are absent. These dependent pairs
cannot be counted as independent trials.

## What to test next

Hold gallery size fixed and cross documented time gaps with randomized scan
damage on independent benchmark material. Count detection failures and
abstentions. Prior 16-pixel degradation started with aligned crops and the ordinary
sample had only three real sub-48-pixel queries. Strict graph results gained
2/61 and 1/42 with intervals including zero. Neither establishes a remedy.

Run `python reconcile.py` in this directory for receipt arithmetic. An independent
aggregate calculation reproduced the counts and bounds. See the [receipt](../receipts/identity_benchmark.json),
[claims audit](../receipts/claims_audit.md), [inventory](../INVENTORY.md),
[corrections](../RESULTS.md), [audit](../AUDIT.md), [phase 2](../PHASE2_RESULTS.md),
[second audit](../AUDIT_PHASE2.md), [color check](../receipts/phase2/dating_color_check.json),
[strict graph](../receipts/krecip_stratified_strict.json), [runner](../../../../scripts/run_identity_benchmark.py)
and [metric definitions](../../../../rhodesli_ml/evaluation/identity_benchmark.py).
