# Tiling recovers small faces, with an uncertain gain across the target photographs

**Research decision.** Keep the present boxes. A 2×2 pass increased weighted recall by **2.33 percentage points** (95% paired interval 1.33–3.96). That falls short of the prespecified 3-point action threshold, and the interval still includes 3. A 3×3 pass recovered no additional consensus faces. No archive records were changed.

The original deadline yielded just three paired photos, 39 agreements among 41 eligible boxes from each arm, 38 stored hits and 39 tiled hits. That run is underpowered. Everything below concerns a **separate continuation** of the original 32-photo draw, with substituted model readers in part of the sample. See [sample recovery and licences](CONTINUATION.md) and [the frozen protocol](PROTOCOL_P4.md).

## Agreement and scope

Both readers completed all 32 images. The first supplied 313 boxes and the second 320. Seven drawings or other art objects per reader were excluded. Greedy one-to-one matching by decreasing intersection over union (IoU) at 0.30 yielded 283 agreements. Matching remaining boxes whose centres each lay inside the other added four. This gives F1 = 2 × 287 / (306 + 313) = **.927** [.875, .963], clearing .85. IoU alone gives .914 [.848, .958].

| Paired model readers | Photos | Eligible boxes | Agreements | F1 [95% interval] |
|---|---:|---:|---:|---|
| Opus and Sonnet | 13 | 126 + 126 | 119 | .944 [.925, .960] |
| Opus and Astra | 19 | 180 + 187 | 168 | .916 [.820, .972] |

The instrument changed because the original provider pool was constrained. These are disjoint photos with different difficulty. The groups cannot rank readers. Neither pair supplies human ground truth. Per-group weighted gains were 2.14 [0.91, 4.49] and 2.30 [1.00, 4.71] points. Neither subgroup changes the decision.

Of 287 agreements, both readers marked 231 clear. One independent Opus reviewer saw 69 randomized regions, without proposal sources or scores. The regions represented 82 checks after exact rectangle deduplication. Of these regions 3 were clear faces, 31 hard faces and 35 nonfaces. Twenty confirmed annotation-only candidates extend the denominator to 307. A detection found only via a detector proposal is excluded from the denominators. A model reviewer can share errors with the first arm.

## Recall

The tables show the raw fraction, pooled percent with a 95% interval, then the population-weighted percent and interval for the 125 eligible photos. The bootstrap drew photos with replacement within each of the three strata, keeping their paired systems together, for 10,000 draws using seed 20261210. Weighted estimates divide weighted successes by weighted opportunities. The denominator differs by tier and the population weights are 1, 2 and 6.6. A degenerate bootstrap endpoint of 100 means no observed errors in that tier.

- A0 uses unique stored boxes. A reruns the full image at 640. A found all 278 stored boxes and emitted five additional boxes. This checks consistency with storage.
- B requests 1024 on the full image. It is a sensitivity check. Runtime output-shape warnings make hardware or exported-model equivalence uncertain.
- C2 combines the full image and 2×2 tiles at 640. C3 also adds 3×3 tiles. Both use 25% overlap, score ≥.50 and greedy suppression at IoU .40. Tiles are rescaled before the pass.
- Detections compete one-to-one against all objects at IoU ≥.30 before selecting the tier. Art and detections centred in ignore regions do not count as false positives.

### Clear agreements

| System | Hits | Pooled % | Weighted % |
|---|---:|---:|---:|
| A0 | 227/231 | 98.3 [96.6, 99.6] | 99.4 [98.6, 99.9] |
| A | 229/231 | 99.1 [97.5, 100.0] | 99.7 [99.1, 100.0] |
| B | 230/231 | 99.6 [98.5, 100.0] | 99.8 [99.3, 100.0] |
| C2 | 231/231 | 100.0 [100.0, 100.0] | 100.0 [100.0, 100.0] |
| C3 | 231/231 | 100.0 [100.0, 100.0] | 100.0 [100.0, 100.0] |

### All agreements

| System | Hits | Pooled % | Weighted % |
|---|---:|---:|---:|
| A0 | 261/287 | 90.9 [86.1, 94.5] | 96.5 [93.7, 98.1] |
| A | 265/287 | 92.3 [86.9, 96.2] | 96.9 [94.2, 98.5] |
| B | 276/287 | 96.2 [93.4, 98.3] | 98.1 [95.9, 99.3] |
| C2 | 282/287 | 98.3 [96.2, 99.7] | 98.8 [96.9, 99.9] |
| C3 | 282/287 | 98.3 [96.2, 99.7] | 98.8 [96.9, 99.9] |

### Including verified single-reader boxes

| System | Hits | Pooled % | Weighted % |
|---|---:|---:|---:|
| A0 | 268/307 | 87.3 [81.8, 91.4] | 94.5 [91.0, 96.7] |
| A | 272/307 | 88.6 [82.4, 93.3] | 94.9 [91.5, 97.1] |
| B | 285/307 | 92.8 [89.7, 95.2] | 96.0 [93.3, 97.9] |
| C2 | 291/307 | 94.8 [92.0, 97.0] | 96.9 [94.4, 98.6] |
| C3 | 292/307 | 95.1 [92.4, 97.3] | 96.9 [94.5, 98.7] |

### What changes the decision?

The enriched sample alone shows +7.32 [4.32, 11.19] points. Selection for extra detections explains why that number should not guide a domain-wide decision. The leave-one-photo-out weighted gain ranges from 2.00 to 3.01 points with the retained sample weights. Using only IoU to establish agreement gives +2.17 [1.22, 3.73]. Tightening detection IoU to .50 gives +1.90 [0.02, 4.47]. Mutual centre matching for detection gives +2.33 [1.33, 3.96].

A0, A, B, C2 and C3 emitted 278, 283, 296, 312 and 324 detections. They left 4, 4, 3, 11 and 15 unmatched boxes, respectively. The blinded checker judged 1, 1, 1, 6 and 7 of these to be nonfaces. The weighted increment for C2 over A0 was .048 [.008, .096] per photo, below the .10 limit. C3 added .008 [0, .024] per photo and zero consensus recall points [0, 0]. Thus C3 fails the general-improvement rule. See [per-photo counts](BOX_COUNTS.md).

A0 meets the adequacy rule for clear agreements only. The finding applies to the selected domain and this annotation instrument. The primary rule excludes the hard cases. Zero-output files, faces missed by both readers and other archives cannot be judged from this comparison.

### Scale at 640 pixels

| Width at detector scale | A0 hits | Wilson 95% interval |
|---|---:|---:|
| Below 8 | 0/4 | Counts only |
| 8 to under 12 | 6/10 | 31.3–83.2% |
| 12 to under 16 | 17/24 | 50.8–85.1% |
| 16 to under 24 | 107/113 | 88.9–97.5% |
| 24 or more | 131/136 | 91.7–98.4% |

The below-12 group has 6/14 hits [21.4%, 67.4%]. The 16+ group has 238/249 [92.3%, 97.5%]. Fourteen falls one short of the minimum 15. The proposed scale mechanism therefore remains untested under its own rule. Wilson intervals here are descriptive and ignore within-photo dependence.

The [evaluator](box_evaluation.py) consumes de-identified arrays of box geometry. The private arrays, seeds, review assignments and rendering receipts are retained separately. The public test uses synthetic geometry only.
