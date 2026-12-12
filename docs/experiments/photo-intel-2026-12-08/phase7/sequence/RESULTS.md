# Can file order guide front/back review?

**INCONCLUSIVE. Keep the proposed links out of the review queue.** Under the [frozen rule](PROTOCOL.md), the 636 files yielded three resampling blocks after grouping by date and potential duplicates. The minimum was five. One block accounted for 614 files and every forward-counter suggestion.

The practical problem is visible even before considering uncertainty. Among 191 forward suggestions, 164 pointed to the wrong file or crossed a break. Neither the counter nor filename order supplies enough evidence to attach an inscription to a photograph.

## What the clocks measure

The primary reference is the next file by EXIF modification time, on the same calendar day and within 120 seconds. All 636 clocks parsed and were distinct. There were 368 such continuations and 268 breaks. This is an ordering of file operations. An edit or export can change that order. These times establish neither exposure dates nor physical front/back pairings.

The stronger fields were sparse. All 38 original-clock fields contained only whitespace. Of 52 digitization-clock fields, 38 were also blank. Fourteen parsed. After excluding five anchors where a method pointed to a file without a usable clock, nine remained, with six continuations. Filename order and the forward counter each recovered one of those six, on different anchors. The reverse control recovered none. The forward method abstained eight times. No stronger clock reached the comparison minimum.

## Held-out source

The two methods and reverse control used names only, with predictions hashed before clock extraction. The entire source was held out together. There was no training on real albums or images. A wrong suggestion on a continuation also counts as a missed continuation.

| Method | Correct / suggested | Precision | Recovered / 368 | Recovery | Wrong at breaks | Abstained |
|---|---:|---:|---:|---:|---:|---:|
| Full filename order | 43 / 635 | 6.77% | 43 / 368 | 11.68% | 267 | 1 |
| Forward counter | 27 / 191 | 14.14% | 27 / 368 | 7.34% | 62 | 445 |
| Reverse control | 67 / 191 | 35.08% | 67 / 368 | 18.21% | 44 | 445 |

The forward rule avoided 436 wrong suggestions and introduced eight. It recovered 12 continuations missed by filename order and lost 28. Abstention accounts for much of the drop in errors. The forward rule fell short of the 90% precision requirement. Its 27 correct suggestions exceeded the shuffled 95th percentile of one, but the reverse control recovered 67. Choosing the reverse direction after seeing this result would require a fresh test. Even in that direction, 124 of 191 suggestions were wrong.

## Uncertainty and reproducibility

The paired reduction in wrong suggestions was 67.30 per 100 files. The 95% block bootstrap interval was 66.12 to 100.00 across 10,000 valid draws. Recovery fell by 4.35 percentage points. Its paired interval ranged from a loss of 4.36 points to no change across 9,636 valid draws. These are concentration diagnostics. Three blocks cannot support reliable generalization.

The three blocks contained 614, 5 and 17 files. Removing the largest left just one continuation among 22 anchors and zero forward suggestions. Forward precision was defined in only 7,107 bootstrap draws. Its constant value in those draws reflects the single contributing block.

The [aggregate output](metrics.json) contains method denominators, intervals, valid draws and the pre-clock prediction digest. A separate implementation recounted the predictions from names, read headers, traversed the duplicate graph and reproduced the paired intervals. No historical grouping or archive mutation follows. For a future front/back test, require independent documentary or physical evidence, such as matching paper edges and damage, with ordering hidden from readers.
