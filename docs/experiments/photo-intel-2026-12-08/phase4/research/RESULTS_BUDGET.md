# What can 36 reviews find?

Of 180 new photographs, the two readers graded 31 sampled crops hard to read on average. Choosing the 36 lowest resized Laplacian scores (L) found 22. Choosing the 36 smallest boxes found 18. **Prioritizing by L merits further testing against random review. There is no demonstrated advantage over size.** Seven hard crops escaped both lists. Keep a route for review outside any priority queue.

| Selection | Hard in 36 | Yield | Fraction of 31 recovered | Yield gain over random, percentage points with 95% interval |
|---|---:|---:|---:|---:|
| Low L | 22 | 61.1% | 71.0% | +43.9 [26.7, 59.4] |
| Small box | 18 | 50.0% | 58.1% | +32.8 [19.4, 48.3] |
| Simple random, expected | 6.2 | 17.2% | 20.0% | reference |

L minus size was +11.1 points [−2.8, 22.2]. The lists overlapped on 21 photographs. Of the 31 hard cases, both found 16, L alone found six and size alone found two. Conditional on this pool, the exact hypergeometric probability of at least 22 hard cases in a simple random review was 3.50 × 10⁻¹². That probability says nothing about performance on another collection.

## Sampling and checks

Of 1,112 files, 559 were excluded for prior use, two for decoding and one for orientation. The difference-hash filter removed no further cases. We sampled one stored box uniformly per eligible file, shuffled the 550 files and took the first 180 without replacement. Related prints could remain. Photographs without stored boxes fall outside the question. Larger groups get the same photo weight as smaller ones.

Each reader scored 192 randomized views including 12 hidden repeats. Gemini 4 Neon High used four contexts of 48 views, Astra 6.3 used one context. Each saw the same coded sheets. The design withheld scores and target lists. Complete masking of the native dispatch cannot be independently verified. The sheets can contain incidental visual clues. Repeat grades matched exactly on 11/12 and 12/12 respectively and were within one point on all 12 for both. First-appearance rank correlation was .860. No pair differed by two or more grades.

The [protocol](REVIEW_BUDGET.md), sampler, rating guide, metric and prior draw were hashed before sampling. The [scorer](score_budget.py) was written outside that freeze. The primary result was reconstructed separately using the protocol, fixed scores and first grades. Hard means a mean grade of two or lower. Both readers individually scored all 31 such cases at most two. The intervals reselect both lists in each of 10,000 paired resamples of 180 photos, with the predefined seed. The PCG64 random-number generator and linear percentile interpolation are exploratory implementation choices. The intervals describe photo variation conditional on these two readers. They omit reader and archive variation.

## Sensitivity and misses

| Hard definition | Hard | Found by L | Found by size | L gain over random, points [95% interval] | L gain over size, points [95% interval] |
|---|---:|---:|---:|---:|---:|
| Gemini alone | 40 | 25 | 20 | +47.2 [30.6, 62.2] | +13.9 [−2.8, 25.0] |
| Astra alone | 37 | 23 | 20 | +43.3 [28.9, 57.8] | +8.3 [−5.6, 22.2] |
| Both at most two | 31 | 22 | 18 | +43.9 [26.7, 59.4] | +11.1 [−2.8, 22.2] |

An independent replay of the draw and both rating sets confirmed the primary counts and intervals. It caught a transcription error in the Astra-only row. The corrected upper endpoint is 57.8 points.

Either reader flagged grain, halftone or damage in 89 photos. They accounted for eight of L's nine misses. These are overlapping descriptions of the pictures, with no causal attribution.

| An independent replay of the draw and both rating sets confirmed the primary counts and intervals. It caught a transcription error in the Astra-only row. The corrected upper endpoint is 57.8 points.

Either reader flagged | Photos | Hard | L found | Size found | Both missed |
|---|---:|---:|---:|---:|---:|
| Grain or halftone | 80 | 13 | 6 | 5 | 6 |
| Damage | 18 | 2 | 0 | 0 | 2 |
| Either | 89 | 14 | 6 | 5 | 7 |
| Native box below 32 pixels by geometric mean | 1 | 0 | 0 | 0 | 0 |

A review score cannot establish whether a better scan exists. Human validation, a separate archive and a way to find missed damaged photographs remain open. No record or review queue was changed.
