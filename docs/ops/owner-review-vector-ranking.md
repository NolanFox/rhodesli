# Rank an approved Owner review A panel from existing vectors

The operator can use the incumbent Euclidean scorer when independently reviewed regions and a source-specific local retrieval clearance are available. Start by importing the owner's answer sheet. The initial A01–A06 review has no eligible gallery or probes. Existing archive vectors must be traceable to the same original bytes, displayed orientation and reviewed region. A filename or a legacy identity association alone cannot establish that link. [Owner review and custody contract](../assessments/2026-12-02-owner-retrieval.md)

1. Use the private plan to select approved **existing** features. Prepare a numeric `.npz` keyed by region ID, each value a finite, 512-component unit vector. Keep only the admitted region vectors. Preserve genuine feature failures.
2. In a private feature-map JSON set `schema` to `rhodesli-region-vectors/1`. Include the `panel_sha256` printed by the importer, the frozen `scorer_version`, the original weights’ digest under `model_sha256` and a `training_exposure` note. The `regions` object maps every eligible gallery/probe key to its `source_sha256`, `box_xyxy` and `status`. Each status is `available`, `no_detection` or `no_crop`. Missing features have no array in the NPZ file.
3. Bind the private approval receipt to the existing `scope` of `local-offline-retrieval`. Include its documentary `approval_ref`, `rights_ref`, all six `source_ids`, `manifest_sha256`, `review_sha256`, `panel_sha256`, and the raw SHA-256 digests of the feature map and restricted NPZ under `feature_map_sha256` and `vectors_sha256`.
4. Run the command below. It writes a new owner-only ranked file. Record its printed canonical `scores_sha256` in the private receipt. Replay that file with the original review importer. Its missing-gallery counter shows when references could not be indexed. Failed probes remain in their original truth denominators.

```sh
python -m scripts.score_owner_vectors \
  --manifest "$PACKET/review-manifest.json" --review "$PRIVATE/owner-reviewed.tsv" \
  --feature-map "$PRIVATE/features.json" --vectors "$PRIVATE/approved-panel.npz" \
  --approval "$PRIVATE/retrieval-approval.json" --scores-out "$PRIVATE/frozen-ranks.json"

python -m scripts.evaluate_owner_review \
  --manifest "$PACKET/review-manifest.json" --review "$PRIVATE/owner-reviewed.tsv" \
  --scores "$PRIVATE/frozen-ranks.json" --approval "$PRIVATE/retrieval-approval.json"
```

A saved region can have a valid sitter identification and still rely on a detector box. The operator must check that the feature really came from that crop. The adapter reads only the restricted numeric export, retains the deployed best-first order at ties and uses the archive's shared distance implementation. It performs no training, face search across the full archive, model inference or network operation. Its regression checks use generated numeric vectors. Real six-scan identity accuracy remains unmeasured.
