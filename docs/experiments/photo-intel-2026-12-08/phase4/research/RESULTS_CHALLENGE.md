# Directional edges lost on real disagreements

Keep the resized Laplacian as a **review-order aid only**. The directional score resisted synthetic noise, yet selected the better-rated crop in only 19 of 54 decisive comparisons. Its upper confidence limit was below the predeclared 60% target. No rating, label or queue changed.

## How the comparison was protected

The [decision rule](QUALITY_CHALLENGE.md) and [CPU implementation](quality_challenge.py) were hashed before sampling. Source names were reconciled against the earlier assignments before the draw. Of 1,112 files, 391 had prior assignments, two failed decoding and one had a rotated orientation. A whole-frame difference hash excluded no additional near-duplicates. There were 718 eligible files. Reprints with different crops, or shots of the same scene, could still be related.

One stored crop per photograph. After holding 24 random controls aside, 694 remained for pairing. Take 72 disjoint pairs of comparably sized boxes where L and G strongly disagree. Give each arm the same shuffled 168 crops plus 12 hidden repeats. Each rating is for visible detail on a five-point scale. The coded sheets omitted pairing, strata, numerical scores and other ratings. The native dispatch could not be fully audited for additional context.

The first arm used three separate Gemini 4 Neon High contexts, 60 views each. The second used a single Astra 6.3 context at extra-high effort. On hidden repeats, exact matches were 11/12 and 12/12. Both met the one-point tolerance on 12/12. First appearances had rank correlation .826 across arms, above .60. The repeat checks include possible context changes. These are model judgments. Human agreement remains unknown.

## Primary decision

Intervals in this section are two-sided exact binomial 95% intervals on untied pairs. Each arm alone is a sensitivity analysis.

| Judge | G wins | L wins | Ties | G share of decisions |
|---|---:|---:|---:|---:|
| Mean of first ratings | 19/54 | 35 | 18 | 35.2% [22.7, 49.4] |
| First arm | 15/47 | 32 | 25 | 31.9% [19.1, 47.1] |
| Second arm | 13/40 | 27 | 32 | 32.5% [18.6, 49.1] |

G chose a crop at least one mean point worse in 24 pairs, including three with gaps of at least two. The 54 decisions clear the minimum 36. The interval assumes independent pairs. Selecting large disagreements and restricting box sizes changes the population. These numbers cannot estimate a whole-archive gain or loss.

## What failed

When either reader flagged grain, halftone or damage on just one side, G won 13/32 [23.7%, 59.4%]. It won 13/27 [28.7%, 68.1%] when the flagged side was L's pick, and 0/5 when it was G's. For two flagged sides G won 2/6. For neither it won 4/16 [7.3%, 52.4%]. Tags are secondary observations made by the raters. They do not isolate a causal mechanism.

Removing directionality by using total gradient energy picked the same side as G on all 72 pairs. Smoothing before computing L won 33/54 [46.9%, 74.1%]. The selected pairs give no evidence that directional alignment supplies an advantage over total gradient energy. On the separate 24 random controls, rank correlation with mean ratings was .709 for L, .739 for smoothed L, .387 for G and .446 for total energy. The small difference between L variants requires a fresh test.

| Degraded copy outranked its original | Plain L | Smoothed L | G | Total energy |
|---|---:|---:|---:|---:|
| Blur alone | 0/24 | 0/24 | 0/24 | 0/24 |
| Blur plus noise | 24/24 | 1/24 | 0/24 | 0/24 |

Exact 95% limits are 0–14.2% for 0/24, 0.1–21.1% for 1/24 and 85.8–100% for 24/24. This control shows that noise can fool L. Artificial immunity alone did not predict better choices on these scans. Avoid using any of these metrics to discard a crop.

## Reproduction

Run `python -m pytest test_quality_challenge.py test_score_g.py` in this directory for synthetic checks. The [aggregator](score_g.py) reads a trial file and two separate rating files. The [fixture](test_score_g.py) illustrates their schema. It checks pairing, deck order, counts, repeated views, missing input and ties. The photographs, crosswalk and raw ratings stay private. Reproduction of the empirical sample requires those inputs.
