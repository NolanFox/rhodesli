# Clara Barton across two Civil War archive portraits

Rhodesli ranked Clara Barton first among four people for a cabinet portrait held by the Library of Congress. Its distance to her independently documented Worcester portrait was **0.839654**, about 0.01035 inside the existing provisional attachment band. With her reference removed, the nearest stranger was **1.387518**, outside the 1.30 display cutoff. The correct and withheld searches use the same single probe. [Existing thresholds](../../core/auto_cluster.py) · [Frozen file manifest](../../scripts/rehearsals/historical_retrieval/clara_barton.tsv)

## Why these two photographs qualify

The Library of Congress published the Liljenquist Civil War collection for public help identifying people in historical portraits. Its Prints and Photographs Division subsequently released both of these named scans in its nursing collection, and both item records report no known publication restrictions. The catalog identifies Barton as living from 1821 to 1912. The inference used the Library's digital files locally. [Library identification project](https://www.loc.gov/loc/lcib/1012/civilwar.html) · [Library's nursing collection announcement](https://blogs.loc.gov/picturethis/2019/05/a-visual-salute-to-nurses/) · [Library's set containing both portraits](https://www.flickr.com/photos/library_of_congress/albums/72157680270657048/)

| Role | Independent documentary evidence and capture distinction |
|---|---|
| Gallery | C. R. B. Claflin's Worcester carte de visite shows Barton seated at a table reading. Her diary places the studio photograph on March 16 or 20, 1865. Tom Liljenquist acquired it through Jack Mord of the Thanatos Archive in 2017. [Library item 2018651854](https://www.loc.gov/item/2018651854/) · [Barton diary](https://www.loc.gov/resource/mss11973.001_0642_0851/) · [Acquisition record](https://www.flickr.com/photos/library_of_congress/47736996302) |
| Probe | A separate albumen cabinet card shows an upright bust in three-quarter profile wearing a brooch. Its reverse carries Barton's dedication to Jonathan Foster dated August 1, 1894. This print came through Chris Foard's nursing collection. The catalog's creation field gives circa 1865 and its genre headings give 1890–1900. The dedication dates the inscription. The exposure date and age gap remain unresolved. [Library item and catalog fields](https://www.loc.gov/pictures/item/2018652232/marc/) · [Library scan of inscription](https://hdl.loc.gov/loc.pnp/ppmsca.56817) |

## What the searches tested

The source manifest was frozen at 16:51 UTC before detection. It added one named probe and one reference to the three existing references for Townsend, Ruffin and Gordon. We ran the installed, hash-verified buffalo_l detector and recognizer on the full scan of each original front, requiring exactly one detected face. All five passed. The unchanged scorer ranked each capture by normalized Euclidean distance. No face or vector was transmitted. [Three existing gallery sources](2026-12-02-public-historical-retrieval.md) · [Offline scorer](../../scripts/rehearsals/historical_retrieval/run.py)

| Gallery person | Distance from Barton probe |
|---|---:|
| Clara Barton | 0.839654 |
| Edward Davis Townsend | 1.387518 |
| Edmund Ruffin | 1.402835 |
| John Brown Gordon | 1.411413 |

The first network-denied CPU run took 8.032 seconds. A second network-denied run decoded the native catalog files directly and reproduced all five detection counts and all 25 distance cells exactly. The two added JPEGs total 677,400 bytes. Replay the original manifest from a directory containing its five checksum-matched inputs and a new output filename.

```sh
python -m scripts.rehearsals.historical_retrieval.run SOURCE_DIR FRESH_OUTPUT.json --panel clara_barton
```

This adds one independently identified woman to the photographic checks. The three other gallery subjects are men. The result leaves performance against unrelated women, female relatives and a known age gap unmeasured. Potential overlap with the recognizer's training images is unknown. The archive identity comes from the source records.
