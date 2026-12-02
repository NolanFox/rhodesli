# What the archive proposed for two documented Civil War sitters

Four distinct photographic exposures, two per sitter, yielded four single-face detections. With one reference portrait for each sitter, Rhodesli's existing backfill put one query in the **candidate-attachment tier** and returned the other as a **curator suggestion**. Both selected the documented sitter. When the correct person's reference was removed, the system abstained on both queries. That is **zero false attachments and zero false suggestions in two one-person impostor galleries**.

The photographs and independent identifications come from Figure 8a,d of Mohanty and colleagues. The top row supplied the fixed reference images. The bottom row supplied the probes. Separate poses and photographic content support different exposures within each pair. The sources leave the interval between exposures uncertain. The source pipeline verified the library and archive files and existing model weights before local extraction. These four scans were selected by the paper's authors within a larger study, and the installed recognizer's training exposure is unknown. [Published study](https://doi.org/10.1145/3365842) · [Source records and retrieval results](2026-12-02-public-historical-retrieval.md)

## What a curator would see

| Fixed query task | Eligible queries | Correct candidate attachments | Correct review suggestions | False attachments or suggestions | Abstentions |
|---|---:|---:|---:|---:|---:|
| Both people in the reference gallery | 2 | 1 | 1 | 0 | 0 |
| Own sitter withheld, other sitter remains | 2 | 0 | 0 | 0 | 2 |

One inbox face would be attached provisionally. A curator would see one further suggested link to assess. Accepting that suggestion would put both cross-capture pairs together. The two withheld queries would require a different source or manual investigation. The table describes potential review actions. No curator was timed and no identity was committed. The absent probes reuse the same two photographs in smaller galleries. They do not add two independent subjects.

## Why the missed link matters

The four face observations make six unordered pairs. Source truth places two pairs together and four apart. For this accounting a provisional candidate attachment contributes a link. Each unattached face remains a singleton.

| Grouping | Groups | Correct links | False links | Missed same-person links | Correct separations | Link precision | Link recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Start with four separate observations | 4 | 0 | 0 | 2 | 4 | undefined | 0/2 |
| Candidate tier only | 3 | 1 | 0 | 1 | 4 | 1/1 | 1/2 |
| If the curator accepts the pending suggestion | 2 | 2 | 0 | 0 | 4 | 2/2 | 2/2 |

Size-weighted cluster purity is 4/4 in **every** row, including four singletons. It would mask the unlinked same-person observations. These two deceased public men provide no tests of relatives, large galleries, group-face selection, women, variable family anchors, or difficult legacy corrections. Changing a single result would move the mated or withheld rate by 50 percentage points.

## Reproduction

The pre-score protocol is pinned at `e54f5c403f947cc677e5a2b76511c8dfdbce6663804853116df25821eab4d1a5`. It fixed the original four exposures, lookup roles, single-face eligibility, threshold bands, absent-gallery construction, starting state, cluster pair metrics and missing-feature treatment. The restricted local evidence directory contains the full matrix and per-role decisions. The same upstream extraction supplied both the published retrieval evaluation and this clustering experiment.

```sh
python -m scripts.rehearsals.archive_album.photo_proxy_clusters "$PRIVATE/photo-distances.json"
```

The replay reads the fixed, full-precision Euclidean matrix and calls the normal `core.auto_cluster.run_backfill(dry_run=True)` with per-capture photo IDs and a temporary discovery log. It reconstructs coordinates solely to pass the matrix to the unchanged scorer. All six distances were preserved within 0.00000012, and an independent check against the original matrix reproduced every tier and target. The archive's existing thresholds were 0.85 for candidate attachment and 1.30 for suggestions. The published proxy result changes neither threshold. It does not resolve the six owner-review labels. [Offline backfill](../../core/auto_cluster.py)
