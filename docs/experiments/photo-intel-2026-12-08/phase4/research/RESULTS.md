# Phase 4 continuation results

The [original protocol](PROTOCOL_P4.md) ended with only three paired photographs. These are the December 11 continuation results. [Recovery notes](CONTINUATION.md) explain reconstructed assignments, external sources, weight licences and pending files. The studies overlap, so their counts cannot be added as independent replications.

- [Box localization](RESULTS_BOXES.md) and [counts](BOX_COUNTS.md) cover all 32 paired photographs, clear and difficult cases, tiling and uncertainty. The sampling domain requires existing detections. It cannot measure archive-wide misses.
- [Quality correction](QUALITY_CORRECTION.md) and [held-out quality](RESULTS_QUALITY.md) distinguish the earlier 294 crops from the new 240 drawn from 150 photographs. Use the resized statistic for review order only.
- [Documentary years](RESULTS_DATES.md) reports 104 paired readings, 16 identical years and three competing evidence definitions. The trial cannot validate automatic display of predicted dates.
- [New challenge](RESULTS_CHALLENGE.md) tests directional edges on a separate sample. Noise resistance did not predict better choices on real disagreements.
- [Fixed review budget](RESULTS_BUDGET.md) uses 180 new photos. The lowest 36 resized scores captured 22 of 31 difficult crops. The apparent lead over sorting by size is uncertain.

## Audit limits

The directional challenge froze its protocol and metric. Its sampler was revised during filename reconciliation before drawing and was not hash-frozen. Separate replay reproduced the challenge draw, its scoring and the documentary error intervals. Some native dispatch records were unavailable or opaque. Blinding was intended and cannot be independently certified from those records. Same-model documentary readings can share errors.

The studies concern localization, visible detail and documentary dates. They supply no evidence about who appears in a photo. The test modules here use synthetic inputs. Run them with `python -m pytest test_*.py` from this directory. Images and reader-level records remain private.
