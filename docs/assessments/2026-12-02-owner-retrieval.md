# Owner review A and historical identity retrieval

The six actual source hashes matched the named originals in private custody. A01–A06 currently have **zero independently verified gallery regions, zero eligible mated probes and zero verified absent probes**. An authenticated TSV export of the live answer Sheet imported all six rows as unresolved. The pristine local starter TSV gave the same result. The portable review manifest has 31 proposed region boxes across six scans. None has an owner region-level identification yet. Two newspaper captions identify the depicted portrait, but the two clippings appear to reproduce the same photographic exposure. The curator can inspect that evidence in the owner packet. [Capture-independence check](2026-12-02-capture-independence.md)

The owner authorized the minimum rights-cleared private packet for remote interactive review. The private source list, face crops, names and rankings belong outside Git. The December 1 contract separately binds an offline retrieval run to approved sources and independently verified truth. A remotely accessible image or an existing canonical identity association does not establish either the right to run recognition or independent ground truth. [Review authorization](https://github.com/NolanFox/rhodesli/pull/15#issuecomment-7348977612) · [Follow-up](https://github.com/NolanFox/rhodesli/pull/15#issuecomment-7349742021) · [Original holdout contract](2026-12-01-review-retrieval.md#historical-holdout-contract)

## Which records supplied evidence

- The six nominated legacy face references belong to four confirmed registry entries. All six are marked as anchors. The checked-in identity registry's history list is empty. Its state alone gives no independent review, reviewer evidence or original exposure for these crops.
- The v2 mapping has 112 confirmed-anchor and 145 confirmed-candidate mappings, with no explicit human verification field populated. The older compact diagnostic has four positive and one hard-negative reference. Neither provides a six-source, capture-disjoint, independently reviewed holdout. Prior longitudinal rankings conditioned on a rerankable shortlist cannot fill the missing denominators.
- The family-story site republishes a group caption and region coordinates for A06. Its own attribution identifies the labeled archive pages as the source. The named crops therefore trace back to the gallery being evaluated. A separate relative’s two-row identification on the same site applies to a different photograph. Neither supplies an independent identification of an A06 region.
- The Dumas practice archive has museum attributions and three physical images. Two are prints of one pose. The son is represented once. This makes the prints valuable for source comparison, without a documented same-person cross-capture trial in this material. The selected archival pages with published face boxes support detection measurement only. [Dumas walkthrough](../ops/2026-12-02-personal-workflows.md) · [Detection baseline](2026-12-02-historical-detection.md)
- Existing archive corrections can identify consequential confusions for future review. The documented possible related-person case remains disputed; the family should decide its evidence before admission. No earlier model score, confirmed parent state, file basename or newspaper reprint was promoted to truth. [Earlier adjudication](session-153b-assessment.md)

## Import the owner's response

Use the pristine remote `review-manifest.json` as the source reference. The importer accepts either a dated TSV from the local worksheet or the same JSON with the region `owner_fields` completed. Source/region IDs such as `A04:R01` refer to a specific region in an original. A TSV position may be `R01`, `A04-R01` or `A04:R01` on the corresponding scan. These reference the same frozen printed hint. Identifying its sitter leaves the detector rectangle unverified as detection truth. For a corrected or extra region use the worksheet’s displayed-pixel box, or an explicit top-left normalized rectangle such as `normalized xyxy .1,.2,.4,.6` or `normalized xywh .1,.2,.3,.4`. The importer rounds its outer edges outward to displayed pixels and records the geometry as owner supplied. In JSON put a correction in the region’s `owner_fields.position_or_box` while preserving the original printed box; extra manual regions can have new IDs. A prose position remains held for precise localization. Completing only a scan-level status cannot verify every region in a group. An explicit region decision, opaque person/family codes, original capture and independent source/reviewer evidence are required for scoring.

The private operator can run the following with the actual paths. The command only reads the supplied records. Add `--private-plan "$PRIVATE/plan.json"` to create a new owner-only file with eligible regions, reasons for held rows, gallery scope and the review hashes.

```sh
python -m scripts.evaluate_owner_review --manifest "$PACKET/review-manifest.json" --review "$PRIVATE/owner-reviewed.tsv"
```

**Frozen source split.** A01 and A02 can contribute independently verified gallery regions. A03–A06 remain probes. This split was selected using the documented legacy sampling design before owner labels or ranks. Shared capture IDs or source/capture references in `reprint_of` exclude related probes. A05 remains withheld if A02 is represented, even when their capture codes differ, pending separately cited evidence with `--distinct-print-evidence`. Faces with unknown or disputed identity can remain unresolved.

The gallery contains exactly the admitted anchor regions. A probe whose independently identified person is missing from that gallery becomes a verified absent control only when its reviewer checks that actual gallery and copies the plan's `gallery_scope` into `gallery_scope_if_absent`. The scope changes when an anchor, subject, source hash, geometry or capture changes. Absent controls are optional in this small descriptive panel. With none, their false-show rate is unmeasured and reported as null.

## Replay an approved frozen ranking

`--scores` and `--approval` are private JSON files supplied together. The importer never loads originals or model weights. The scores file uses these fields.

| Field | Value |
|---|---|
| `schema`, `score_space` | `rhodesli-owner-ranks/1`, `best-linkage-euclidean` |
| `manifest_sha256`, `review_sha256`, `panel_sha256` | Digests printed during the dry import. |
| `scorer_version`, `training_exposure` | Frozen scoring implementation/weights and documented prior exposure, or a stated unknown. |
| `probes` | Object keyed by eligible probe region ID. Each value has `status`, `ranked` and optional existing evaluator slice names in `slices`. |

For an available shortlist, use `status: returned` and best-first `[gallery_region_id, distance]` rows, preserving tie order and returning every available gallery subject for this small panel. For a failed probe record `no_detection`, `no_crop` or `no_candidate` and an empty list. A missing probe cannot silently leave the denominator. With several anchors for one subject the best-ranked anchor represents that identity.

The approval record has `scope: local-offline-retrieval`, existing documentary `approval_ref` and `rights_ref`, `manifest_sha256`, `source_ids` A01 through A06 and `scores_sha256`. The last is the SHA-256 of the canonical JSON score object, as returned by `scripts.evaluate_owner_review.digest(json.loads(path.read_text()))`. The operator can populate this external receipt from an existing applicable authorization and document the exact score snapshot. Keep data-rights records and private outputs with the operator. The baseline reuses the existing rank parser, metrics and deployed display distance of 1.30. It calculates rank 1/3/5, MRR, correct/wrong displays, absent false displays and supplied subgroup counts. It fits no threshold on these cases. The larger December 1 evaluator still requires a separate calibration partition for policy comparison.
