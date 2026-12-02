# A second sitting for John Brown Gordon

Adding a documented postwar portrait of Gordon to the four-person gallery changed **zero ranks and zero names offered** across eight searches. A normalized average of his two gallery vectors moved his genuine probe distance from 0.566799 to 0.563327. The same five probe photographs supplied all eight searches. Only Gordon had two gallery sittings.

## Which photographs qualify

The Library of Congress dates the new glass negative to 1870–80, after both the Civil War military gallery portrait and the 1855–65 standing civilian probe. The catalog transcribes “J.B. Gordon” scratched into the emulsion and reports no known publication restrictions. The seated pose with joined hands differs from the standing probe with folded arms. Georgia’s published print of the standing portrait reproduces that earlier exposure and counts once. All scored sitters are deceased. [New LOC plate](https://www.loc.gov/pictures/item/2017893292/) · [Military gallery portrait](https://catalog.archives.gov/id/525987) · [Standing LOC portrait](https://www.loc.gov/pictures/item/2017895914/) · [Georgia attribution](https://dlg.usg.edu/record/nge_ngen_m-4965)

The source review excluded another Gordon image with nearly identical clothes and pose, and a Gordon record sharing plate number 2641 with the new negative (2641A). Townsend’s double portrait, vignette, mounted photograph and seated military portrait include different exposures, but their dates and clothing did not establish a separate sitting from the existing uniformed photographs. The Smithsonian’s circa-1861 Ruffin albumen photograph has a different composition from the gallery bust, but the costume and date leave sitting independence unresolved. The published Barnes regimental plate may reproduce Jesse’s existing ambrotype. These items contributed no scores. [Gordon alternate](https://www.loc.gov/pictures/item/2017894851/) · [Related Gordon plate](https://www.loc.gov/pictures/item/2017893291/) · [Townsend double portrait](https://www.loc.gov/pictures/item/2017895380/) · [Townsend with sword](https://www.loc.gov/pictures/item/2012650238/) · [Smithsonian Ruffin](https://www.si.edu/object/edmund-ruffin:npg_NPG.99.156) · [Barnes photographic provenance](2026-12-02-historical-sibling-photos.md)

## Rankings and review burden

The protocol fixed the images, probe order and three policies before scoring. The first used one reference per gallery sitter. The second added the postwar Gordon reference and used the incumbent minimum distance. The third used the unit-normalized arithmetic mean of each sitter’s references, weighting each sitting equally. All three used normalized Euclidean distances. The existing cutoff of strictly below 1.30 served as a sensitivity check on the uncalibrated average. Each of the ten full photographs yielded one detected face in both local CPU runs. [Frozen source and method](../../scripts/rehearsals/historical_retrieval/multiple_sittings.json) · [Earlier identified pairs](2026-12-02-public-historical-retrieval.md)

| Probe and gallery | Single reference | Expanded minimum | Expanded average |
| --- | --- | --- | --- |
| Townsend, present | Correct first, 0.793670 | Same | Same |
| Ruffin, present | Correct first, 0.879982 | Same | Same |
| Gordon, present | Correct first, 0.566799 | Correct first, 0.566799 | Correct first, 0.563327 |
| Eveleth, naturally absent | No card, nearest Gordon 1.300442 | Same | No card, nearest Gordon 1.303516 |
| William Barnes, naturally absent | Two wrong cards, Jesse Barnes 1.243607 and Ruffin 1.277714 | Same | Same |
| Townsend, Ruffin and Gordon, each identity entirely withheld | Zero cards in three searches | Same | Same |

Gordon’s probe was 0.760724 from the new postwar reference alone. His two gallery references were 0.778320 apart. With William’s documented brother Jesse in the gallery, minimum distance to Gordon fell from 1.415240 to 1.409017 and Gordon stayed fourth. The two CPU runs returned identical distances and ranks across all three policies.

## Replaying the frozen top-card margin

The December 1 policy displays only the nearest card when its distance is below 1.30 and the next distinct sitter is at least 0.10 farther away. We applied that exact rule to the saved expanded-minimum scores, with zero additional model runs. A fallback means that the rule displayed no top card. [December 1 policy and synthetic holdout](2026-12-01-review-retrieval.md) · [Score-only replay](../../scripts/rehearsals/historical_retrieval/frozen_margin.py)

| Search group | Distance only, correct / wrong / fallback | Distance and margin, correct / wrong / fallback |
| --- | --- | --- |
| Five distinct full-gallery probes | 3 / 1 / 1 | 3 / 0 / 2 |
| Of those, three mates present | 3 / 0 / 0 | 3 / 0 / 0 |
| Of those, two naturally absent | 0 / 1 / 1 | 0 / 0 / 2 |
| Repeat the three mated probes with their identity withheld | 0 / 0 / 3 | 0 / 0 / 3 |

William’s brother led Ruffin by 0.034107, so the frozen margin suppressed the single wrong top card. Both names qualified for the separate per-card distance rule. The genuine top-card margins were 0.565992, 0.455555 and 0.819448. Here the margin retained 3/3 correct top cards. On the earlier 17 synthetic holdout searches it retained 3/5 correct cards, left three wrong displays and increased fallback from 5 to 11. This photographic sample has one sibling pair, one sitter with a second reference, five distinct male probes and unknown model-training overlap. It supports further testing of the fixed margin and supplies insufficient evidence to change the production display or ranking policy.

## Replay

From the repository root with the project environment active, set the evidence directory and use fresh output filenames. Omitting `--execute` verifies the input and model hashes. The model replay uses the local CPU with outbound sockets denied and writes only detection counts, model and protocol fingerprints, distances and ranks. [Photo replay](../../scripts/rehearsals/historical_retrieval/multiple_sittings.py)

```sh
p="$HOME/Rhodesli-Practice/December-Recognition/evidence"
NO_ALBUMENTATIONS_UPDATE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -m scripts.rehearsals.historical_retrieval.multiple_sittings \
  --old "$p/historical-retrieval-primary" --siblings "$p/historical-photographic-kinship" \
  --additional "$p/multiple-sittings" --output "$p/multiple-sittings/replay.json" --execute
python -m scripts.rehearsals.historical_retrieval.frozen_margin \
  "$p/multiple-sittings/replay.json" "$p/multiple-sittings/replayed-margin.json"
```

The original protocol SHA-256 is `fa80b4b0152209247c4d47965ec745306cfb0739e1c67a9bc2f1a2eba366789a`. The expanded matrix receipt is `af4d1f3b4772935ebd985623a5483b1278965c2f658c20c1d232704e16b74024` and the top-card receipt is `d667bcaeaaa9307f061a1db5f0e06cfb57b9d1bdd36d2939e7ca2a5058319c96`.
