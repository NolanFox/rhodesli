# The archive suggested the wrong Barnes brother

With William Sharpe Barnes’s own identity absent, Rhodesli offered his older brother Jesse Sharpe Barnes as a possible match. Both cased Civil War photographs produced exactly one detected face. Their normalized Euclidean distance was **1.243607**, inside the archive’s curator-review band of 0.85 to below 1.30. The result would put one incorrect name in front of the owner. It falls outside the provisional attachment band. [Archive thresholds](../../core/auto_cluster.py) · [Photographic source manifest](../../scripts/rehearsals/historical_retrieval/barnes_siblings.tsv)

| Frozen lookup | Count |
|---|---:|
| Distinct catalogued photographs / detected faces | 2 / 2 |
| Unique sibling pairs / queries / eligible gallery references | 1 / 1 / 1 |
| Queries with the correct identity in the gallery | 0 |
| False suggestions / provisional attachments / abstentions | 1 / 0 / 0 |

The earlier two Civil War probes each abstained when their own reference was removed and only the other sitter remained. For this sibling pair, abstention failed. The three lookups draw on different photographs and people. A single pair cannot estimate how often relatives trigger a false match, and this panel provides no photographic test involving women or an age gap between captures of the same sitter. [Earlier paired photographic results](2026-12-02-photographic-clustering.md)

## Why these photographs qualify

The Library of Congress released the Liljenquist images for a public identification project and published the Barnes case. Both current item records name their sitters and permit publication of the digital scans without known restrictions. The original photographed note names William and identifies him as the father of R. I. Barnes. A named regimental-history plate corroborates the corrected identification of Jesse in the militia uniform. The North Carolina History Center identifies them independently as sons of Elias and Mahala Emma Sharpe Barnes. Jesse died in 1862 and William in 1924. The two distinct photographic originals were the only pixels used. [Library identification project](https://www.loc.gov/loc/lcib/1104/flickr.html) · [William’s original](https://www.loc.gov/item/2011647956/) · [Jesse’s original](https://www.loc.gov/pictures/item/2011648526/) · [Collection rights](https://www.loc.gov/rr/print/res/636_lilj.html) · [Historical relationship](https://nccivilwarcenter.org/the-barnes-brothers-of-wilson-county-enlist-early/) · [William’s death](https://wilsoncountylocalhistorylibrary.wordpress.com/tag/william-barnes/)

The Library’s 2011 account also labeled two captain portraits as Jesse. In 2015 a researcher traced a different photograph to the named regimental plate. The Library now describes one of the earlier captain portraits as *tentatively* Thomas A. Martin. Neither captain portrait entered the gallery. The printed plate includes a painted change of uniform and may reproduce the very same exposure as Jesse’s ambrotype. It was evidence for the name and contributed zero additional captures. In a private collection, a curator receiving this suggestion would have reason to inspect each original inscription and citation before attaching the face. [Wilson County Public Library’s account of the correction](https://wilsoncountylocalhistorylibrary.wordpress.com/2015/03/26/portrait-of-capt-jesse-s-barnes-is-actually-of-maj-thomas-a-martin/) · [Current captain record](https://www.loc.gov/pictures/item/2011647955/)

## Reproduction

The protocol fixed Jesse as the sole gallery reference, William as the sole query, and the normal one-face eligibility rule before inference. It excluded additional crops, uncertain sitters, reprints, and a second count of the same pair in reverse. Its SHA-256 is `d97a554626171908b8b4b0888db9b692ce9e11dfcb2832f72491868fe50ae502`. The manifest pins both public file checksums. The existing historical retrieval runner also checks the installed buffalo_l detector and recognition weights. On revision `baf2dab7`, a network-denied CPU process took 8.595 seconds for extraction and ranking. Only aggregate counts and distances were saved. [Replay](../../scripts/rehearsals/historical_retrieval/run.py)

```sh
python -m scripts.rehearsals.historical_retrieval.run "$PRIVATE" "$PRIVATE/barnes-result.json" --panel barnes_siblings
```

The search also checked NIST’s longitudinal Brown Sisters study, whose research permission and photographs concern a contemporary family, and a published Bethel yearbook exercise measuring smiles. Neither supplied the independently documented deceased-sitter identity panel sought here. [NIST study](https://nvlpubs.nist.gov/nistpubs/TechnicalNotes/NIST.TN.2098.pdf) · [Bethel exercise](https://programminghistorian.org/en/lessons/facial-recognition-ai-python)

## Practice this decision on the Mac

The **Barnes brothers comparison** practice folder contains the normal launcher, the two catalog JPEGs and their records, a working desk, and a separate untouched starting desk. The ordinary local importer indexed two regions and produced a distance of 1.243606580. The card displays **Jesse Sharpe Barnes** from a scoped local GEDCOM reference and explicitly says that only one person has a scored reference. The working desk starts with one confirmed reference for Jesse and a documentarily identified source for William whose face region remains unassigned. [Owner walkthrough](../ops/private-face-comparison.md#rule-out-a-suggested-brother)

A Chromium operator ran the launcher on a disposable copy, consulted both sources, and ruled Jesse out with a reason. A second launcher process and fresh browser session recovered the note and reviewer under **Ruled out**. Restoring Jesse returned exactly one visual suggestion. His exclusion and its reason remained in **Comparison history**, and William’s face still had zero identity assignments. The browser made zero external requests. [Browser replay](../../tests/e2e/test_curator_barnes_comparison_browser.py)

```sh
RHODESLI_BARNES_PRACTICE="$HOME/Rhodesli-Practice/December-Recognition/Barnes brothers comparison" \
  python -m pytest -q tests/e2e/test_curator_barnes_comparison_browser.py
```
