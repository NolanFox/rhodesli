# Keeping a curator's rejected matches out of the queue

A curator can dismiss a suggested person in **Discoveries**, reopen the page, and see the next eligible person already in the shortlist. An explicit reversal of the rejection makes the original pair eligible again. A second offline backfill now leaves a pending face on the candidate list for a person to review. The former backfill could ingest its own first-pass decision as evidence for a merge.

## Reproduction and result

The experiment used generated face identifiers and vectors in temporary registries. It exercised rejection and recovery independently of facial similarity quality.

| Case | Before | Verified on the draft branch |
| --- | --- | --- |
| Two executions of the offline backfill, one unresolved face close to a known anchor | First pass added the face as a candidate. Second pass marked the unresolved identity merged, even with an explicit identity rejection in the starting snapshot. | With the rejection recorded, both runs omit that pair. For an eligible match, the first run can add a candidate. The second holds its exact face overlap for human review and leaves both identities intact. |
| Rebuild or rediscover after dismissal | The backfill and cross-batch scorer could select the rejected pair. The confirmed-person scorer recognized only an identity reference on the source. | Four independently tested negative references cover either direction of an identity-pair rejection and either direction of a rejected member face. The three scoring paths kept the alternative eligible person in all 12 checks. |
| Reopen a photo with two stored suggestions | Clearing the display cache could select the same rejected stored proposal again. | The real HTTP reject handler saved the decision to a temporary registry. On reopening, the next eligible target appeared and the stale Tier 1 log card stayed hidden. The existing unreject endpoint restored the original target after another reload. |
| Two people in the same group scan | Opaque inbox face IDs could bypass the filename-based same-photo check. Two separate candidates could be attached to one person in a single backfill. | The registered photo ID takes precedence. Same-scan overlap is checked across every member, including unscored regions. Both preview and execute reserve the source photo after a Tier 1 addition. A separately registered scan remains eligible on this check. |

The offline operator entry is `scripts/backfill_auto_cluster.py`. Upload and admin reclustering call the confirmed-person scorer and cross-batch scorer. Post-confirm rediscovery calls the cross-batch scorer. Existing exact occurrences on one confirmed anchor can still be reconciled. A pending candidate, explicit model-provenance anchor, conflicting owners or a reviewer rejection sends that overlap to review. Retired merged identities stay out of ranking. The comparison uses current registry membership, current identity IDs and recorded negatives. Distinct scans of one reprint can have distinct photo IDs, and an old one-way rejection that references only a retired identifier may still require reconciliation. A curator can review exceptional collages in the existing manual workflow.

In a separate Chromium 145 replay, the curator opened **Discoveries**, clicked **Not a match**, saw **Match dismissed**, and reloaded. The actual HTMX POST and subsequent read returned HTTP 200. The next eligible target replaced the dismissed one and the temporary registry retained the rejection. Before/after screenshots, a local replay and the HTTP receipt are under `~/Rhodesli-Practice/December-Recognition/Discovery correction`. The browser used generated identities, no face images, and loopback requests.

The receipt covers software behavior with known expected decisions. A family-photo rank, false merge rate or time saving needs independently labelled photographs and timed human review. Neither production records nor the historical embedding index were changed by the experiment.

```sh
python -m pytest tests/test_match_corrections.py tests/test_discoveries.py tests/test_auto_cluster.py \
  tests/test_cross_batch.py tests/test_cluster_new_faces.py tests/test_upload_grouping_source.py \
  tests/test_ml_clustering.py -q
```

The focused run passed 207 tests. [Shared scorer](../../core/identity_scoring.py) · [Backfill](../../core/auto_cluster.py) · [Cross-batch scorer](../../core/cross_batch_matching.py) · [Persisted route regression](../../tests/test_discoveries.py)
