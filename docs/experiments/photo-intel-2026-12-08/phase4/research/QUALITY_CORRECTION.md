# Phase 3 legibility correction

The earlier 86-face result covered the first batch. Both model raters completed another 208 crops, and the later measurements were never reflected in the Phase 3 summary. The reconstruction recovers 294 of 294 rating pairs. These come from 45 of the 47 double-annotated photographs. The other two yielded no consensus face. Each annotation required one-to-one overlap at IoU ≥0.30. All 294 are eligible for pixel metrics, but only the 199 stored matches across 40 photographs have a stored quality scalar.

The rank correlations below use the mean blind rating as target. The agreement row compares the two raters. Intervals are percentile 95% intervals from 10,000 resamples of whole photographs, retaining every eligible face on each selected photograph with its resampling multiplicity. The full and first-batch estimates agree with the recovered pre-interruption summaries to displayed precision.

| Measurement | First batch, 86 crops on 21 photos | Full, 294 crops on 45 photos | Excluding the stage photograph, 172 crops on 44 photos |
|---|---|---|---|
| Rater agreement | .890 [.811, .942] | .832 [.722, .948] | .924 [.877, .955] |
| Laplacian variance, 112 × 112 | .673 [.462, .808] | .316 [.144, .752] | .677 [.533, .774] |
| Laplacian variance, native | −.098 [−.490, .345] | −.338 [−.452, .077] | −.120 [−.353, .138] |
| Stored scalar, eligible cases only | −.165 [−.397, .155] | .202 [−.102, .452] | .084 [−.161, .336] |
| Eligible scalar cases | 85 on 20 photos | 199 on 40 photos | 165 on 39 photos |

The frozen reliability gate of .60 is met. The prespecified rule validates a triage metric at rho ≥.60 and lower endpoint ≥.50, rejects one when the upper endpoint is <.40, and leaves intermediate results inconclusive. On the full eligible data the stored scalar changes from rejected to inconclusive, the resized Laplacian remains inconclusive and native sharpness remains rejected. No measure among these three qualifies for triage across this sample.


## Scope of this correction

The first batch and full set overlap. The reconstruction checks two historical calculations against retained, independently written ratings. It adds no new raters. Representative archival triage would require an out-of-sample check using stored boxes, with the image as the resampling unit. Quality here means the legibility of a crop to a model reader. These observations do not measure a person's ability to recognize someone.

See [the original quality protocol](../../phase3/PROTOCOL.md) and [the held-out protocol](PROTOCOL_P4.md). Other metrics and the colour experiment are outside this correction.
The single stage image contributes 122 of the 294 pairs and 88 of the 95 misses. Excluding it changes the apparent performance of the resized Laplacian. This is a sensitivity check. The full prespecified result governs the decision. Only seven misses remain across the other 44 photographs, below the 15 needed for the protocol's miss analysis. No inference about a recognition ceiling follows.
