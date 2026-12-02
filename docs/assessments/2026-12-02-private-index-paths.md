# Does the same photograph receive the same face vector after a later desk import?

**All three historical sitters with a gallery match stayed first, but a stranger’s position changed.** On a photograph of Army surgeon Francis M. Eveleth, whose name was absent from the gallery, the nearest person changed from John Brown Gordon to Edward Davis Townsend when the query and two gallery entries were indexed from their display crops. Both were wrong. Neither crossed the 1.30 display cutoff used in the archive retrieval evaluation. A curator browsing the private desk would still see the order change, since its comparison list ranks all compatible confirmed anchors. [Private desk ordering](../../scripts/curator_face_comparisons.py) · [Original photo study and seven catalog records](2026-12-02-public-historical-retrieval.md)

## What changed on the same capture

The experiment used all seven verified Civil War images and the existing CPU model. A new temporary desk ingested their full original RGB pixels and generated its usual JPEG crops. One copy used the saved intake vectors. Re-importing the identical manifest into the desk exercised its later comparison index. That path reads the saved JPEG, detects again, and accepts exactly one face. These automatic crops add 10% padding per side, clip to the original image and use JPEG quality 95. They measured 55 × 68 through 130 × 178 pixels. Input decoding, weights, model profile, source images and original boxes were held fixed. The historical source GIFs and JPEGs used the same lossless PNG transport as the original benchmark. [Crop generation](../../core/ingest_inbox.py) · [Indexer](../../scripts/curator_face_comparisons.py)

| Measure | Observation |
|---|---|
| Full scans accepted | 7/7 had exactly one detected face and one fresh index record. |
| Saved display crops accepted | 7/7 had exactly one detected face and one delayed index record. Zero faces went missing and zero produced multiple detections. |
| Distance between the two representations of the **same** capture | Minimum 0.129566 (Townsend gallery), median 0.189193 (Eveleth probe), maximum 0.322587 (Gordon gallery). Zero would indicate identical vectors. |

## What changed across independent captures

The two original panels kept their original gallery and probe roles. Townsend and Ruffin searched a two-person gallery, with each mate separately removed. Gordon and the genuinely absent Eveleth searched the fixed three-person extension gallery. We enumerated both extraction paths for each query and **every** per-person assignment of either path in the gallery. That gives eight settings for each two-person query and sixteen for each three-person query. They are sensitivity checks of four probes, with no additional independent photographs.

| Probe | Same sitter in gallery | Range of nearest distances across all settings | Consequence |
|---|---|---:|---|
| Townsend | Yes | 0.793670–0.813914 | Correct at rank 1 in 8/8 settings. |
| Ruffin | Yes | 0.879982–0.913042 | Correct at rank 1 in 8/8. |
| Gordon | Yes | 0.566799–0.629743 | Correct at rank 1 in 16/16. |
| Eveleth | No | 1.300442–1.323022 | No stranger crossed 1.30 in 16/16. Gordon ranked first in 14 settings and Townsend in two. |

All three deliberately withheld mates also produced zero below-cutoff suggestions across all settings. The nearest-name switch for Eveleth required crop indexing for his query, Townsend’s anchor and Gordon’s anchor. Ruffin’s indexing path had no effect on this switch. A separate normal-desk replay created one temporary batch per sitter, recorded the three published gallery labels, and called the actual comparison function. The all-original list led with Gordon (1.300442). The all-crop and mixed lists both led with Townsend (1.314152). The complete result file was also reproduced byte-for-byte from a second clean workspace with network access denied. These seven photographs supply no estimate of how often an album curator would encounter a switch or a missing face.

## Rebuilding from the source coordinates

Before scoring, we fixed a second method and a geometric acceptance rule. Independently re-run detection and alignment on the verified full source, then take its vector only if exactly one detected face overlaps the saved region at intersection-over-union ≥0.50. This method reads the saved rectangle but does not read the prior vector. We also translated each rectangle 10% of its own width and height down and right, and tried one disjoint 8 × 8 background rectangle on every scan.

- All seven saved boxes recovered the exact original vector. All seven translated boxes recovered it too. All seven disjoint background selections abstained.
- On the two frozen panels the source-coordinate method reproduced the original ordering and display choices, including Eveleth’s narrow abstention. This supports source-coordinate rebuilding as a way to retain geometric consistency on previously detected subjects.
- Every source here was a one-person portrait with a detectable face. The experiment did not contain real manual corrections, dense groups or source-detector misses. It cannot establish what to do when only a hand-drawn crop reveals a face. The desk’s active manual regions use a different JPEG creator. [Manual-region crop](../../scripts/curator_regions.py)

## Product approval and undo

In a new local desk, we read the selected region’s rendered form and submitted its separate consent through the real request handler. All seven submissions launched a detached product worker and reached **Original alignment complete** (53.1 seconds combined). Each stored vector equaled its fresh-intake vector byte for byte. At each step the other six vector rows retained their exact values and crop hashes (42 comparisons). Seven **Restore earlier vector** submissions in reverse order returned all seven earlier JPEG-based vectors, their full gallery rankings, and every original crop hash. The other six rows also held on each undo. Review histories matched their starting state. Eveleth’s first comparison changed from Townsend (1.314152) to Gordon (1.300442) and back. The seven inputs used the same lossless PNG transport documented above. [Product request and worker](../../scripts/curator_scan_vectors.py) · [Selected-region storage and undo](../../scripts/curator_source_alignment.py)

The original NARA GIFs for the Gordon gallery and Ruffin probe exposed a local intake defect. The installed OpenCV codec could read neither file and both normal imports failed before a scan was saved. Local full and hybrid detection, display crop generation, and crop rebuilding now use a shared decoder for static GIFs. Animated GIFs can still be filed in inventory mode. Local still-face extraction declines them and crop generation skips them. Other formats retain their existing OpenCV decoder, including oriented JPEGs and multipage TIFFs. [Decoder](../../core/crop_faces.py) · [Intake](../../core/ingest_inbox.py) · [Regression tests](../../tests/test_local_gif_intake.py)

After the repair, an end-to-end run ingested the **two unconverted GIFs and five unconverted JPEGs**. All seven original file hashes matched the source catalogs’ downloaded copies. Face coordinates, intake vectors and generated JPEG crop hashes all matched the earlier lossless transports. Seven real selected-region workers and seven restore requests reproduced every earlier rank and distance. The six other rows held at each operation, and the complete crop index and review histories were restored. The final three gallery searches ranked Townsend, Ruffin and Gordon first; Eveleth, genuinely absent, remained outside the 1.30 suggestion cutoff.

The replay verifies the seven archived file hashes and both installed model hashes, writes to a new temporary desk, and scores with the desk’s best-linkage distance function. Neither program defaults nor labels changed. With the existing project environment active, supply the original source directory from the earlier photo assessment and a new output file. [Rehearsal](../../scripts/rehearsals/historical_retrieval/compare_index_paths.py) · [Distance function](../../core/identity_scoring.py)

```sh
python -m scripts.rehearsals.historical_retrieval.compare_index_paths SOURCE_DIR FRESH_OUTPUT.json
```
