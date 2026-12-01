# Manual handwriting in the private curator desk

On the same 375 px manuscript view, the prior desk offered a generic verbatim form and a separate printed-area OCR tool. The new **Transcribe handwriting** action brings the magnified patch and the reading form together and opens from the selected scan or paired side. The reader can draw a box or enter whole-pixel edges, then inspect its oriented crop with fit-to-width, pixel zoom, contrast, and quarter-turn controls. The locator stays in the original displayed coordinates. The reader enters literal line breaks and bracketed uncertainties separately from interpretation. Saving creates pending evidence. The review editor for transcription or verso starts with the literal text, and only accepted wording becomes searchable.

The evidence card opens the same saved crop in a new tab before and after acceptance, including a crop from the paired side. The desk resolves the saved proposal and rechecks the source digest and displayed dimensions. Older or malformed locators use the existing full-scan link.

## Historical exercise

The source is digital image 005 of Walt Whitman’s draft of *O Captain! My Captain!*, cataloged under 1865 in the Charles E. Feinberg Collection, Manuscript Division, Library of Congress. The Library provides access to the collection for education and research. This exercise uses a private scratch copy for that purpose. The independently created and reviewed *By the People* transcription is released in the public domain. Both acquired files stayed in scratch storage. [Library of Congress item and rights](https://www.loc.gov/item/mss1863000691/) · [By the People reuse terms](https://ask.loc.gov/crowd/faq/414615)

| Input | SHA-256 |
| --- | --- |
| [1783×2584 JPEG delivered by the Library](https://tile.loc.gov/image-services/iiif/service:mss:mss18630:027:52:005/full/pct:50/0/default.jpg) | `b5eea6324237ee06e33927adbcb7892d4c4fc38daef8b5dc9891679c4509c3bc` |
| [Independent volunteer transcription for image 005](https://tile.loc.gov/storage-services/service/gdc/gdccrowd/mss/mss18630/027/52/005.txt) | `8781b76c95b892daedfda0a7957c5839987a389065b2c35de5c5b5a37686a253` |

The agent selected the two ink lines at displayed bounds `150,314–1590,470`. The 1440×156 crop retained all the letterforms in those lines. The reading agreed with the volunteer transcript on the words and line break. The terminal stroke looked comma-like to the agent, while the transcript has a period. The rehearsal retained `[,?]` to preserve that ambiguity. The statement about nearby pencil writing remained in interpretation and outside the accepted literal search. Test-operator review exercised the workflow. Punctuation adjudication, handwriting accuracy and reader time remain unevaluated.

The local Chromium run decoded the crop, doubled fit width, applied and reset contrast, and rotated the 1440×156 crop to 156×1440 while retaining its stored box. It kept the reading private and outside search until acceptance through the ordinary review form. The synthetic 1280 px case also exercises drag selection, a paired verso, uncertain letters and unreadable text. Both browser cases decode the saved crop in a separate tab before and after acceptance. The workstation test checks a rotated TIFF, verifies the source digest, preserves text after invalid coordinates and rejects a mismatched source, modified original or missing operator session. Both browser runs block external requests.

To replay with the two files linked above, save them outside the checkout as `whitman-005.jpg` and `005.txt`. Run the browser and workstation checks from the repository root.

```sh
RHODESLI_MANUSCRIPT_REHEARSAL=/path/to/local-manuscript-fixture \
  python -m pytest -q tests/test_curator_handwriting.py tests/e2e/test_curator_handwriting_browser.py
```
