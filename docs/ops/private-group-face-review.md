# Find a missed sitter in a group photograph

Open **Historical group review → Open Practice Archive.command** under `~/Rhodesli-Practice/December-Recognition/`. Paste the key shown in Terminal. Open **Group study 14**, choose **Mark a person**, then **Inspect possible faces**. This collection holds two cleared historical page images with the proposals already prepared.

1. Use **Next rectangle** to move across the scan. The enlarged **Selected area** shows what the current rectangle would include. Use **Adjust rectangle** to drag the edges or enter displayed pixel coordinates, then **Review adjusted area**. Select **Save region for review** when the crop contains the sitter you intended.
2. Choose **Dismiss this rectangle** if there is no sitter there. Expand **Dismissed rectangles** to restore one. To mark a sitter that the detector missed, return to the plain **Mark a person** form and draw directly on the scan. Under **Manage marked regions** you can edit, withdraw or restore a saved mark.
3. Close the desk and reopen the same workspace. Accepted geometry, changed bounds and dismissals survive. Switch to **Human review** to identify a region when you have a source to support the name. [Compare with confirmed faces](private-face-comparison.md)

For a new front or single scan that you have permission to process, **Mark a person → Find possible faces on this scan** starts one detection-only job on this Mac. The progress message updates on its own while you work. **Check progress** also refreshes it manually. Closing the desk during the pass is safe. If an attempt ends early, reopen the scan and choose **Retry face detection**. Manual marking is available throughout. The job uses the already installed full SCRFD model and writes to a private working ledger. A pass reads the named scan and records the source digest. It produces rectangles without loading an identity model.

## What the two historical studies show

| Photo | Published boxes | Whole-image matches / proposals | With tiles, matches / proposals | Published boxes still missed |
| --- | ---: | ---: | ---: | ---: |
| Group study 14 | 17 | 10 / 13 | 14 / 25 | 3 |
| Group study 33 | 18 | 3 / 4 | 4 / 7 | 14 |

We chose these two scans after the 48-page benchmark to demonstrate both the benefit and the review burden of tiles. They are teaching examples. The benchmark used a preselected sample. The private folder holds exact source IDs and checksums. [Benchmark and sampling rules](../assessments/2026-12-02-historical-detection.md) · [Vaško et al., source images, annotations and noncommercial license](https://zenodo.org/records/15077975)

In a Chromium replay on a disposable copy of study 14, the curator corrected one additional tile rectangle, dismissed one unmatched proposal and drew one published face the detector missed. Two saved marks and one dismissal reopened after a server restart. The original hash matched, the session confirmed zero identities and the browser sent zero external requests. This is a count of review actions. Human time saved remains unmeasured.

A second Chromium run started from a fresh import of study 14. The server returned the pending state in 0.36 seconds, then shut down and restarted while the worker continued. The page reported 25 rectangles after 31.28 seconds with zero manual status checks. Unsaved coordinates and keyboard focus survived, the second scan was untouched and the browser recorded zero external requests. The private receipt and replay are in `evidence/one-click-local-detector/`.
