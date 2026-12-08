# Photo intelligence campaign: baseline and experiment results (2026-12-08)

Coordinator: Opus 5.5 (`claude-opus-5-5`), standard mode. Research specialist: Fable 5.1 High
(response-side receipt `claude-fable-5-1`, effort `high`; 5.2 was requested but the runtime's
`fable` alias resolved to 5.1). Everything ran offline on an Intel i9-9880H CPU; no service was
woken, no paid call made, canonical embeddings untouched (challengers live in shadow files).
Receipts: `receipts/` (anonymized; identity ids are salted hashes). Inventory: `INVENTORY.md`.
Literature and ranking: `FABLE_RESEARCH.md`.

## 1. Benchmark protocol (what changed vs PRD-038)

- Ground truth = human anchors of CONFIRMED identities only (635 faces, 92 identities). Model
  candidates are never labels.
- **Exposure separation.** Faces are grouped into one exposure when they share a photo, or when two
  faces in different photos have embedding cosine >= 0.85 AND aligned-crop pixel correlation
  >= 0.90 (or cosine >= 0.97). Calibrated on the two duplicate pairs Dot verified non-biometrically
  on Dec 7 (02044/02155, 02151/02179): both are merged. 88 duplicate links among anchors; the
  635 anchors form 422 exposures. A query never sees its own exposure.
- Full gallery (all confirmed identities), misses counted. 561 closed-set queries; 63 open-set
  probes (single-exposure identities removed from the gallery, so any suggestion is false).
- **Age-gap holdout (new instrument).** For each query, same-person gallery photos within N years
  of the query are withheld (impostor galleries untouched). Photo years: Gemini labels (271 photos)
  else the production CORAL decade model (430 photos; 4.1-year mean disagreement with Gemini on 47
  overlaps). Years are estimates, so slices are labelled "estimated".
- Uncertainty: identity-level cluster bootstrap (resample people, not faces), paired for deltas.
  Pre-registered identity-hash dev/test split; nothing was tuned on test (all hyperparameters are
  literature defaults or fixed in advance).
- Negative controls: label shuffle (rank-1 19.0%, the chance rate under this identity skew), no
  exposure dedup, legacy top-5 shortlist filter.

## 2. Baseline (production: w600k_r50, best-linkage Euclidean)

| Measure | Value |
|---|---|
| Rank-1, all 561 queries | 97.3% [94, 99] (identity-macro 86%) |
| Rank-5 / MRR | 98.8% / 0.980 |
| Low-quality tercile (feature norm) | 94.1% [84, 98], identity-macro 75% |
| Legacy shortlist filter (PRD-038 style) | 98.8% on 575 kept queries |
| Correct suggestion under Tier 1 (<0.85) | 73.3% of queries |
| Unknown people given a Tier-2 suggestion (<1.30) | **100%** of 63 probes (median best distance 1.23) |
| Open-set DIR at FPIR 5% | 96.8%, threshold 1.14 |
| Verification TAR at FAR 1e-3 / 1e-2 | 5.2% / 34.6% (genuine median cosine 0.365) |
| **Age-gap holdout rank-1** | **96.9% (>=10y, 518 q / 21 people), 89.4% (>=20y, 479 / 11), 58.7% (>=30y, 380 / 9; CI 44-93)** |

Natural labels look solved because almost every query has a near-age photo of the same person.
When those are withheld, performance falls steeply. At >=30 years about 143 of 157 errors are one
father/son pair predicted as each other; the rest are mother/daughter and in-law confusions. The
failure is kin resemblance at matched ages, not random noise.

## 3. Experiments (identical protocol, same queries, paired deltas)

| Condition | All (561) | Low quality | >=20y holdout | >=30y holdout | Verdict |
|---|---|---|---|---|---|
| C0 production | 97.3 | 94.1 | 89.4 | 58.7 | baseline |
| C1 flip-TTA (r50) | +0.2 [0, +0.3] | +0.5 | +0.4 [0, +1.1] | **+1.3 [0, +1.8], P(<=0)=0.03** | small, consistent, cheap |
| C2 S-norm (inbox cohort) | +0.4 [0, +0.6] | +1.1 | +0.0 | -0.8 | no rank change worth adopting |
| C3 quality-weighted prototype | **-5.5** [-11.5, 0] | -1.6 | n/a | n/a | rejected: averaging destroys age-specific anchors (child queries -16.7) |
| C4 k-reciprocal (k1=20, k2=6, lambda=0.3) | +0.2 [-1.3, +0.9] | +0.5 | +4.8 [-1.3, +7.7] | +5.8 [-9.8, +12.0] | promising, see no-bridge check |
| C5 AdaFace IR-101 WebFace4M (flip) | -0.4 [-0.6, 0] | -0.5 | 0.0 | +0.5 | **no gain; do not swap the recognizer** |
| C5 + S-norm (pre-registered) | -0.2 | 0.0 | +0.4 | +0.5 | no gain |

Pairwise verification: k-reciprocal raises TAR at FAR 1e-3 from 5.2% to 26.1% (1e-2: 34.6% to
43.6%), which matters for the compare tool and merge review, not for top-1 identification.

Open-set: S-norm and k-reciprocal do not improve DIR at FPIR 5% (97.3% / 95.0% vs 96.8%).

<!-- DEGRADATION and NO-BRIDGE sections are appended below by the coordinator. -->
