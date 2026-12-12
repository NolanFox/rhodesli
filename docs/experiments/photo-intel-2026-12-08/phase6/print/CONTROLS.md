# Whole-image print filter on known rescans and random pairs

The additional tile check retained every simulated rescan recovered by geometric verification. It also reduced the queue of previously unreviewed candidates from 74 to 43. **Whether the 31 removed candidates were false alarms requires independent reader judgments.** These counts alone cannot establish precision.

| System | Candidates retained | Simulated rescans found | Wilson 95% interval | Flags among random pairs |
|---|---:|---:|---:|---:|
| M2 geometric verification | 74/74 | 142/150 (94.67%) | 89.83%–97.27% | 0/3,000 |
| M3 stricter inliers and hash | 39/74 | 108/150 (72.00%) | 64.33%–78.57% | 0/3,000 |
| M2 followed by dense agreement | 43/74 | 142/150 (94.67%) | 89.83%–97.27% | 0/3,000 |

All three random flag rates have a Wilson 95% interval of 0% to 0.128%. Random pairs can share originals and may include unknown duplicates. The interval is descriptive. M2 and dense agreement cleared the prespecified point requirement of 135 simulated successes. M3 missed it. The eight missing queries were already absent from retrieval. A downstream filter cannot recover them.

## How these counts were obtained

The executed Phase 5 replay indexed 1,110 images, with two decode failures among the 1,112 in-scope paths. It reproduced every one of 134 nonidentical geometric flags and all 3,000 random controls. The stricter baseline retained 76 of the 134. The synthetic queries reuse a previous comparison set, so their results describe that specific simulation.

The [locked rule](LOCK.json) used 60 previously reviewed candidates. No threshold met both development constraints. The specified F1 fallback selected 0.275 and kept 35 of 36 consensus positives among 40 retained candidates. The remaining 74 pairs were excluded from calibration. With 43 held-out dense selections, at least 40 consensus positives are required for the [precision lower bound](PROTOCOL.md) alone. The other decision conditions still apply.

The [aggregate counts](control_counts.json) contain no source keys. The code uses the original phase-five candidate generator, an ordered refit of each selected pair and a development-only threshold. Reader comparisons and uncertainty over connected components are separate from the synthetic checks.
