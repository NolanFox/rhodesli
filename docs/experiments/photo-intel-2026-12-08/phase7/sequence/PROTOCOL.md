# Can an embedded counter recover useful scan neighbors?

## Decision and scope

Test whether a curator should try counter-based suggestions in a later blinded audit of front/back pairs. The comparison is immediate local succession under a file clock. The presence of two matching fields is insufficient evidence of a historical link.

Reserve a single intact source collection of 636 indexed JPEGs. Select by the exact private catalog collection string supplied at execution. Require one source, unique basenames and all local files present. No real development set, parameter search, reader labels, family assignments, or splitting of an album, source or duplicate group between fitting and evaluation. Generate only synthetic development fixtures. Treat this as a one-source census. Album labels are unavailable. Do not generalize across albums or sources.

Before freeze, the inventory showed 636 distinct leading numeric codes, 636 distinct terminal counters and 116 single-letter suffixes. There were 636 modification tags, 38 original tags and 52 digitization tags. No ordering or accuracy was inspected. Neither predictor may use a timestamp. No clock may be inferred from a filename. Device firmware or export software may determine both. Do not count their agreement as independent historical evidence.

## Locked predictions

Produce and hash both prediction lists before extracting times. Baseline for each file is the next in case-sensitive Python lexical order by full basename, with no successor for the last. Candidate uses the final run of exactly four ASCII digits in the stem, optionally followed by an underscore and one ASCII letter. The full numeric run must be four digits. Abstain on missing or ambiguous counters, overflow or a missing next integer. Return only the unique counter one higher. Do not wrap or fill gaps. Do not use the leading code to break ties. Predictions always use the full inventory even when scoring a subset. Include a reverse control that instead seeks one lower.

## Clock references and exclusions

Read only EXIF 306 (file modification) for the primary reference. Independently repeat on 36867 (original) and 36868 (digitized), never mixing tags or filling from another field. Use EXIF IFD then top-level. Parse six numeric fields with a four-digit year, two digits otherwise, standard colon, slash or hyphen date separators, one space or T and colon or hyphen time separators. Reject invalid datetimes. Treat times as written, without timezone adjustments.

For each tag, sort known times into unique time buckets. Remove anchors with a tied clock, or whose immediate next bucket is tied and within the same session. Define a session continuation as strictly later on the same calendar date and no more than 120 seconds later. The reference is the unique immediate successor on a continuation. Session ends, including the last file, have no successor. Drop an anchor from the paired comparison when any of the baseline, forward or reverse predictions points to an unknown or tied clock. Do not treat unknown clocks as known breaks. Report tags, parsed rows, ties, exclusions, paired anchors, continuations and breaks. The narrower references can have little common support. Report undefined ratios as null.

For each method count suggestions, correct and wrong suggestions, wrong links at breaks, abstentions and missed continuations. A wrong link to another file on a continuation is both a wrong suggestion and a miss. Precision divides correct by suggestions. Recovery divides correct by continuations. Wrong-link rate divides wrong suggestions by all paired anchors. Report paired baseline minus candidate wrong-link rate and candidate minus baseline recovery. Report raw counts alongside ratios. Include gain and loss counts. No imputation.

## Dependence and adverse controls

Treat each calendar day as a block. Join days connected by identical file SHA-256 or any earlier M2 candidate component, including paths through files outside the source. Use the private list of 134 M2 candidate edges without votes. Assign the entire block by the anchor, including when a prediction crosses a date. This is sensitivity to day and duplicate concentration. It cannot remove dependence from one device or model calendar errors. Report largest block and the point estimates after removing it, breaking ties by earliest date. Order blocks by earliest date. Use NumPy Generator(PCG64(2026122701)) afresh for each reference to draw 10,000 samples of G blocks with replacement, each of size G. Use common draws across methods. Recompute precision, recovery, wrong-link rates and both paired differences from pooled counts. Report valid draws and linear 2.5 and 97.5 percentiles, omitting undefined draws per statistic.

Test false joins at known breaks, the reverse control, and a scrambled order. For the primary reference, permute forward predictions including abstentions over paired anchors in lexical order 1,000 times using Python Random(2026122702), with a fresh copy each shuffle. Report the 95th percentile of correct counts using the higher order statistic. This is a negative control, not a randomization test of historical evidence.

## Decision in order

1. Missing inventory or fewer than 200 paired primary anchors, 100 continuations or 10 breaks means INCONCLUSIVE. If either direction of the counter recovers at least 99% of continuations with at least 99% precision, classify as INCONCLUSIVE for new information (near-deterministic). If even perfect abstention and retrieval cannot save two wrong links per 100 anchors over baseline, classify as INCONCLUSIVE (ceiling). Stop this method without retuning.
2. Fewer than five primary blocks or fewer than 9,500 valid draws on either paired difference means INCONCLUSIVE. No candidate suggestions with adequate primary support means REJECT.
3. ADOPT only for testing neighbor suggestions in a subsequent blind audit if all hold. Save at least 0.02 wrong links per anchor with a strictly positive paired lower bound. Lose at most 0.01 recovery with paired lower bound at least −0.05. Candidate precision must reach 0.90. Wrong links at breaks must not increase. Correct suggestions must exceed both reverse and the shuffled 95th percentile. If either narrower reference has at least 30 paired anchors and 15 continuations, it must show no increase in wrong-link rate and no recovery loss exceeding 0.05. Otherwise REJECT. Use unrounded comparisons.

The margin means at least 13 wrong links saved if all 636 anchors qualify. A positive result cannot attach inscriptions, infer an event, prove a physical pairing, date an exposure or change an archive record. A null result redirects the next study to physical or documentary evidence independent of file order.
