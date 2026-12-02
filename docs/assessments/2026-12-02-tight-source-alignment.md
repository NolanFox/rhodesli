# Original alignment on tightly cropped historical portraits

**Six of seven tight crops needed the intake detector’s second pass.** The private desk’s original-alignment worker now recovers all six. Its saved source rectangle and 512-component vector matched fresh intake exactly on every recovered image. One 37 × 47-pixel crop remained undetected.

The seven raw federal archive photographs had already yielded one face each during normal intake. For this experiment, we made **one derived image per raw photograph**. Before running the detector, we fixed a rule to take the central 80% of the width and height of the previously recorded face rectangle. We rounded left and top down and right and bottom up, clipped to the source, and saved RGB pixels losslessly at their native size. The rule was applied once and the failures were kept. These are tests of tight framing on known faces. The seven derivatives supply no additional independent sitters or historical captures. [Original sources, capture roles and hashes](2026-12-02-public-historical-retrieval.md) · [Raw-file intake and alignment](2026-12-02-private-index-paths.md)

| Capture from published panel | Rectangle cropped from original (left, top, right, bottom) | Unpadded face count | Face count after one retry |
|---|---|---:|---:|
| Townsend gallery | 234, 205, 289, 288 | 0 | 1 |
| Townsend probe | 238, 184, 284, 252 | 0 | 1 |
| Ruffin gallery | 227, 164, 315, 283 | 0 | 1 |
| Ruffin probe | 148, 83, 185, 130 | 0 | 0 |
| Gordon gallery | 198, 159, 268, 257 | 0 | 1 |
| Gordon probe | 173, 161, 229, 241 | 0 | 1 |
| Eveleth probe | 236, 138, 279, 199 | 0 | 1 |

The original worker checked only the unpadded image. An empty result now triggers the intake’s single 40% gray-border retry while approval remains current. The worker translates the detected rectangles back to the source coordinate system before selecting a mark. Recognition uses the matched five landmarks and the padded pixels in their common coordinate system. A nonempty but ambiguous first pass abstains immediately. Tests also cover approval withdrawn between passes or before recognition. [Worker](../../scripts/curator_source_alignment.py) · [Geometry and approval tests](../../tests/test_curator_source_alignment.py)

With networking disabled, we posted the rendered selected-region form on each of the six detected derivatives. All six real workers reached **Original alignment complete**, saved only the selected vector, and reproduced the fresh intake vector bytes and all four rectangle coordinates. All six undo requests restored their exact prior index states. Fresh intake filed the remaining Ruffin derivative with zero faces. On a separate copy, we manually marked its entire frame and submitted the same form. The worker abstained, stored zero vectors and preserved the mark history.

The fixed protocol SHA-256 is `d506bae692deaaffdb6274a3e21905e207c83bbd047f8f9d6804060d5fd822e0`. The seven-case receipt is `86256cb5a97f67440a494a060436e04c0d30434a5dab91d168fc1ab11fe6779a`. The manual abstention receipt is `82f3b5c3d3ce609b9e0fe5757d9564c373aeb4ffc6ab73ac647e5430bffb8bf3`.
