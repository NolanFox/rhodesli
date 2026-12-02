# Compare an unknown sitter with a confirmed photograph

On the private desk, open a front or single scan. Under **Human review**, choose **Compare with confirmed faces** beside the sitter’s crop. If the scan has no person regions yet, use **Mark a person** first. The first reference in a collection comes from a human confirming a specific region on another photograph with a person record and a source note.

Each card places the unknown crop beside a confirmed crop. When there are other photographs of that person, expand **View other references** on the card. Each opens with the unknown crop alongside it, the original reviewer’s note and a link to the source photograph. Read the original reviewer’s evidence and open the reference photograph to see its setting. **All references** includes other people with confirmed crops in this collection. When local vectors are available, **Visual suggestions** orders the eligible people by their closest reference. Smaller distances indicate greater model similarity. A resemblance between relatives can produce a close result.

- To identify the sitter, enter what supports the identification on **this** photograph and choose **Confirm this person**. The desk saves a human review for this region. Other sightings keep their own review histories.
- If the reference is the wrong person, you can enter the source or reason in **Evidence for this decision** before choosing **Rule out for this region**. It stays under **Ruled out** across restarts. **Restore candidate** returns it to consideration. **Comparison history** keeps the source note, reviewer and previous decisions.
- If the sources leave the sitter uncertain, choose **Return to this region**, **Record review** and **Keep unresolved** with a note. Use **Undo latest decision** on the region to reverse a mistaken confirmation.

## Try it on this Mac

Open **December-Recognition → Illustrated face comparisons → Open Practice Archive.command** under `~/Rhodesli-Practice`. Three generated portrait drawings run through the installed detector and recognizer. The collection opens on an unreviewed drawing with two possible source crops. Inspect the source recipe in the practice folder to check the identification. The phone walkthrough verified ruling out, restoring, confirming and undoing in a separate copy.

In a separate generated workflow test, inspecting two reference notes and confirming the same person took five clicks and two field entries on the December 1 desk. The comparison page took two clicks and one field entry. Both runs in each condition saved the expected person and note. Median automated elapsed time was 0.375 seconds on the earlier desk and 0.543 seconds on the candidate. A human review time study remains open. The practice folder contains the aggregate receipt and replay script.

## Prepare one already imported scan

Open **Compare with confirmed faces** beside any current person region. Under **Local comparison data**, check the permission box and choose **Prepare this scan for comparison**. This approves the currently marked crops on that scan for private visual comparison within its collection. The original intake manifest is unnecessary. A confirmed reference needs its own saved comparison data, so open its scan and repeat if it still says **Reference for manual comparison**.

Choose **Check preparation** for the result. The local worker can finish while the desk is closed. **Cancel preparation** discards pending work on that scan. Already saved comparisons and human reviews survive cancellation. Crops with zero or multiple detected faces remain available for comparison by eye. A changed crop or incompatible model leaves the previous index intact.

In Chromium, the curator tried this on a copy of the three generated drawings with the existing index omitted. Cancelling the unknown left zero vectors. Its second preparation survived a desk restart and saved one. Preparing the confirmed Linden drawing produced a visual distance of 0.282. The Valley drawing remained a manual reference. All three original review histories were preserved.

### Compare one mark using its original

Open **Original alignment for this region** on the comparison page. Check the separate permission box and choose **Use original for this region**. The local worker detects face positions across that one original and computes a comparison vector only for the selected mark. A mark must reproduce its saved crop from the verified upright scan, overlap one detected face at IoU ≥0.50, and intersect no other detected face. If the worker cannot verify the geometry or locate a unique sitter, use the ordinary crop or compare by eye.

The source-aligned vector can change a distance or candidate order. The private record stores the extraction method, source and crop checksums, source and detector boxes, model fingerprint and earlier vector, if present. Open the same control and choose **Restore earlier vector** or **Remove source-aligned vector** to undo it. Human reviews have their own history.

## Enable visual ordering for a named intake

Choose a manifest and adjacent originals that you have permission to use for offline face comparison. The manifest selects the batch and collection. Use the existing project Python environment on the Mac with its installed InsightFace `buffalo_l` weights. Run the command offline in the candidate checkout.

```sh
python -m scripts.private_curator --workspace "$PRIVATE_DESK" \
  --import-manifest "$APPROVED_INTAKE" --detect-local --index-faces --execute
```

A new intake uses the normalized 512-dimensional vectors from that detection pass. **Import scans** in the browser continues to support manual comparison. To add visual ordering later, rerun the command on the exact approved manifest with its original files. On a batch previously imported without a visual index, the replay examines the current region crops. A crop yielding zero or multiple detected faces stays available for manual comparison. Use **Mark a person** for a missing sitter and rerun the command to index the new crop. The CLI reports the count of stored region vectors, including old marks with retained history.

The index is private to the batch. The profile records the loaded detector and recognizer weight digests and InsightFace version. A changed crop or incompatible index cannot contribute a visual score. A confirmed person with no eligible compatible vector can still be inspected under **All references**. Replaying with a different model leaves the existing index in place. The browser reads those stored vectors and the active human reviews. Recognition inference runs in the offline command.

## DD-023 · December 2 personal archive campaign

Keep source crops, the previous reviewer’s evidence and the decision about the unknown person together. Rank each eligible person by their closest human-confirmed region under the existing Euclidean display ceiling of 1.30. The reference list uses exact collection and person-record references. The desk follows current **Same scan** judgments and exact copies throughout this collection. A print linked through several such reviews is excluded from comparisons against the same capture. Each card counts confirmed regions and groups exact copies and recorded reprints. Expand the group to inspect all catalog records even when several describe the same pose. Prints with no recorded copy relationship may still share an exposure. The nearest eligible crop represents each group. A subsequent copy decision or correction to another displayed source makes an open comparison form stale. Unknown reprints still need human judgment. The desk excludes other sitters already confirmed on the current item and withdrawn regions. A name on a duplicate print may refer to the very face under review. An independent confirmed photograph of that person remains eligible. A whole-photo confirmation alone cannot designate the face in a group.

A single winning name or an automatic merge would hide the evidence needed to distinguish siblings. The private desk saves an individual, reversible region identification instead. No identity-accuracy estimate has been established for private historical photographs.

In the Dumas museum exercise, the Cleveland and Met catalogs independently name the same sitter on two prints of Nadar’s pose. A phone-width exercise marked three regions on a disposable practice copy and used the two catalogs to confirm the father’s reference regions. From his son’s unreviewed region the curator could inspect both reference notes. The optional print-detail search found their shared composition. Recording **Same scan** reduced the two source groups to one on reload, with both catalogs still accessible. Both region confirmations survived and the son’s region stayed unidentified. [Chromium replay](../../tests/e2e/test_curator_face_comparisons_browser.py)

## Rule out a suggested brother

Open **December-Recognition → Barnes brothers comparison → Open Practice Archive.command** on the curator’s Mac. In William’s frock-coat photograph, **Context and sharing** contains the note naming William and his child. Open **Compare with confirmed faces** for Region 1 and follow **Open reference photo** to inspect Jesse’s independently cited militia portrait. Enter the source-based reason in **Evidence for this decision**, add your reviewer name, then choose **Rule out for this region**. Reopen the desk and select **Ruled out** to recover the reason. **Restore candidate** makes the suggestion available for reconsideration. The face remains unassigned and either location retains the comparison history. The practice folder includes an untouched starting desk. [Source findings and replay](../assessments/2026-12-02-historical-sibling-photos.md)
