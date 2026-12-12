# Literal inscription and stamp extraction on whole archive scans

## Decision

Would a visual language model provide more accurate draft transcriptions than an executed local OCR baseline for later curator inspection? The study unit is one distinct whole scan, with one prespecified text block per scan. No identity claims, face analysis, name resolution, date inference, app changes or automatic acceptance. This design requires a future authorized execution. No real screening, transcription or OCR is part of the design turn.

## Inventory and blinded screening

Use only the read-only local originals. Sort regular, non-symlink, top-level files with case-insensitive extension jpg, jpeg, png, tif or tiff by basename. Take the first byte-distinct representative by SHA-256. Decode the first frame with Pillow, apply EXIF orientation, composite alpha on white and convert to RGB. Log unreadable and duplicate counts. Do not infer independence of variants from distinct bytes. Before any scoring, create a private index of input and output hashes and freeze the complete screening inventory. A changed inventory, altered sheet or incomplete response blocks the run.

Present a single full scan per JPEG without enlargement, at most 1600 pixels on its longest side, Lanczos, quality 94, 4:4:4, without embedded metadata or added labels. The opaque basename is its ID. Mix three generated blank controls. Use Python 3.11 Random(2026122701) for order and IDs, following the packet builder. Only blind images and common instructions go to a fresh screener. No sources, keys, prior outputs, date hints, OCR or transcriptions. Stream in manifest order, with no early stopping when quotas fill.

A blinded screener marks one rectangle around an isolated text block and its clockwise reading rotation, or SKIP. Use the displayed upright scan, x from left and y from top, integer coordinates on a 0–10000 scale and 0, 90, 180 or 270 degrees. Enclose entire lines with minimal margin. Never select a person, face or nontext illustration. Skip if the block cannot be safely isolated. Do not transcribe or identify anyone. Include apparently difficult or faded blocks if their layout is clear. Require at least four apparent characters, at most six lines, predominantly Latin letters or numerals, no legibility or date requirement. Skip dense forms, full article pages, ambiguous layouts and text in the photographed scene.

Use this mutually exclusive priority when several blocks qualify. For a tie within one layout take the topmost block, then leftmost.

1. STAMP covers an applied stamp, seal or printed studio imprint separated from surrounding material.
2. MARGIN covers a caption or inscription in the border of a pictorial print, outside the scene.
3. NOTE covers a free-standing inscription on a plain back or note, away from a pictured scene.

Require exactly one valid response per screening ID, no extra fields, duplicates or unknown IDs. All blank controls must be skipped. A complete screening pass is locked by its digest before any keying or system output. If a privacy concern emerges later, block the item without exposing it and stop for review. Never silently replace an item.

## Locked sample and presentation

Count the eligible scans per stratum before drawing. If any count is below ten, report UNDERPOWERED, retain the frame and stop. No substitution between strata. In STAMP, MARGIN, NOTE order, sample ten per stratum without replacement using one Python Random(2026122702) stream over each stratum sorted by source SHA-256. Save the full scan linkage, rectangle, rotation and stratum privately. Do not use OCR scores, reader confidence or apparent correctness for selection.

Project the rectangle to the EXIF-oriented original with floor for left and top and ceiling for right and bottom. Apply the specified clockwise rotation, then the same JPEG settings as screening. Use identical isolated text pixels for both systems and the independent reference keyers. No other crops. Mix a second presentation of the first sampled item from each stratum and three generated text-free controls. Shuffle and assign new opaque IDs with Random(2026122703). The 36 presentations represent 30 study items, three repeats and three negative controls. Repeated items keep their prespecified original as the scored presentation. No control enters any accuracy denominator.

Commit the packet builder and record digests of the protocol, inventory, screening responses, draw, private key and ordered JPEG manifest before reading. The coordinator keeps the key and all text, images, receipts, logs and individual outputs in the private experiment directory. No text or source identifiers in Git. No reader receives another role's work except the adjudicator as specified below.

## Independent reference and systems

Only the coordinator may initiate readers after applicable time and allowance gates clear. Use fresh, separate Sonnet and Opus keyers. Each returns exactly one record per opaque ID with fields id, status, text and date. Status is READ, BLANK or ABSTAIN. READ requires literal nonempty text. Preserve case, accents, punctuation, line order and visible errors. No guesses, completion, expansion, translation, external evidence or person identification. BLANK means no writing. Use ABSTAIN for any unresolved character. Both non-read statuses have empty text and null date. For READ, date is the exact contiguous numeric date span or null for none. Use AMBIGUOUS for multiple or uncertain date fields. Record each initial reading independently before comparison.

Accept matched normalized READ text and date status only when both keyers agree. For every mismatch, blank or abstention, an independent curator first keys the same pixels blind and then reviews anonymized alternatives without model predictions. Retain an exact normalized reading supported by at least two of the three or mark unresolved. Apply the same rule separately to the date field, requiring the span to occur in the accepted text. A reference blank or unresolved text is unscorable for CER and stays in coverage counts. A disputed date can remain unresolved even with accepted text. Report pre-adjudication exact agreement, abstentions, changed items, unresolved counts and repeat agreement. No source enrichment or inference.

Execute both systems on each identical JPEG independently before releasing reference outputs. Record exact versions, input digests, settings, failures and predictions. Neither sees the draw, layout, review history or any other response. No parameter tuning.

- Baseline is an offline Apple Vision VNRecognizeTextRequest, revision 3, accurate recognition, en-US, language correction disabled, minimum text height zero, no custom vocabulary. Record the OS build. For each observation use the top candidate. Order by descending bounding-box upper edge in Vision coordinates, then ascending left edge, then original observation index. Join with newlines. No observations gives empty text. Unavailable revision or language blocks comparison. A runtime error is an incomplete run, never a blank.
- Candidate is a fresh coordinator-authorized Gemini 4 Neon High visual reader, pinned with its execution receipt, one presentation per context. Use the common literal transcription instruction from the packet. No tools, prior context or correction pass. Record READ, BLANK or ABSTAIN. Score the returned text only. Never substitute a different model silently. If unauthorized or unavailable, leave the comparison pending.

## Literal scoring

Normalize reference and prediction identically by Unicode NFC, converting all runs of Unicode whitespace to a single ASCII space and stripping outer whitespace. Keep every other character, including case, punctuation, accents and dash variants. No compatibility folding, edit cleanup or spelling repair. Unit-cost Levenshtein distance uses Unicode code points. Empty output, BLANK or ABSTAIN on scorable text incurs one deletion per reference character. Do not clip insertion-heavy error rates. A missing output record invalidates the comparison.

For each stratum report sum of edit distances divided by sum of reference lengths (CER), median item CER, exact normalized text matches, scorable items out of ten, coverage by system, and abstentions. The primary comparison is the equally weighted mean of the three stratum CERs, candidate minus baseline. An empty denominator is undefined. Also report bounds on exact transcription success among all ten per stratum by treating each unresolved reference as first a failure and then a success. CER is conditional on the scorable set.

A date field is a visible three-part numeric string with day and month of one or two ASCII digits and year of two or four digits, or four-digit year first followed by month and day. Use the same separator twice, one of slash, period or ASCII hyphen, with no internal spaces or adjacent digits. Match year-first before day-first, scan left to right without overlap, no calendar correction, reformatting or century inference. Do not count isolated years. Use the same deterministic extraction from each normalized prediction. Exactly one match identical to the adjudicated literal span is correct. Multiple matches, missing dates, wrong digits, punctuation changes or abstentions fail on reference-positive items. Report exact numerator and denominator and two-sided Wilson 95% bounds (z=1.959964) per stratum and pooled. Report any predicted date on an adjudicated date-absent item as a false positive. Exclude ambiguous or unresolved reference dates and report them separately. Zero denominators give null.

## Uncertainty and action

Use NumPy PCG64(2026122704), 10,000 paired bootstrap draws, resampling scorable whole scans with replacement within each stratum at its scorable count in the fixed layout order. Keep both predictions together. Recompute ratio CERs and their equally weighted difference. Report linear 2.5th and 97.5th percentiles. These descriptive intervals do not correct shared handwriting, unrecognized duplicates, reference errors, screening selection or the small sample.

Report incomplete evidence for broken custody, missing reads or execution failures. With complete runs report control failures if either system emits nonempty normalized text on any blank control or either primary keyer has fewer than two of three matching normalized repeat responses including status. Report repeat exact agreement for each system as well. A failed control blocks advancement. Fewer than eight resolved nonempty references per stratum is UNDERPOWERED for CER. Fewer than five resolved positive dates overall is UNDERPOWERED for dates. No decision to advance without both endpoints supported.

Prioritize a larger independent curator-assistance study only if controls pass, candidate macro CER is at least 0.05 lower, its paired difference upper bound is below zero, no stratum CER worsens by more than 0.05, and the candidate has at least as many exact date hits and no more date false positives than the baseline. Use unrounded values. Otherwise do not advance. No archive-wide or production claim follows.
