# Resuming the archive experiments · December 11

The [original freeze](PROTOCOL_P4.md) stands. At its deadline only three photographs had paired boxes, below the minimum of 20. No decision is possible from that run. The continuation fixed its analysis plan privately before comparing the new annotations. It retains the original 32 photographs, without topping up the sample in response to outcomes. Results from a changed reader pairing must be reported separately. Localization means drawing rectangles. No identities enter the experiment.

## Was the sample recoverable?

The working directory was lost. Reconstruction used the original seed, ordered file pool, stored geometry, historical summaries, retained independent annotations and a new detector pass. Two reconstructions produced the same draw. These are checks on reconstruction, not an independent resampling of the archive.

| Stratum defined by additional detections | Frame | Draw | Stored boxes | Weight per photo |
|---|---:|---:|---:|---:|
| At least two | 8 | 8 | 74 | 1 |
| One | 18 | 9 | 56 | 2 |
| None | 99 | 15 | 148 | 6.6 |
| Total | 125 | 32 | 278 | |

All 11 distinct images with surviving annotations agreed on dimensions. There were 8 outputs from the first reader and 6 from the second, with 3 overlaps. None of the 32 appeared in the development or pilot samples. The photo previously seen in reconnaissance was absent. Twelve of the 32 also occur in the separate crop-quality draw. The experiments cannot be counted as independent replications. File-level separation alone cannot rule out related prints.

The target is a domain selected from **stored detections**. It excludes zero-box images and can miss badly underdetected group photographs. The draw deliberately enriches for the tested system's extra boxes. Pooled recall describes that draw alone. For domain estimates multiply both the numerator and denominator by the table weights before division. Preserve whole photographs and pairing in the bootstrap. Resampling the census stratum adds variability relative to treating it as fixed. The protocol interval is retained.

## Files with no detections

All seven indexed files with zero stored detections were already in the earlier exercise. The new pending-folder walk found 18 top-level files plus 14 nested files. All 32 decoded. At 640 pixels and score ≥0.50, zero of 18 top-level and zero of 14 nested files produced no box. The respective descriptive 95% Wilson intervals for a zero-output rate are 0–17.6% and 0–21.5%. Combined, 0/32 gives 0–10.7%. These are a folder census. The intervals describe hypothetical repeated sampling and cannot establish performance outside this folder. No pending file met the trigger for zero-output annotation. A box can be spurious, and other faces may still be missed.

## Why test tiles, and what can be reused?

[Guo et al.](https://arxiv.org/abs/2105.04714) report SCRFD results on WIDER FACE. Those results supply no archival recall denominator. [Akyon et al.](https://arxiv.org/abs/2202.06934) study slicing for small objects. Magnification can recover a small target but also add duplicates and change localization. That is why the archive experiment counts unmatched boxes, checks overlap thresholds, and compares whole images in pairs. A box that misses a consensus rectangle is not automatically a false positive.

The [InsightFace project](https://github.com/deepinsight/insightface#license) and [package terms](https://pypi.org/project/insightface/) distinguish MIT code from supplied pretrained weights restricted to noncommercial research. This local research uses existing detector weights only. No new deployment or weight redistribution follows. [CORAL](https://arxiv.org/abs/1901.07884) concerns ordered classes. Rank consistency by itself cannot validate a historical date. An inscription, postmark or scan timestamp may supply a bound or a later event. A claim of capture-year accuracy needs independently supported capture years.
