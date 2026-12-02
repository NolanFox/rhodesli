# How often does Rhodesli find a face on a historical page?

The detector used by the full private intake found **147 of 219 annotated faces** across 48 historical page images. It produced 169 review crops. Adding four overlapping tiles per page found 13 more annotated faces and added 23 unmatched crops. Twelve of the 13 additional matches were among the 133 small annotated faces. That tradeoff favors a deliberate second look at a difficult group scan. Keep the first pass and existing embeddings as they are.

| Local detector and policy | Matched / 219 | Review crops | Unmatched crops | Missed labels | Precision | Recall | Small matched / 133 | Detector seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full, whole image plus empty-pass retry | 147 | 169 | 22 | 72 | 87.0% | 67.1% | 77 | 8.02 |
| Full, also scan tiles | 160 | 205 | 45 | 59 | 78.0% | 73.1% | 89 | 35.58 |
| Lightweight, whole image plus empty-pass retry | 86 | 95 | 9 | 133 | 90.5% | 39.3% | 37 | 1.16 |
| Lightweight, also scan tiles | 105 | 133 | 28 | 114 | 78.9% | 47.9% | 56 | 4.44 |

All proposed crops decoded under all four policies. None had clipped or invalid coordinates. After tile suppression there were zero unmatched proposals overlapping a reviewed box at IoU ≥0.50. Extra partial faces below that overlap still count against precision. One pass through each policy measured warm CPU detector time, excluding file decoding, initial model load and crop writing. The clock time is sensitive to other work on this Mac. Review crops count the decisions offered to a curator. No curator minutes were measured.

A separate fixed trial enhanced whole-frame lightness before passing the print to the same full detector. It lost 19 annotated faces and gained two. The original scan remains the default first pass. [Print contrast comparison](2026-12-02-print-contrast.md)

## What the numbers cover

Vaško, Herout, Hradiš and colleagues released the Archival Faces 1.0 images and normalized YOLO boxes under CC BY-NC 4.0 for noncommercial research. Their team selected difficult historical printed illustrations and corrected model-assisted annotations. The dataset includes photographic subjects, drawings and sculptures. The evaluation uses their independently published annotations without assigning identities or asserting which visual category each member depicts. The selected page elements all contain a labeled face. Whole-page no-face performance, family identity retrieval, cross-age rank, cluster purity and false splits need different evidence. The Cleveland practice photographs supply a separate historical album workload. [Dataset and terms](https://zenodo.org/records/15077975) · [Authors’ methods, §3](https://arxiv.org/html/2504.00558v1) · [Cleveland experiment and pipeline](2026-12-02-pipeline.md)

Before scoring, we fixed the first 48 JPEG paths from published fold 0 ordered by the SHA-256 of each complete UTF-8 archive member name. The aggregate digest of paths, image SHA-256 and label SHA-256 was `33c113261d6d70773c8ea8c387a102bde2039c2f9879d2335b6b30844cbf9466`. All 48 images decoded, had distinct bytes, had different source-page UUIDs and scored. The source-page group isolates different crops of a given page. Event, subject or reprint independence across periodicals is unknown.

Both installed SCRFD models used the same 640-pixel input, 0.5 operating threshold, 0.4 NMS, original empty-pass padding retry and predeclared four-corner, 60%-extent tile comparison. Fingerprints and selection logic are in the linked pipeline assessment. Matching maximizes one-to-one matches at IoU ≥0.50 before the IoU tie-breaker. This measures a fixed operating point. The same assignments determine small-face recall using a short side ≤64 displayed pixels. Thresholds were held fixed throughout.

Resampling 48 page groups with replacement 4,000 times gave a 95% percentile interval of 54.9–78.0% for full baseline recall and 80.9–94.1% for its precision. The paired full-detector tile effect was +5.9 percentage points recall (interval +1.4 to +10.6) and −8.9 points precision (−13.9 to −2.1). The intervals describe variability across these pages under resampling. The authors’ sampling process, print quality, unknown illustration mix and possible annotation bias limit generalization.

An independent Claude Sonnet review received only the study design before scores were available. It called for page-clustered paired differences, size-specific recall, surviving duplicate counts and explicit disclosure of model-assisted annotation and selection. The existing one-to-one assignment was retained so the comparison stays consistent with Rhodesli's earlier reviewed-box evaluator.

## Replay locally

Obtain `ArchivalFaces.zip` from the authors’ versioned record and verify its published MD5 `ecbd3b355d672aa313f1f773b6b8f96a` if downloading the full archive. Extract it into a private folder outside Git. On this Mac the 48 required members and their labels already reside under `~/Rhodesli-Practice/December-Recognition/archival-faces/`. Range extraction verified each selected member against its ZIP CRC, then pinned image and annotation SHA-256 before inference. The received subset does not establish the MD5 of the full archive.

```sh
python -m scripts.rehearsals.archive_album.archival_faces \
  "$HOME/Rhodesli-Practice/December-Recognition/archival-faces" \
  --output "$HOME/Rhodesli-Practice/December-Recognition/evidence/replay" --execute
```

Without `--execute`, the command verifies the selected sources and annotations. The private result contains the four evaluator manifests, crop JPEGs, aggregate scores, page-resampled intervals and both model hashes. All photo processing ran on this Mac with installed weights. [Replay](../../scripts/rehearsals/archive_album/archival_faces.py) · [Reviewed-box evaluator](../../scripts/evaluate_detection_reviews.py)

## A full-frame negative control

The Mac also scored all 12 Met Open Access album-page JPEGs in the fixed object interval 291504–291515. All 12 met the advance criteria of Anna Atkins, cyanotype, public domain and a museum-hosted primary derivative. Before inference, an assistant inspected the numbered full-frame contact sheet and recorded zero visible faces on all twelve. Eleven pages show botanical silhouettes, and one contains handwritten contents. Both the full and lightweight detectors returned **0 proposals on 12 full frames**, including every empty-pass padding retry and all four tiles per scan. Museum catalog descriptions and plate construction support this control. The visual read has no independent human face-annotation sign-off. Pages from one volume do not estimate false alarms on crowded, damaged or portrait-free family scenes. [Met album and technique](https://www.metmuseum.org/art/collection/search/286656) · [Specimen page](https://www.metmuseum.org/art/collection/search/291506)

The source derivatives, checksum manifest, frozen visual review and two small replay scripts are under `~/Rhodesli-Practice/December-Recognition/evidence/botanical-controls/`. The inventory SHA-256 is `c509e1d3d4b1df82377bc62a18826d3f01d1debc629547a65b3dd44ea4d68715`. From this checkout and its Python environment, run the local `score.py` on a copy of that folder with the prior `results.json` moved aside and `PYTHONPATH="$PWD"`. The replay verifies all 12 image digests. It uses the same two installed model files and scanner as the annotated benchmark.
