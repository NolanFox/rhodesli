# When different newspaper pages contain the same portrait

Two of the six owner-review scans reproduce printed portraits with captions naming the same sitter. The surrounding newspaper pages have different dimensions, text, layouts and source hashes. In side-by-side source inspection the head angle, collar shape, tie knot and diagonal band sequence closely correspond. Treat A02 and A05 as a **probable shared photographic exposure**. The curator can confirm or dispute the grouping from the clippings. Exclude this pair from cross-capture retrieval until there is affirmative evidence of distinct exposures.

The archive's whole-scan comparison did not propose the pair. Two separate registrations of the already located print details also abstained. Each method and its acceptance criteria were recorded before measuring it. No identity inference was run.

| Test | Nominated detail | Control observations |
|---|---|---|
| Existing whole-scan signature | No suggestion. The whole clipping aspect ratios differ. | No accuracy estimate from one nominated pair. |
| Mutual SIFT matches and partial-affine registration in 2× context around the indicated portraits | Three of eight mutual matches aligned. Their convex hull covered about 0.12% of each crop and they occupied two quadrants. The criteria required 12 inliers, 60% of mutual matches, three quadrants and 8% coverage on each side. | None of four disjoint corner comparisons passed. Zero to three inliers each. |
| Printed garment detail below the face rectangle, aligned using the left half and checked on right-half gradients | Fit correlation 0.716, held correlation −0.119. The fit reached the boundary in both directions. The criteria required at least 0.70 and 0.50 respectively. | Two measurable corners returned held correlations −0.013 and 0.067. In the other two the proposed garment window fell outside the source. |

The garment implementation began its fit 7% of one face-box height below the box, preserving a 15-pixel search margin that stayed entirely outside the face. The protocol proposed starting at 1% before reserving that margin.

The controls are different regions from the same pages. Their count gives neither a population false-positive rate nor independent negative identity labels. The initial crop locations come from legacy candidate boxes and serve only to nominate a print region for comparison. Adjacent halftone patterns, different framing and page contrast complicate registration. The nominated pair was selected for suspected reuse, so the trial cannot estimate recall. Keep the curator's visual comparison available even after both methods abstain.

Run the local [print-registration comparison](../../scripts/rehearsals/archive_album/reprint_registration.py) with two source paths and displayed-pixel boxes. Using `--comparison` writes the optional alignment panel to a new private file. The custody hashes, coordinates, two protocols, full results and comparison images stay outside Git under `December-Recognition/evidence/reprint-capture-A/`. The existing archive decision remains a human review. [Owner review authorization](https://github.com/NolanFox/rhodesli/pull/15#issuecomment-7348977612)
