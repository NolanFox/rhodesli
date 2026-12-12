# P5-DEDUP: non-biometric near-duplicate photograph detection (frozen before any run)

Frozen 2026-12-12 ~02:06Z by the coordinator (Opus 5.5, Claude capacity; Codex is near its gate). Nothing below may change after the first run. Amendments go in a dated section, never in place.

## Question
The archive deduplicates uploads only by exact SHA-256 of the file (`file_hashes.json` / upload pipeline). A second scan, crop, resize or recompression of the same physical print gets a new hash.
Duplicate exposures inflate co-occurrence, event-grouping and date-consistency statistics, and they waste curator review. **How many same-print duplicates does exact-hash dedup miss in the indexed archive?**
**Can a purely pixel-level method, with no faces, embeddings, identities or labels, find them with high precision?**

## Scope and boundaries
- Input: top-level indexed image files in `raw_photos/` (the 32 un-ingested files in subfolders are excluded). No face detection, embeddings, identity data, names or GEDCOM are used.
- No archive mutation. Output is aggregate counts plus a private pair list (campaign dir only). No merges, deletions or relabeling. The public repo gets code and aggregate numbers only, never filenames.

## Systems
- **B0 (baseline):** exact SHA-256 of file bytes (current production behaviour).
- **M1:** 64-bit DCT perceptual hash. Grayscale, 32×32 area resize, 2-D DCT, top-left 8×8 without DC; bit = coefficient > median. Pair flagged if Hamming ≤ 10.
- **M2 (primary):**
  - Candidate generation: for each image, its 8 nearest neighbours by M1 Hamming plus every pair ≤ 16.
  - Geometric verification: ORB (1500 features) on grayscale with max side 800; Lowe ratio 0.75; RANSAC homography with a 5 px reprojection threshold.
  - A pair is flagged if inliers ≥ 40, inliers / good matches ≥ 0.30, and the homography is non-degenerate (|det(H[:2,:2])| in [0.2, 5]).

## Truth and controls
1. **Synthetic rescans (recall):** a seeded random sample (seed 20261212) of 150 indexed images.
   - Each gets one rescan built from a fixed transform chain: crop 2–8% per side, scale 0.5–0.9, rotation ±3°, gamma 0.8–1.25, contrast 0.85–1.15, 50% grayscale, and JPEG quality 55–85.
   - Recall = fraction of (original, rescan) pairs flagged when the rescan is queried against the full index plus the rescans.
   - **Synthetic false positives:** 3,000 seeded random pairs of distinct indexed images that M2 did not flag as archive candidates and that neither of the two readers judged the same; count flags.
2. **Real archive (precision and yield):**
   - All M2-flagged pairs among indexed images are collected, after removing pairs already identical under B0.
   - If more than 60 remain, a seeded random sample of 60 is used.
   - Controls are mixed in, with no marking: 10 random distinct pairs and 10 "hard negatives" (M1 ≤ 16 but rejected by M2).
   - Each pair is rendered side by side at fixed height with an opaque ID; the order is shuffled (seed 20261212).
   - **Two independent blinded readers,** each a fresh Claude subagent context, one Sonnet and one Opus. They see only the pair image and the instructions, with no method or score.
   - Labels: `SAME_PRINT` (the same exposure or photograph; any scan, crop, tone or border difference allowed), `SAME_SITTING` (same occasion, different exposure), `DIFFERENT`, `UNSURE`.
   - Truth positive = **both** readers `SAME_PRINT`. Disagreements are reported separately and count as non-positive (conservative).
3. **Known positives:** Dot's two non-biometrically verified duplicate pairs (Dec 7; IDs held privately). Report whether B0, M1 and M2 catch each.

## Endpoints
- **Primary:** M2 real-archive precision (consensus SAME_PRINT / M2 candidates reviewed), with a Wilson 95% interval, and the **count of consensus SAME_PRINT pairs missed by B0**.
- **Secondary:**
  - synthetic recall of B0, M1 and M2;
  - synthetic false positives of M1 and M2;
  - M1 precision on the subset of reviewed pairs it also flags;
  - reader agreement (Cohen's κ on `SAME_PRINT` vs not);
  - control-pair outcomes.

## Action criterion (frozen)
**ADOPT** as an advisory, review-only near-duplicate report for curators (no automatic merge, deletion or upload block) only if all of these hold:
- M2 precision's Wilson lower bound ≥ 0.80 with ≥ 15 reviewed candidates;
- ≥ 3 consensus SAME_PRINT pairs missed by B0;
- M2 synthetic recall ≥ 0.90 with 0 synthetic false positives in 3,000 control pairs;
- no control random pair judged SAME_PRINT by consensus.

Otherwise: **REJECT** or **UNDERPOWERED**, reported as such. No threshold tuning after seeing the reader labels.

## Amendment A1 (02:08Z, before any run, no data seen)
Synthetic false-positive control as written is circular: pairs M2 "did not flag" cannot be flags. Replacement: draw 3,000 seeded random pairs of distinct indexed images. Every M2 flag among them is a
false positive **unless** that pair is consensus SAME_PRINT in the reviewed set; if it was not sampled for review, it is reported as "unverified flag". The adoption rule reads "0 false positives" under this
definition.

## Stage-1 outcome (recorded 02:19Z, unchanged by anything below)
Under the frozen rule, M2 is **REJECTED**: precision 36/60 = 0.60, Wilson 95% [0.47, 0.71], against a required lower bound of 0.80. Every other criterion passed. The stage-1 numbers are final.

## Amendment A2: stage-2 confirmatory test on held-out flags (frozen 02:19Z, before any held-out label is seen)
- **Exploratory observation (stage-1 data only, in-sample):** the false positives were printed forms sharing one template (7) and same-sitting different exposures (17). True duplicates had more inliers and lower pHash distance.
- **Rule M3, chosen from stage-1 data:** M2 flag AND inliers ≥ 250 AND pHash Hamming ≤ 14. In-sample it keeps 35/36 consensus positives at 35/37 precision. That is optimistic because it was fitted to these pairs.
- **Held-out set:** the 74 M2-flagged real pairs **not** reviewed in stage 1. All 74 go to the same two blinded readers, and so do 10 new random distinct pairs plus 6 new hard negatives, shuffled with seed 20261213. The labels and reader instructions are the same.
- **Stage-2 adoption rule for M3** (all must hold):
  - M3 precision on held-out pairs it flags has a Wilson lower bound ≥ 0.80, with ≥ 15 flagged;
  - ≥ 3 consensus SAME_PRINT pairs;
  - M3 synthetic recall ≥ 0.90 on the same 150 rescans;
  - 0 consensus SAME_PRINT among the random controls.

  M3's share of held-out consensus positives is reported, not gated. ADOPT means an advisory, review-only curator report: no automatic merge, deletion or upload block, and it reaches production only through separate owner approval.

## Stage-2 outcome (02:21Z)
M3 synthetic recall is 108/150 = 0.72, below the frozen 0.90 gate, so **M3 is REJECTED** whatever its held-out precision. The held-out reader pass was therefore **not run**: it could not change the
verdict. This saved the budget, and the 74 held-out flags remain unreviewed for a future test. (Direct pairwise verification flags 150/150 rescans; the pipeline's 142/150 loses 8 at candidate generation.)
