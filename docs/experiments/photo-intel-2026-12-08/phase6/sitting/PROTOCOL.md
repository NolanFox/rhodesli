# Can existing whole-image measures separate different exposures at one sitting from unrelated images?

## Decision and limits

This exploratory pilot informs whether to prioritize a fresh validation study for a curator's same-sitting review queue. No grouping, identification or app action. The Phase 5 development counts and later aggregate reader results are known. Neither a favorable ranking nor a subsequent protocol freeze makes this development analysis confirmatory.

## Population and measurement

Use only the original Phase 5 key, the original Sonnet and Opus reads, the 134 nonidentical M2 flags and the 60 saved development score records. Match votes by presentation ID and pairs by unordered file pair. Preserve the original scored direction and values. Verify a one-to-one match of all 60 candidate records, their flag membership, direction and inlier counts. Discard the 20 packet controls before analysis. Do not use reader reasons, pixels, metadata, new judgments, other Phase 6 scores or any biometric information.

Require both primary readers to say SAME_SITTING for a positive and both to say DIFFERENT for a negative. Exclude all other outcomes including SAME_PRINT and disagreements. Expect 10 positives and 7 negatives. Abort if inputs or counts disagree. Do not apply the print filter. These negatives come from an already geometrically similar candidate pool. The contrast may reflect differences in material type or templates.

## Ranking rules fixed before development calculation

- The baseline is the stored number of geometric inliers. Higher ranks toward SAME_SITTING.
- The primary comparison uses the stored dense tile agreement score, higher toward SAME_SITTING. It summarizes the lowest decile and median of aligned tile correlations. Use the stored score even if zero.
- The secondary comparison uses the stored whole-image overlap fraction (support), higher toward SAME_SITTING. This is the fraction of the target covered by the warped source.
- For each measure, compare all 10 × 7 positive-negative pairs of scores. Give a win one point, exact numerical ties half a point and losses zero. AUROC is points divided by 70. Report wins, ties, losses, AUROC and paired changes relative to the baseline. No rounding before comparison, reversal, fitting or threshold search.

## Dependence

Construct connected components from all 134 M2 edges, including bridges excluded from the ranking. Keep only components containing eligible comparisons and order them by their first eligible record in the saved development array. Use the remaining edges only for dependence grouping. No unobserved edge is an example.

Draw 10,000 replicates with NumPy Generator(PCG64(2026122405)). Each draws as many component indices as represented components, uniformly with replacement using one integers call of shape (10000, number of components). Repeat all observations in each selected component according to multiplicity. For all three measures use the same draws. Omit and count single-class draws. Give linear 2.5th and 97.5th percentiles for AUROC and changes on valid draws. Report the number of represented components in each class and the largest component's eligible comparison count. Also report the range of AUROCs after removing one component at a time and the number of invalid omissions.

These are descriptive sensitivity intervals. Fewer than 9,500 valid draws or fewer than five components contributing to either class marks uncertainty as sparse. Even well-supported development intervals do not cover reader errors or selection bias.

## Future validation

The primary candidate merits priority for a new study only if its development AUROC is at least 0.70 and exceeds the baseline by at least 0.05. This is a planning signal only. The overlap result is descriptive and cannot substitute for the primary.

Future confirmation requires a separately frozen study with untouched image pairs and components, independent blinded judgments, at least 50 consensus examples per class and at least 30 independent components per class. This is a minimum for evaluation, not a power guarantee. Require at least 9,500 valid paired draws, primary AUROC at least 0.70 and a positive lower 95% bound for its gain over inliers. No reuse of the already summarized Phase 6 outcomes as a blind test. No deployment follows from this pilot.
