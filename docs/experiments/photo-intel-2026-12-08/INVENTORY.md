# Photo intelligence: verified inventory of prior work (2026-12-08)

Campaign: photo-intel-2026-12-08 (Opus 5.5 coordinator, Fable 5.1 High research specialist).
Verified against the repo at `origin/main` 7c466f18 and the local offline data snapshot
(`data/embeddings.npy` and `data/identities.json`, both last written 2026-03-31). Postgres was
not woken; where live state may differ from the snapshot, that is stated.

## Actual recognition stack (corrected)

| Doc claim | Verified reality | Evidence |
|---|---|---|
| "AdaFace (PFE, 512-dim)" (ML_ROADMAP) | InsightFace buffalo_l: SCRFD-10GF detector (`det_10g`) + ArcFace ResNet-50 trained on WebFace600K (`w600k_r50`). Re-embedding the stored crops reproduces every stored vector at cosine 1.0000. | `core/ingest_inbox.py:340-348`; `face_crop_cache.py` smoke check |
| PFE uncertainty | `sigma_sq` is a uniform scalar derived from `det_score`, not a learned uncertainty, so "MLS" figures in older docs behave like Euclidean distance. | `core/embeddings_io.py:46-70`, `core/clustering.py:140` |
| Stored `quality` | The raw (pre-normalization) ArcFace feature norm. Usable as a free quality proxy. | stored vs recomputed norm match exactly |
| One detector | Mixed: the main ingest uses `det_10g`; AD-114 hybrid path uses `det_500m`. 171 of 3,285 stored faces (5.2%) are only re-found in a local window around their stored box, and 5 are not re-found at all. | `face_crop_cache` status counts |

## Status of earlier work

| Item | Status | Notes |
|---|---|---|
| Two-tier auto-clustering (AD-179/183) | Implemented, live | Scores against anchors **and model-proposed candidates** (`core/identity_scoring.py:11-22`). Measured effect on the benchmark: +0.2 pt rank-1, CI includes 0. |
| Isotonic calibration (AD-149/152) | Implemented, live | Not re-tested here. |
| PRD-038 prototype-bank reranker (AD-220/224) | Experiment, failed to improve | See "Why the reranker changed 0 of 470" below. |
| Embedding adapter harness (AD-222) | Experiment harness, never promoted | Not re-run. |
| Active-learning queue (AD-221) | Implemented, wired into review UI | Not re-tested. |
| Family Cluster Score (AD-235) | Partially wired | Kinship gap 0.07 in embedding space. |
| Temporal auditor (`audit_temporal_consistency.py`) | Implemented, runs, **not wired to any trigger** | On the snapshot: 154 checks, 2 hard "impossible" flags, 0 age flags. Uses point estimates, nearest age of any face, and model candidates as annotations. |
| July 2026 Lane 3 "Retrieval 2.0" + embedding bake-off | Planned, never implemented | Partly executed today (score normalization, k-reciprocal, AdaFace challenger). |
| Issue #16 chronology contradictions | Documented only | Implemented today as `rhodesli_ml/chronology.py` (offline). |
| Photo restoration as recognition input | Rejected (AD-037) | Fable's 2025-2026 literature review upholds the rejection. |
| Backbone LoRA / fine-tuning | Deferred | Still not feasible: no GPU, 92 identities with anchors, heavy skew. |

## Why the reranker changed 0 of 470 predictions

Four compounding causes, three of them in the measurement rather than the model:

1. **Mechanism.** It only reordered the baseline top-5 and its winning feature set
   (`distance_only`) was a monotonic transform of baseline distance, so the order could not change.
2. **Filtered benchmark.** `build_shadow_dataset` drops every query whose true identity is not
   already in the baseline top-5 (`longitudinal_reranker.py:517`). Misses were excluded by construction.
   Reproduced today: the legacy protocol (shortlist filter, no exposure dedup) gives 98.8% vs 97.3%.
3. **Labels included model output.** The identity index used `anchor_ids + candidate_ids`, so faces
   the same embedding had already proposed counted as ground truth.
4. **No hard cases to measure.** With honest exposure separation the human labels contain 5 child
   queries with documented ages and 1 query whose nearest same-person photo is 20+ years away. A
   >=5% age-gap gate could never be evaluated. The dominant identities do span childhood to old age,
   but their photos are undated, so the hard cases are present but invisible to the metric.

A side bug: the shadow evaluation compared canonical photo IDs (hashes) against filename-stem photo
IDs, so its "exclude the query photo" rule never fired.

## Catalog and metadata coverage (snapshot)

- 945 photos in `photo_index.json` vs 1,113 files in `raw_photos/` and 1,127 photos on the live site
  in July: the local snapshot is stale relative to Postgres.
- 3,285 faces; 669 belong to no identity; 616 have no `face_to_photo` entry (14 of them anchors).
- 92 confirmed identities hold human anchors (635 faces); one identity holds 241 anchors and four hold
  54-241 each, so pooled metrics are dominated by a few people.
- **Scan date used as capture year.** All 610 `date_taken` values are 2010s scan/EXIF dates written at
  ingest (`core/ingest_inbox.py:852-858`). Person timelines and galleries fall back to this field when
  no Gemini estimate exists (`app/person_routes.py:427`, `app/page_routes.py:3646`, `app/main.py:2621`),
  which affects 598 of 945 snapshot photos.
- Capture-date estimates: Gemini labels for 271 photos; the production CORAL decade model can date
  the rest offline (477 anchor photos dated in 130 s; 4.1-year mean disagreement with Gemini on 47 overlaps).
- InsightFace's genderage head is unusable for age slices on this archive: no anchor predicted
  under 21, 18-year mean disagreement with Gemini's per-face ages.
