# Exact-hash deduplication misses dozens of same-print duplicates. The tested detector is not precise enough to adopt.

**Research decision: REJECT both tested detectors (frozen rules). Keep the finding.** The archive deduplicates uploads only when two files are byte-identical. In the indexed archive that check finds **0** duplicate pairs.
A pixel-only detector flagged 134 further pairs. Two independent blinded readers agreed that **36 of a random 60 are the same photograph**: a rescan, crop or re-upload of one exposure. Extrapolated over all 134 flags, that
is about **80 same-print pairs (95% range 64–96)** that current deduplication cannot see. The detector's precision, 0.60, fell short of the pre-set 0.80 bar, so it is not adopted.

This study used no face detection, embeddings, identities, names or labels. Nothing in the archive was changed. Pair lists are kept privately and only aggregate counts appear here.

## Question and protocol
The question, systems, truth and adoption rule were frozen before the first run ([PROTOCOL.md](PROTOCOL.md); the hash history is in `PROTOCOL.sha256`). There is one pre-run amendment (A1), which fixed a circular control.
A stage-2 rule (A2) was frozen before any held-out label was seen.

| System | Definition |
|---|---|
| B0 (baseline, production) | exact SHA-256 of file bytes |
| M1 | 64-bit DCT perceptual hash, Hamming ≤ 10 |
| M2 (primary) | pHash candidates (8 nearest, plus all ≤ 16) verified by ORB + RANSAC homography (≥ 40 inliers, ≥ 0.30 inlier fraction, non-degenerate) |
| M3 (stage 2) | M2 plus inliers ≥ 250 and Hamming ≤ 14, chosen from stage-1 data |

Input: 1,110 decodable top-level indexed files; 2 did not decode. Runtime was about 4 minutes on one CPU process.

## Results

| Measure | B0 | M1 | M2 |
|---|---:|---:|---:|
| Synthetic rescans caught (n = 150: crop, scale, ±3° rotation, tone, JPEG) | 0 | 61 (40.7%) | **142 (94.7%, 95% CI 89.8–97.3)** |
| Flags on 3,000 random distinct pairs | 0 | 0 | **0** |
| Known duplicate pairs, verified without biometrics on Dec 7 (n = 2) | 0 | 2 | 2 |
| Archive pairs flagged beyond B0 | 0 | 90 | 134 |

**Blinded review.** Readers were fresh Claude Sonnet and Claude Opus contexts. They saw only side-by-side images with opaque IDs, and 20 control pairs were mixed in. Agreement on SAME_PRINT gave Cohen's κ = 0.83.

| Group reviewed | n | Both SAME_PRINT | Both SAME_SITTING | Both DIFFERENT | Split |
|---|---:|---:|---:|---:|---:|
| Random sample of M2 flags | 60 | **36** | 10 | 7 | 7 |
| Hard negatives (pHash ≤ 16, rejected by M2) | 10 | 0 | 0 | 10 | 0 |
| Random pairs | 10 | 0 | 0 | 10 | 0 |

- **M2 precision:** 36/60 = **0.60** (Wilson 95% 0.47–0.71). This fails the 0.80 lower-bound gate. The other four criteria pass: 36 ≥ 3 missed by B0, synthetic recall ≥ 0.90, 0 control false positives, and no random control judged the same. **Verdict: REJECT.**
- **Where it fails.** All 7 consensus-DIFFERENT flags were printed forms that share one template: the layout matches geometrically while the attached photographs differ. The other 17 non-positives were the same sitting
  photographed in a different exposure (10 agreed, plus 7 split SAME_PRINT/SAME_SITTING). These are related, but they are not duplicates.
- **M1 on the reviewed flags:** 31/36 consensus positives (exploratory, Wilson 0.71–0.94). But it catches only 40.7% of synthetic rescans.
- **Stage 2 (M3):** synthetic recall was 108/150 = 0.72, below the frozen 0.90 gate. **REJECT.** The held-out reader pass was not run because it could not change the verdict. The 74 unreviewed flags remain a clean held-out set.

## What this changes, and what it does not
- **New, measured fact:** at least 36 verified same-print duplicate pairs exist in the archive, and the production check misses every one of them. Statistics that count photographs or co-appearances treat these as independent
  evidence. That includes event grouping, co-occurrence and date consistency. A curator can resolve the 36 verified pairs from the private list. No automatic merge is proposed.
- **No adopted algorithm.** Neither detector met its pre-set bar. These are not face-recognition results and say nothing about recognition accuracy.
- **Limits:** the readers are models, not human ground truth (κ 0.83). It was one archive and one seed. The rescan transforms are synthetic. The extrapolation assumes the reviewed 60 represent all 134 flags.

## Next test (dormant)
Freeze a rule that suppresses template matches. For example, require agreement inside the photographic region rather than on the printed form, and keep the synthetic recall gate. Then evaluate on the 74 held-out flags with
the same blinded readers. Separately, report SAME_SITTING pairs as "related exposures" if curators find that useful.
