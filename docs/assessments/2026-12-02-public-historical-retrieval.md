# Retrieval on independently identified historical portraits

## Two Civil War photograph pairs

The archive’s existing local recognizer ranked the documented sitter first on **2 of 2 probes**. With each probe’s own sitter removed from the gallery, **0 of 2** strangers crossed the existing display distance of 1.30. All four full scans yielded exactly one face. These are four photographs of two deceased public men, with one distractor per present-mate query. A single case would change either rate by 50 percentage points. Training-corpus overlap is unknown. This run cannot measure family-album accuracy or justify a threshold change.

Vikram Mohanty, David Thames, Sneha Mehta and Kurt Luther published 35 expert-assembled pairs specifically to benchmark recognition of identified Civil War soldiers. Figure 8 illustrates five non-replica pairs. Before scoring, we selected both columns in which **both** credited sources were the Library of Congress or U.S. National Archives. We visually matched each pose, clothing and framing to the catalog copy. The paper’s top row supplies the gallery and the bottom row supplies the probes. The federal sources identify the sitters and report publication/use status. The exact source dates below preserve the catalog’s uncertainty. [Published paper, §7 and Figure 8](https://doi.org/10.1145/3365842) · [NSF-deposited illustrated text, PDF page 18](https://par.nsf.gov/servlets/purl/10208155#page=18)

| Sitter | Gallery capture | Independent probe capture |
|---|---|---|
| Edward Davis Townsend, U.S. Adjutant General | Seated in uniform holding a hat, 1860–65. [LOC 2018667326](https://www.loc.gov/pictures/item/2018667326/) | Seated farther from the lens, arms folded, 1860–75. [LOC 2017894259](https://www.loc.gov/pictures/item/2017894259/) |
| Edmund Ruffin, Virginia state senator and writer | Bust in civilian clothes, 1860–75 catalog range. He died in 1865. [LOC 2017894020](https://www.loc.gov/pictures/item/2017894020/) · [LOC biography](https://www.loc.gov/exhibits/civil-war-in-america/biographies/edmund-ruffin.html) | Full-length, seated in uniform with a rifle, 1861. [NARA 530493](https://catalog.archives.gov/id/530493) |

The three LOC catalog records state that LOC knows of no publication restrictions. NARA describes item 159 and its Civil War photo list as public domain and unrestricted. The other three figure columns credit a private collection or additional institutions for at least one image. Their images were excluded from this two-sided federal-source panel. [NARA Civil War Photographs, no. 159](https://www.archives.gov/research/still-pictures/civil-war)

The four input files total 291,301 bytes. The replay verifies their SHA-256 digests and both existing buffalo_l weights, decodes the files losslessly to RGB, and calls the archive’s ordinary CPU extraction with its existing empty-detection padding fallback. Only a single detected face qualifies. The scorer uses normalized Euclidean distance and counts all planned probes. No training or tuning occurred. A second run with outbound sockets denied reproduced all four detection counts, all matrix cells and both ranking decisions in 11.8 seconds. All inference used this machine. Fetching a catalog image sends its public accession to the holder. The local distance matrix contains no face vectors.

Download the four named inputs from the source manifest outside the checkout and run the following command from the repository root with the project environment active. Use a fresh output filename. The public manifest, replay and source URLs are sufficient to reconstruct the result. [Input file manifest](../../scripts/rehearsals/historical_retrieval/civil_war.tsv) · [Replay](../../scripts/rehearsals/historical_retrieval/run.py)

```sh
python -m scripts.rehearsals.historical_retrieval.run SOURCE_DIR FRESH_OUTPUT.json
```

## Two new period-photo probes

We fixed a separate three-person gallery before scoring these probes. The earlier Townsend and Ruffin gallery photographs returned as distractors. Both earlier probes were left out. Georgia governor and U.S. senator John Brown Gordon supplied the third gallery entry. NARA identifies the uniformed portrait in Figure 8c. A separate LOC glass negative shows the same crossed arms, coat folds, pose and framing as the Georgia Historical Society print credited in the paper’s second row. The Digital Library of Georgia attributes this exposure to the LOC Brady-Handy collection. The two captures differ in both clothing and pose. We used the federal copies under their catalog rights statements. [NARA 525987](https://catalog.archives.gov/id/525987) · [LOC 2017895914](https://www.loc.gov/pictures/item/2017895914/) · [Georgia catalog attribution](https://dlg.usg.edu/record/nge_ngen_m-4965)

Francis M. Eveleth (1832–1895), a Civil War surgeon, supplied a naturally absent probe. Section 6.3 of the same study describes the public exhibition tintype and the independent autographed reference used to identify him. LOC names the photographer’s subject, his service and the corroborating Maine record. The contemporary 1861–63 tintype carries no known publication restrictions. Our gallery intentionally contains no Eveleth reference. [LOC 2012649100](https://www.loc.gov/pictures/item/2012649100/) · [National Science Foundation copy, §6.3](https://par.nsf.gov/servlets/purl/10208155#page=15)

| New probe | Result at the existing display rule |
|---|---|
| Gordon, mate present | Correct at rank 1 of 3, distance 0.566799. With his mate removed, the nearest stranger was 1.386247 and no suggestion appeared. |
| Eveleth, mate absent from the outset | No suggestion. The nearest unrelated person was 1.300442, only 0.000442 above the cutoff. |

All five input files yielded one face. The offline run took 9.55 seconds and added three original files (209,411 bytes). Both photographic runs together used **seven distinct images of four people**, with three independently sourced positive pairs. The three gallery identities are public men already represented in curated Civil War materials. The extension includes a previously published successful identification and offers one genuinely absent probe. These counts provide little evidence about error rates for a larger gallery. Re-run with `--panel civil_war_extension`. [Extension manifest](../../scripts/rehearsals/historical_retrieval/civil_war_extension.tsv)

## Historical artwork failure cases

Sebastian T. Bunda, Matthies Klink, Lisa M. Bunda, Estefanía Talavera, Lisandra S. Costiner and Dżemila Sero evaluated verification of historical sitters against RKD museum metadata. The published figure and supplement carry CC BY 4.0. The supplement visibly withholds protected works. Before scoring, we took both displayed originals from Figure 2b, c, d, f and h. We excluded the group in 2a, shared group work in 2e, the repeated illustrated composition across 2b and 2g, and posthumous representations in 2i. Cropping only separates the two printed works at their column boundary. The complete RKD research manifest requires a request. [Authors’ paper and supplement](https://doi.org/10.2312/gch.20261001) · [Publisher’s exact license metadata](https://diglib.eg.org/server/api/core/items/9d5319ee-8d88-4d85-b434-fa4022315bd8) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Each left work supplied a gallery sitter, each right work a probe. All ten yielded exactly one detected face. The gallery has five distinct sitters. There are three queries with a genuine gallery mate and two naturally absent people. Pairs represent separate works. Except for clear cases such as the dated self-portraits, the underlying sittings and possible artistic copying remain uncertain. The authors selected examples by the outcome of their own model. This stress test illustrates specific failure modes and carries that selection bias.

| Condition | Observed result |
|---|---|
| Documented sitter in gallery | 3/3 ranked first. Willem V and Wilhelmina passed the display cutoff. Rembrandt’s self-portraits, made about 1640 and 1658, ranked first yet fell outside it (1.317930). |
| Documented sitter absent | 1/2 produced a false suggestion. Frederik Hendrik matched his half-brother Maurits (1.179261). Both painters used works derived from a shared artistic source. The second absent sitter, Piet Slager Sr., received no suggestion. |
| Correct sitter deliberately removed | 1/3 returned a stranger. These three observations reuse the present-mate probes. |

The network-denied CPU run took 7.35 seconds. This is a cross-media check of painted, drawn, etched and photographed artworks with known historical sitters. The photographic results above use different material and denominators. For reproduction, download the authors’ 1.7 MiB main PDF, extract the five printed pairs locally, then run the ordinary scorer. Preparation used PyMuPDF 1.28.0 and Pillow 12.1.1. Inference used InsightFace 0.7.3, ONNX Runtime 1.23.2 and NumPy 1.26.4 with no new weights. [Credited figure and source hashes](../../scripts/rehearsals/historical_retrieval/rkd_figures.tsv) · [Figure extraction](../../scripts/rehearsals/historical_retrieval/extract_artworks.py)

```sh
python -m scripts.rehearsals.historical_retrieval.extract_artworks PAPER.pdf NEW_CROP_DIR
python -m scripts.rehearsals.historical_retrieval.run NEW_CROP_DIR FRESH_OUTPUT.json --panel rkd_figures
```

## Other period sources

- The HistoricalFaces authors ask researchers to request the metadata with an institutional address. [Authors’ repository and instructions](https://github.com/marcohuber/HistoricalFaces)
- AgeDB permits research use under its stated terms and requires an emailed request for the ZIP password. [Imperial College release](https://ibug.doc.ic.ac.uk/resources/agedb/)
- Faces Through Time selected one image per identity to prevent facial recognition use. Its images are unsuitable for this experiment. [Authors’ datasheet](https://facesthroughtime.github.io/assets/DatasheetFacesThroughTime.pdf)
