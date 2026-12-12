# Corner transfer after a simulated rescan

**REJECT** under the [frozen rule](PROTOCOL.md). Protocol SHA-256 `626a34f5a6cb70a32fefaea6f7f09bc2bbf5151f8e9151c47fdb8ca66fa6515e`.

RootSIFT corrected all ten severe cases where ORB failed. The protocol required at least 16 more successes, a gain of ten percentage points. With ORB already at 150 of 160, even perfect transfer could only add 6.25 points. The other four criteria passed. The observed gain is positive, but too small for the planned change.

The same 160 held-out originals supply one light and one severe query each. Success requires every corner within 1% of the original diagonal. Missing estimates are failures.

| Condition | Pipeline | Success | Rate and Wilson 95% interval | Abstained | Returned but inaccurate |
|---|---|---:|---|---:|---:|
| light | ORB | 160/160 | 100.00% (97.66% to 100.00%) | 0 | 0 |
| light | RootSIFT | 160/160 | 100.00% (97.66% to 100.00%) | 0 | 0 |
| severe | ORB | 150/160 | 93.75% (88.88% to 96.57%) | 1 | 9 |
| severe | RootSIFT | 160/160 | 100.00% (97.66% to 100.00%) | 0 | 0 |

## Paired gain

- Light gain was +0.00 percentage points (paired bootstrap 95% interval +0.00 to +0.00). RootSIFT alone succeeded on 0 and ORB alone on 0.
- Severe gain was +6.25 percentage points (paired bootstrap 95% interval +3.125 to +10.00). RootSIFT alone succeeded on 10 and ORB alone on 0.

## Worst-corner error

Median / 90th percentile as a percentage of the reference diagonal. The all-query column counts every missing estimate as infinite error.

| Condition | Pipeline | All queries | Returned fits |
|---|---|---|---|
| light | ORB | 0.11% / 0.31% | 0.11% / 0.31% |
| light | RootSIFT | 0.01% / 0.03% | 0.01% / 0.03% |
| severe | ORB | 0.17% / 0.64% | 0.17% / 0.64% |
| severe | RootSIFT | 0.03% / 0.07% | 0.03% / 0.07% |

## Distinct-file controls and limits

- ORB accepted 0/160 controls (Wilson 95% interval 0.00% to 2.34%).
- RootSIFT accepted 0/160 controls (Wilson 95% interval 0.00% to 2.34%).

Controls could include undiscovered duplicates. Their circular pairing reuses each original, so the binomial intervals for controls are descriptive. Both pipelines received the original directly. These data measure geometric accuracy on simulated queries only. They cannot establish retrieval recall, real rescan accuracy or an archive-wide duplicate rate. Any adoption applies to further offline evaluation only.

## Verification

[Aggregate measurements](metrics.json) were computed with Python 3.11.9, OpenCV 4.10.0 and NumPy 1.26.4. The split contained 24 reserved and 160 held-out distinct originals. No file or file digest overlapped a previously flagged endpoint or a prior synthetic source. Replaying the saved corner coordinates reproduced the aggregate JSON byte for byte. An independent distance calculation reproduced the success, abstention and inaccurate-fit counts in all four cells.
The original Phase 5 verifier independently reproduced all 480 ORB acceptance decisions across both conditions and the distinct-file controls.
