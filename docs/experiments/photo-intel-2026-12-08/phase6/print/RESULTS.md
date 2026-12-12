# Same-print review on previously unreviewed pairs

**ADOPT for offline curator review only** under the [frozen rule](PROTOCOL.md). The filter shortened the queue from 74 pairs to 43. It removed 28 of 31 pairs without two SAME_PRINT votes and lost three of the 43 consensus positives. Precision rose by 34.9 percentage points. This decision authorizes no application integration, production changes or automatic merges.

No development threshold met both the 95% precision target and the minimum of 15 selections. The prespecified F1 fallback in the [development-only lock](LOCK.json) fixed a dense agreement threshold of 0.275 before any new reader outcomes were released. The unit is an image pair. A positive requires independent SAME_PRINT votes from both primary readers. Every other outcome counts against the precision of a selected pair. Recovery uses the consensus positives among these 74 M2 flags as its denominator.

| Filter | Precision | Wilson 95% | Recovery | Wilson 95% | Decision |
|---|---:|---:|---:|---:|---|
| M2 | 43/74 (58.1%) | 46.7% to 68.7% | 43/43 (100.0%) | 91.8% to 100.0% | REJECT |
| M3 | 37/39 (94.9%) | 83.1% to 98.6% | 37/43 (86.0%) | 72.7% to 93.4% | REJECT |
| M2 + dense | 40/43 (93.0%) | 81.4% to 97.6% | 40/43 (93.0%) | 81.4% to 97.6% | ADOPT |

M2 fell short on both precision conditions. M3 reached the highest point precision but recovered only 108 of 150 simulated rescans, below the minimum of 135. Dense agreement recovered 142 and flagged none of 3,000 random pairs. Its observed 40 positives were exactly the minimum needed to clear the precision bound with 43 selections. One fewer positive at this queue size would have reversed the verdict.

## What the filter removed

Of 13 pairs the two primary readers called different exposures at the same sitting, the filter removed 11. It removed all 16 pairs they both called different images. Of the two pairs where the readers split between the same print and the same sitting, one remained. Thus two same-sitting pairs and one disputed pair account for the three selections without two SAME_PRINT votes. The labels did not distinguish shared printed forms from other different images, so the form-specific effect remains unknown.

## Dependence and overlap

Of 74 pairs, 38 share no file with the development set. Of these, 36 lie in graph components untouched by development. Every paired bootstrap draw resamples entire connected components from the full flag graph. The table gives precision within each subset, then the intervals on all held-out pairs. Changes are in percentage points relative to M2.

| Filter | No common file | Separate components | Precision 95% | Change 95% | Undefined draws |
|---|---:|---:|---:|---:|---:|
| M2 | 28/38 (73.7%) | 28/36 (77.8%) | 39.5% to 79.3% | +0.0 to +0.0 | 0/10,000 |
| M3 | 25/27 (92.6%) | 25/27 (92.6%) | 87.3% to 100.0% | +16.2 to +55.8 | 0/10,000 |
| M2 + dense | 26/29 (89.7%) | 26/29 (89.7%) | 84.2% to 100.0% | +14.5 to +53.4 | 0/10,000 |

Among the 38 pairs sharing no file with development, the dense filter recovered 26 of 28 positives (92.9%, Wilson 95% interval 77.4% to 98.0%). The held-out edges span 44 components. The paired intervals account for repeated files within components. They cannot account for shared reader errors or undiscovered relations between components.

## Blinded readings

The reference labels come from blinded model readers. The packet mixed 74 previously unreviewed pairs with ten random and six close rejected controls. The primary readers agreed on SAME_PRINT for 0/10 random and 0/6 close controls. See the [executed controls](CONTROLS.md) for the 150 rescans and 3,000 random comparisons.

| Readers | Binary agreement on 74 | Binary kappa | Four-label disagreements |
|---|---:|---:|---:|
| Sonnet / Opus | 72/74 | 0.944 | 2/74 |
| Sonnet / Gemini | 70/74 | 0.889 | 4/74 |
| Opus / Gemini | 70/74 | 0.889 | 4/74 |

For ambiguous cases Opus used its own scripts to overlay regions of the supplied sheets. Sonnet and Gemini judged by eye. The readers did not receive method code or scores. Overlay comparison may favor geometric agreement. This is reader consensus at sheet resolution, without independent archival verification.

Gemini supplied a secondary vote only. With at least two of three SAME_PRINT votes, the following counts would result. This comparison cannot change the decision.

| Filter | Majority precision | Majority recovery |
|---|---:|---:|
| M2 | 43/74 (58.1%) | 43/43 (100.0%) |
| M3 | 37/39 (94.9%) | 37/43 (86.0%) |
| M2 + dense | 40/43 (93.0%) | 40/43 (93.0%) |

## Reproduction

Independent scoring and lead replay agreed exactly. A separate calculation checked the primary counts, Wilson intervals, overlap sets and kappa. [Aggregate metrics](metrics.json) include every gate failure and the descriptive four-way response tables. Evaluation is conditional on M2. Real duplicates missed by M2 remain unmeasured. No estimate of archive-wide recall or authorization for automatic action follows from this study.
