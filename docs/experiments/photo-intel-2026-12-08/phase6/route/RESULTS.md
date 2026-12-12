# Routing whole scans for document review

**UNDERPOWERED** under the [frozen protocol](PROTOCOL.md). The layout rule sent nine files to document review, short of the required 15. All nine were consensus documents. With only nine selections, the lower Wilson precision bound was 70.09%, below the 80% target. Keep routing unchanged.

Layout flagged none of 125 consensus photographs, while tone flagged four. The two filters found different documents. Both found three, layout alone found six, tone alone found five and both missed two. The net gain of one document leaves the difference in capture uncertain. The paired interval spans a 36.36-point loss to a 47.06-point gain.

## Sampling and calibration

Of 1,112 in-scope inputs, 186 belonged to previously flagged components. One further file was a duplicate and one was unreadable. The [eligible frame](frame_counts.json) comprised 231 high-tone and 693 other files. Each stratum supplied 24 development and 72 held-out files. The two filters used identical held-out images. Each sampled file from the larger stratum carries triple the weight of one from the smaller stratum. This accounts for differences between the raw fractions and the population estimates.

The [development lock](LOCK.json) used only the two primary readers’ 48 development labels. They agreed on three documents and 45 photos. The tonal threshold was 0.725 and the layout threshold was 0.825. The weighted 5% development ceiling on ordinary photo diversion applied to both. The three development documents give little evidence about performance on other document types.

## Held-out estimates

The primary readers agreed on 16 documents and 125 photographs among 144 files. All 16 consensus documents came from the high-tone stratum. Documents accounted for 11.11% of this deliberately balanced sample. Weighting back to the eligible frame gives a descriptive estimate of 5.56%. The remaining three files count against precision if flagged, and are excluded from both class-specific denominators. The tonal rule flagged 12 files. The layout rule flagged 9.

| Rule | Measure | Raw events | Weighted | Bootstrap 95% | Effective Wilson 95% | Valid draws |
|---|---|---:|---:|---:|---:|---:|
| Tone | Precision | 8/12 | 66.67% | 36.83% to 91.67% | 39.06% to 86.19% | 10,000 |
| Tone | Document capture | 8/16 | 50.00% | 25.00% to 75.00% | 28.00% to 72.00% | 10,000 |
| Tone | Photo diversion | 4/125 | 1.52% | 0.37% to 3.09% | 0.36% to 6.20% | 10,000 |
| Layout | Precision | 9/9 | 100.00% | 100.00% to 100.00% | 70.09% to 100.00% | 9,999 |
| Layout | Document capture | 9/16 | 56.25% | 30.77% to 81.25% | 33.18% to 76.90% | 10,000 |
| Layout | Photo diversion | 0/125 | 0.00% | 0.00% to 0.00% | 0.00% to 3.62% | 10,000 |

| Layout minus tone | Difference in points | Paired 95% interval | Valid draws |
|---|---:|---:|---:|
| Precision | +33.33 | +8.33 to +63.18 | 9,999 |
| Document capture | +6.25 | -36.36 to +47.06 | 10,000 |
| Photo diversion | -1.52 | -3.09 to -0.37 | 10,000 |

Each interval uses 10,000 paired stratified draws or the Wilson approximation with an effective denominator. Undefined bootstrap ratios are excluded and counted. A zero-width bootstrap interval can reflect sparse data. The precision and photo-diversion gates use the more conservative end of the two intervals.

## Independent model readings

| Readers | Four-label agreement | Kappa |
|---|---:|---:|
| Sonnet / Opus | 142/144 | 0.937 |
| Sonnet / Gemini | 144/144 | 1.000 |
| Opus / Gemini | 142/144 | 0.937 |

Each reader also saw two presentations of four additional images on separate sheets. These checks are excluded from the accuracy estimates. Repeated labels matched for Sonnet on 4/4, Opus on 4/4, Gemini on 4/4.

## Two-of-three sensitivity analysis

The primary decision uses Sonnet and Opus alone. With two additional files counted as documents by majority vote, weighted layout capture falls from 56.25% to 40.91%. This separate comparison adds Gemini. Any three-way split becomes UNSURE. Thresholds remain fixed.

| Rule | Measure | Raw events | Weighted | Bootstrap 95% | Effective Wilson 95% | Valid draws |
|---|---|---:|---:|---:|---:|---:|
| Tone | Precision | 8/12 | 66.67% | 36.83% to 91.67% | 39.06% to 86.19% | 10,000 |
| Tone | Document capture | 8/18 | 36.36% | 15.79% to 63.64% | 16.90% to 61.63% | 10,000 |
| Tone | Photo diversion | 4/125 | 1.52% | 0.37% to 3.09% | 0.36% to 6.20% | 10,000 |
| Layout | Precision | 9/9 | 100.00% | 100.00% to 100.00% | 70.09% to 100.00% | 9,999 |
| Layout | Document capture | 9/18 | 40.91% | 19.23% to 69.57% | 20.09% to 65.59% | 10,000 |
| Layout | Photo diversion | 0/125 | 0.00% | 0.00% to 0.00% | 0.00% to 3.62% | 10,000 |

| Layout minus tone | Difference in points | Paired 95% interval | Valid draws |
|---|---:|---:|---:|
| Precision | +33.33 | +8.33 to +63.18 | 9,999 |
| Document capture | +4.55 | -27.27 to +36.85 | 10,000 |
| Photo diversion | -1.52 | -3.09 to -0.37 | 10,000 |

## Limits and verification

Reader consensus is a model judgment at sheet resolution. These estimates apply only to the eligible frame and cannot establish performance inside previously flagged components. No items were rerouted.

Coordinator scoring and lead replay matched exactly. A separate calculation checked weighted rates, Wilson bounds, pairwise agreement and all paired bootstrap intervals. [Aggregate metrics](metrics.json) include the cross-tabulations, repeatability, support checks, valid and undefined draws, and effective denominators.
