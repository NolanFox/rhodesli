# Documentary years and the limits of calibration

**Underpowered.** The two readers supplied identical years for 16 of 104 files. Only 13 had a plausible capture date under the revised guide. Three of those show the same full calendar date on signs held in the scene. Removing or downweighting those three changes the apparent error substantially. No estimate meets the minimum sample requirement for deciding whether to display a predicted year.

## What survived and what changed

This is a continuation after the [original cutoff](PROTOCOL_P4.md), with 22 saved reading pairs and 82 new ones. The two new readers were separate blinded contexts of the same Astra 6.3 model at extra-high effort. The original design specified two different Claude models. Related errors remain possible. The new guide required a direct link to capture. The earlier guide permitted print or document dates. No reader saw the stored estimate during the new readings.

A local Vision revision 3 replay decoded 1,110 of 1,112 files. The three groups produced 71, 37 and 135 text-bearing files against 71, 38 and 133 expected. That is at least three discrepancies despite a net change of one. The date counts agreed in all three groups (7, 13, 68). Of 88 flagged files, 59 had stored labels and 47 were in earlier pools. The remainder supplied 41 new flagged files, 29 unlabelled. The date-only fallback was frozen after the discrepancy and before assigning new images. It reproduces aggregate date controls. The lost item-level OCR output prevents proof of the original assignment.

| Pool | Paired | Identical years | Both abstained | Other |
|---|---:|---:|---:|---:|
| Earlier readings | 22 | 3 | 17 | 2 one-sided |
| Reconstructed flagged pool | 41 | 9 | 32 | 0 |
| Enriched for stored date text | 41 | 4 | 37 | 0 |

The earlier yield was 3/22 (95% Wilson 4.7–33.3%). All three give bounds, leaving 0/22 (0–14.9%) for direct evidence. The new flagged pool yielded 9/41 (12.0–36.7%), including six inscription or caption cases (6/41, 6.9–28.4%). The enriched pool supplies cases only. These intervals omit reconstruction error. No combined prevalence follows.

The responses agreed including abstentions in 102/104 cases (93.3–99.5%). Agreement on the presence of a year had κ=.930. Most pairs were joint abstentions. Two earlier disagreements had no recovered adjudication and were excluded. Even resolving both positively would leave fewer than the required 20. All assigned pools were exhausted.

## Why the reference matters

Both readers explicitly linked each sign to the date of the photograph. All six readings marked a clear matching day, month and year. The ten narrower pairs each have a clear same-year caption or inscription. Additional upper bounds did not contradict them. A retrospective caption or a posed sign can still be wrong.

Reconstructed earlier pointers were checked against the pool and both available maps. Two earlier dates were upper bounds from attached documents. Both readers described the third as a processing stamp. Treating the three as upper limits, the model predicted later dates twice, by at least 4.83 and 8.64 years. An earlier prediction cannot establish accuracy.

## Descriptive errors in years

The local CORAL ONNX model supplies an unrounded expected year from eleven decade centers spanning 1905–2005. Signed error is prediction minus reference. Brackets give 95% percentile intervals from 10,000 photo resamples within source pool, seed 20261210. They condition on the selected references and assume independent photos.

| Reference set | Mean absolute error | Mean signed error | Within 5 years | Within 10 years |
|---|---:|---:|---:|---:|
| All recorded agreements, including bounds | 8.68 [5.86, 11.59] | −1.29 [−6.87, 4.07] | 9/16 [37.5–75.0%] | 10/16 [43.8–81.3%] |
| Capture candidates including signs | 9.42 [5.97, 12.94] | −2.40 [−9.25, 4.05] | 7/13 [30.8–76.9%] | 7/13 [30.8–76.9%] |
| Caption or inscription only | 5.73 [3.40, 8.22] | +3.39 [−0.60, 7.27] | 7/10 [50–90%] | 7/10 [50–90%] |

The three signs account for all three post-1960 capture candidates. All are unlabelled. Predictions were over ten years early in every case. Their combined absolute error was 65.15 years against 57.25 across the other ten. Counting the same-day group as one unit, using its mean absolute error, gives **7.18 years over 11 units**. This exploratory sensitivity shows why era, selection and correlated events matter. The group may contain related photographs. No attribution to sign content alone is possible. Neither era has the eight examples required for the planned bias test.

Among the 13 capture candidates, five of six previously labelled photos and two of seven unlabelled photos were within five years. The ten-year counts were identical. Label availability is only a proxy for exposure during training. The stored Gemini estimates exactly matched all nine labelled recorded agreements (Wilson 70.1–100%), including the six capture candidates. Those estimates had access to the same visible text and the enriched selection used stored text. This comparison cannot establish independent generalization or model superiority.

Keep scan timestamps, upper bounds, explicit documentary dates and predictions distinct. Future validation needs independent event groups, capture references from outside the estimation inputs, and separate reporting by era and prior exposure. No archival dates were changed.
