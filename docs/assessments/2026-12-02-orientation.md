# Does the service find faces in a scan that a viewer displays upright?

On 48 historical page images stored sideways with a correct JPEG orientation tag, the former service decoder found **4 of 219 published face boxes**. Applying EXIF orientation before detection found **147 of 219**, a gain of 65.3 percentage points. The corrected service found the same 147 annotations as on the original upright files. A curator can receive face proposals and crop coordinates in the orientation they see when opening a tagged scan. [Service decoder](../../ml_service/detect.py) · [Published-box baseline](2026-12-02-historical-detection.md)

| Input and decoder | Matched / 219 | Recall | Proposals | Unmatched | Precision | Small matched / 133 | Pages with a match / 48 | Service seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Upright source JPEG, current decoder | 147 | 67.1% | 169 | 22 | 87.0% | 77 | 41 | 10.83 |
| Tagged JPEG, former decoder | 4 | 1.8% | 6 | 2 | 66.7% | 0 | 3 | 14.91 |
| Same tagged JPEG, corrected decoder | 147 | 67.1% | 168 | 21 | 87.5% | 77 | 41 | 10.45 |

The service recovered 89 of 118 annotations for clockwise display and 58 of 101 for counterclockwise display. Former decoding found two in each group. A paired bootstrap resampled 48 whole pages with replacement 4,000 times, using seed 20261202. The 95% percentile interval for the recall gain was **52.5 to 76.1 percentage points**. A small annotated face has a short side of at most 64 displayed pixels. All three conditions had zero unmatched duplicate proposals at IoU ≥0.50. Times sum one warm pass through local service decoding, detection, empty-pass retry and response construction. Host load affects elapsed time.

The service now reports padded-pass landmarks and boxes in the same displayed coordinate system. The private inventory records the displayed width and height, including quarter turns. The ingestion client preserves the original recognition norm sent by the service when it receives a unit vector. Before this repair, a normalized vector made its reported quality approximately 1 regardless of the original norm. Fixture tests exercise those contracts, including a unit vector supplied with quality 24.5. The historical experiment ran detection only and did not measure recognition accuracy. [Service tests](../../ml_service/tests/test_detect.py) · [Client tests](../../tests/test_ml_service_detection.py)

## Background controls

Forty-five of the 48 sources had an eligible corner. Both decoders produced **zero proposals on 45 identical tagged background crops**. Each source contributed at most one square. We tried top left, top right, bottom left and bottom right in that order. The side was one third of the shorter displayed dimension, rounded down, with a 24-pixel minimum for eligibility. Published face boxes had to clear a guard band of the greater of eight pixels and 2.5% of the short side, rounded up.

These controls establish behavior on annotation-derived corners of illustrated pages. All 48 original pages contain at least one published face. The independently human-certified, full-frame no-face denominator is **zero**. Whole-scan false-alarm rate remains unmeasured.

## Protocol and replay

The public Archival Faces 1.0 sample used the preselected first 48 fold-0 members ordered by the SHA-256 of the member name. The authors corrected model-assisted annotations. Their corpus includes photographs, illustrations and sculptures. Every upright source passed a pixel-for-pixel comparison of the former and corrected decoders. Before scoring, we fixed alternating EXIF tags 6 and 8 across the existing order, yielding 24 of each. We inverse-rotated each source raster and encoded it once at JPEG quality 95 with 4:4:4 sampling. Both service arms received those same bytes. Matching used maximum-cardinality one-to-one assignments at IoU ≥0.50 after mapping the former decoder's proposals back to displayed coordinates. [Dataset and terms](https://zenodo.org/records/15077975) · [Evaluator](../../scripts/evaluate_detection_reviews.py)

The replay invokes the service handler in-process. The old arm reproduces its former RGB decode by skipping the EXIF transpose. Both arms load only the installed SCRFD detector, with 640-pixel inputs, threshold 0.5, NMS 0.4 and the normal 40% border retry on an empty pass. Empty vector fields satisfy the serializer. All detection, encoding and scoring ran locally. The experiment measures controlled quarter turns. Natural tag frequency, mirrored scans, handwritten labels, identity retrieval and curator time require other evidence.

| Reproduction input | SHA-256 |
| --- | --- |
| Source members, JPEGs and label files | `33c113261d6d70773c8ea8c387a102bde2039c2f9879d2335b6b30844cbf9466` |
| Installed `buffalo_l/det_10g.onnx` | `5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91` |
| 48 tagged JPEG digests in sample order | `4a698f6e5b7eb22bb76b6724920287a2d5edf28eb9755c0f9e02f4ff90da5bda` |
| 45 tagged corner digests in sample order | `470d48126a6cd021a2c3a8be2b2e786995b378985d43facbfb4e864aed59e611` |

The last two fingerprints hash lowercase hexadecimal SHA-256 strings, one per line with a final newline. Pillow 12.1.0 reported JPEG codec version 6.2. The private result at `~/Rhodesli-Practice/December-Recognition/evidence/service-orientation-v1/` contains aggregate counts, per-page coordinates, input digests, guard-band selections and timings. To replay against the existing local subset, choose a new output directory outside Git. Omit `--execute` for input verification only. [Replay script](../../scripts/rehearsals/archive_album/service_orientation.py) · [Pixel-edge and corner tests](../../tests/test_service_orientation_replay.py)

```sh
python -m scripts.rehearsals.archive_album.service_orientation \
  "$HOME/Rhodesli-Practice/December-Recognition/archival-faces" \
  --output "$HOME/Rhodesli-Practice/December-Recognition/evidence/orientation-replay" --execute
```
