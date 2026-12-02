# Historical printed-text OCR evaluation

The whole scan remains the default. The local curator desk now offers **Compare a printed area** for a difficult inscription. It keeps a whole-scan draft limited to the selected area and offers a distinct enlarged-crop draft when available. In five historical scans, the two-draft option made 11 of 13 catalog-backed phrases findable in at least one draft, versus 9 of 13 for the default. It added five drafts for a curator to inspect. Only accepted wording enters search.

## Sources and reference

The sample contains five English-language printed posters published in the United States in 1917–1919. The Library of Congress identifies the World War I Posters collection as public domain in the United States. The fixture specifies the exact item record, archive reproduction number, downloadable color surrogate, source SHA-256, displayed dimensions, pixel boxes, and the specific catalog field for each phrase. The poster files are acquired separately and stay outside Git. Credit goes to the Library of Congress Prints and Photographs Division and the listed reproduction number. [Library of Congress rights statement](https://www.loc.gov/rr/print/res/243_wwipos.html) · [Fixture manifest](../../tests/fixtures/historical_ocr_loc.json)

| Published item | Library of Congress reproduction | Scored areas |
| --- | --- | ---: |
| Frederic G. Cooper, *Save and serve the cause of freedom*, 1917 | LC-USZC4-9740 | 3 |
| Vic Forsythe, *And they thought we couldn't fight*, 1919 | LC-USZC4-10221 | 2 |
| Frederic G. Cooper, *Save a loaf a week*, 1917 | LC-USZC4-9732 | 2 |
| Edward Penfield, *Will you help the women of France?*, 1918 | LC-USZC4-3014 | 3 |
| Adolph Treidler, *Eat more cornmeal*, 1917 | LC-USZC4-8351 | 3 |

The agent selected the pixel rectangles before running OCR. The independent reference uses wording supplied in the archive's title or catalog notes and visible in the selected area. The reference excludes an uncataloged paragraph on the Penfield poster and does not use the catalog's paraphrases of other content. The frozen manifest had SHA-256 `3be57fd7f055f1d9f67a9c87d6d4ec77f5fc07d79250f4442bf62abdbba4cce0`. These are catalog-backed lexical snippets and agent-selected regions. A curator has yet to verify every rectangle and character independently. [Cooper, freedom](https://www.loc.gov/item/2002708935/) · [Forsythe](https://www.loc.gov/item/2002712328/) · [Cooper, bread](https://www.loc.gov/item/2002708923/) · [Penfield](https://www.loc.gov/item/94510050/) · [Treidler](https://www.loc.gov/item/2002699351/)

## Comparison

All variants use the desk's existing local Apple Vision recognizer in printed English, recognition revision 3 on macOS 26.7.1, with language correction disabled. The baseline runs once on each whole scan and uses only lines whose centers fall inside the target region. The challengers read an identical region from a native-resolution crop and from a fixed 2× Lanczos enlargement bounded by the existing 3,600-pixel limit. The evaluator maps detections from each raster back to the full displayed image. It folds case and punctuation for scoring while retaining literal characters and line breaks in the curator's draft. The phrase-search measure uses preselected contiguous token queries. It does not measure corpus-wide search precision. [Apple Vision text recognition](https://developer.apple.com/documentation/vision/recognizing-text-in-images)

| Aggregate over five scans and 13 regions | Whole scan, filter to area | Native crop | 2× crop |
| --- | ---: | ---: | ---: |
| Regions with output | 13/13 | 10/13 | 11/13 |
| Exact lexical regions | 9/13 | 3/13 | 7/13 |
| Query hits | 9/13 | 3/13 | 8/13 |
| Word edits / 67 reference words | 10/67 (14.9%) | 34/67 (50.7%) | 15/67 (22.4%) |
| Character edits / 364 normalized characters | 26/364 (7.1%) | 148/364 (40.7%) | 64/364 (17.6%) |
| OCR calls | 5 | 13 | 13 |
| Local OCR wall time, one run | 7.04 s | 7.78 s | 9.60 s |

Keeping baseline and distinct crop drafts produced an exact lexical candidate in 10/13 regions and a query match in 11/13. The extra two query matches came from the wheat slogan and issuing agency on the same Treidler poster. The comparison generates up to two pending drafts per selected area, with a total of 18 versus 13 in this sample. Running both variants for the entire evaluation took 18 OCR calls and 16.65 s, excluding compilation, acquisition and operator review. Candidate coverage means a curator could choose a correct reading among the drafts. The results measure no automatic choice or curator time saving.

The UI compares only an area the curator selects. It works with the selected front or verso and offers both dragging and direct pixel entry. Drafts are bound to the original checksum and full-scan locator and remain pending until explicit review. A physical line break in accepted wording is now treated as whitespace for search while the source transcription retains the line breaks. The reproducible browser rehearsal checks pending exclusion and accepted search against a real historical scan. Keep the two-draft workflow opt-in. The fixed enlargement alone regressed on the sample.

This sample covers English print on five visually selected posters, including two by the same artist. It establishes one historical-image workflow and an observed lexical tradeoff. It does not establish accuracy on handwriting, multilingual family inscriptions, degraded photograph versos, general archival OCR, face detection or identification. No private image or historical archive record was sent to a model service. OCR used a local engine. External requests were bounded public reads of the listed source URLs.

## Existing collection eligibility

The separate repository snapshot at `f444de68` contains 945 photo-index rows. None contained a populated source SHA-256, use-rights, explicit benchmark approval, capture-group, or independent region-review field in that index. The 257-row v2 face mapping has 112 `confirmed_anchor` and 145 `confirmed_candidate` rows. The 125-row older mapping has 35 `confirmed_anchor` and 90 `confirmed_candidate` rows. Both have zero explicit `human_verified` rows. A separate compact diagnostic holds four positive references and one hard negative without per-reference approval or review provenance. Of 116 active confirmed identities, 24 have no anchors, and the registry has 635 anchor and 145 candidate references in those records. The 271-row date snapshot lacks explicit human provenance in the stored label payload, and the checked-in annotation file is absent. The November 30 inventory independently reports earlier app annotation decisions in the hosted archive. This run did not requery them. [November 30 assessment](../session_context/controlled-archive-recovery-2026-11-30.md)

To admit those photographs for historical detection or recognition, a custodian must approve a named local use scope and pin the exact originals, derivatives and separate data rights. Independent reviewers need to verify each reference and region against source evidence. Detection requires exhaustive displayed-coordinate boxes and reviewed no-face controls. Recognition requires aware gallery membership, known mate-absent controls, and separate person, family and capture groups, including duplicate scans and alternate crops. Original label provenance and prior training exposure need recording. Unresolved or unapproved material stays out of the truth denominator. [Existing detection and retrieval contract](2026-12-01-review-retrieval.md)

## Reproduction

Fetch only the five public URLs in the manifest to an empty directory outside Git. The evaluator verifies the exact bytes and runs entirely offline after fetching. The synthetic unit tests for geometry, scoring and gates need neither Apple Vision nor downloads.

```sh
python -m scripts.evaluate_historical_ocr --root /path/to/cached-public-posters
python -m pytest tests/test_evaluate_historical_ocr.py -q
RHODESLI_PUBLIC_HISTORICAL_OCR_ROOT=/path/to/cached-public-posters \
  python -m pytest tests/e2e/test_curator_historical_ocr_browser.py -q
```
