# Does local contrast enhancement help find faces in historical prints?

**Keep the original scan for the first detection pass.** On 48 historical print images with 219 published face annotations, fixed contrast enhancement recovered two faces and lost 19 that the untreated detector found. Eight pages lost matches, two gained matches and 38 had the same matched faces. All 169 untreated rectangles were identical to the earlier full-model benchmark. [Earlier benchmark](2026-12-02-historical-detection.md)

| Input to the full detector | Matched / 219 | Recall | Small matched / 133 | Pages with matches / 48 | Review boxes | Unmatched boxes | Precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original upright scan | 147 | 67.1% | 77 | 41 | 169 | 22 | 87.0% |
| CLAHE on lightness | 130 | 59.4% | 63 | 40 | 150 | 20 | 86.7% |

The recall difference was **−7.8 percentage points**, with a paired 95% bootstrap interval of −15.4 to −1.2 points. Both gains and 16 of 19 losses were among faces whose shorter annotated side measured at most 64 original pixels. Small-face recall fell 10.5 points (−22.2 to 0.0). Precision changed by −0.3 points (−5.7 to +3.3). Intervals resample whole source pages together across both arms, with 4,000 draws and seed 20261202.

For a curator, the enhanced input would have generated 19 fewer boxes to inspect while finding 17 fewer annotated faces. One enhanced box crossed an image edge and was clipped for scoring. Neither arm produced an invalid box or a duplicate above the matching threshold. Single-threaded processing for the 48 annotated scans took 17.40 seconds untreated and 18.53 seconds enhanced, including preprocessing and padding retries. These timings exclude file decoding and model loading. Curator review time was not measured.

## Faint prints and empty controls

Before inspecting the results, we specified a descriptive check on the 12 pages with the narrowest original 10th–90th percentile lightness span. They spanned 64–93 levels on OpenCV's 8-bit L channel. The untreated detector matched 15 of 25 faces. Enhancement matched 14 of 25, with 16 boxes to inspect in both arms. A page-wide lightness span can conceal variation around an individual face.

Neither input produced a proposal on the 12 fixed Met cyanotype pages, including the handwritten contents page. Every empty frame received the ordinary padding retry. Their no-face reference comes from a catalog-supported visual review by an assistant. These pages come from one album. The positive reference is the Archival Faces 1.0 authors’ corrected, model-assisted annotations across photographs, drawings and sculptures. Neither set measures family identification, or proves how the detector will behave on a particular damaged family print. [Archival Faces dataset](https://zenodo.org/records/15077975) · [Met control collection](https://www.metmuseum.org/art/collection/search/286656)

## Reproduce

Use the already held inputs and installed full SCRFD model. The replay verifies the source selection, all image hashes, control review and detector checksum before inference. The treatment converts original-size BGR to 8-bit Lab, applies OpenCV CLAHE to L only at clip limit 2.0 with an 8 × 8 grid, and converts back to BGR. The two arms alternate order by page. Both use 640 × 640 detector input, confidence 0.5, NMS 0.4 and the standard 40% neutral border after an empty first pass. Each arm scores its own whole-frame proposals at IoU ≥0.50 using maximum-cardinality one-to-one matching. [Replay adapter](../../scripts/rehearsals/archive_album/print_contrast.py) · [Box matcher](../../scripts/evaluate_detection_reviews.py)

```sh
practice="$HOME/Rhodesli-Practice/December-Recognition"
NO_ALBUMENTATIONS_UPDATE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 15 \
  python -m scripts.rehearsals.archive_album.print_contrast \
  "$practice/archival-faces" "$practice/evidence/botanical-controls" \
  --output "$practice/evidence/print-contrast-replay" --execute
```

The private receipts are `evidence/print-contrast/aggregate.json` and `evidence/print-contrast/private-pages.json` under that practice directory. They include the pinned hashes, runtime versions, source-relative box coordinates, matched annotation indices, lightness spans, control results and timings. Omitting `--execute` verifies the inputs without running the model.
