# Historical photograph album rehearsal

Use an already acquired local Cleveland Museum of Art inventory and approved CC0 web derivatives. Keep the images, item metadata, and region details in a local directory outside Git. The inventory contains `institution`, `acquired_at`, and `records`. Each record wraps the original museum API object in `record` and supplies the corresponding `filename`, `sha256`, and displayed `dimensions`. [Cleveland Museum of Art Open Access](https://www.clevelandart.org/open-access)

## Intake and context

From the archive checkout using its Python environment:

```sh
python -m scripts.rehearsals.archive_album.museum_intake "$sources/source-inventory.json" --execute
python -m scripts.private_curator --workspace "$workspace" --port 0 --execute
```

In the desk, import `approved-intake.json` and the JPEGs through **From an approved manifest**. Then use the following command to create pending drafts from the museum description field. Review wording in **Context and sharing** before making it searchable.

```sh
python -m scripts.rehearsals.archive_album.museum_intake "$sources/source-inventory.json" \
  --workspace "$workspace" --execute
```

A Chromium rehearsal with 16 historical photographs filed four practical album groups in four saves. Four tested description phrases became searchable after deliberate review and remained searchable after restart. Twelve other descriptions stayed pending. The grouping labels came from the practice operator's album organization. Source titles, credits, dates and description wording came from the museum records.

## Optional local rectangle comparison

The comparison works with already pinned upright CC0 web JPEGs, up to 30 photographs per run. It uses the installed macOS Vision framework and command line developer tools. It does not write to the curator workspace. [Apple Vision rectangle request](https://developer.apple.com/documentation/vision/vndetectfacerectanglesrequest)

```sh
python -m scripts.rehearsals.archive_album.compare_regions "$sources/source-inventory.json" \
  --output "$private_output/region-comparison" --execute
```

The baseline applies Vision face-rectangle revision 3 once to the complete displayed JPEG. The alternative applies it to four native-pixel corner tiles with 20% image overlap in each axis. Tiles increase the share of the detector input occupied by small regions and preserve the original image. Tile boxes map back to displayed coordinates. Same-pass overlap suppression and cross-pass one-to-one pairing each use IoU ≥0.40. A small box has a short side of at most 64 displayed pixels. Model initialization was warmed with one unmeasured pass of both methods over the first photograph.

| 16 historical photographs, macOS 26.7.1 | Whole JPEG | Four overlapping tiles |
| --- | ---: | ---: |
| Timed Vision calls | 16 | 64 |
| Proposed rectangles after suppression | 4 | 13 |
| Images with proposals | 4 | 6 |
| Small proposals | 1 | 10 |
| Pass time on this run | 0.877 s | 2.661 s |

Four proposals paired across passes. Retaining those four and the nine tile-only proposals would increase the review queue from four to 13. All nine extra proposals were small. An independent agent's visual skim found eight additional boxes around heads in a multi-image photographic print and one small ambiguous region in a rural scene. Both passes also marked a sculpture face. These are unverified proposals. The batch had zero human-annotated photographs, and no identity, embedding, or accuracy measurement was made.

The runner writes `aggregate.json`, `private-proposals.json`, and a private paired contact sheet. Green marks a paired proposal and amber marks a proposal unique to that pass.
