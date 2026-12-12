# Finding written or stamped photographic backs

## Decision

In one held-out source, can a lettered filename suffix or a paper-and-ink ranking find at least five extra corroborated marked backs per 40 inspections over content-blind review? This is an offline queue decision. A marked reverse is a lead for documentary research. No front/back pairing, date, event, ownership, family membership or identity follows. A marked front or a separate document can be interesting without being a marked back. No transcriptions, personal descriptions, identity analysis, production operations or changes to records.

## Separation and eligibility

Keep the entire source out of development. No real training or calibration. Develop on invented geometry and paper patterns only. No study labels, earlier judgments, individual prior scores or reader outputs inform selection. Use the preexisting local inventory with 945 catalog keys. Group all indexed records by nonempty source, collection, album and album_id, as separate types, joining records missing both source and collection. Include exact byte matches and all 134 M2 potential-duplicate edges, retaining unindexed bridges. The 636 available target scans fall in one source block. No explicit album identifiers occur. The whole block is held out, so there is no album split or estimate of between-source variability. Cross-source and unrecorded dependencies may remain.

Within the source choose the smallest original byte SHA-256 per connected duplicate component, breaking ties by basename. This leaves 557 representatives. Remove whole components already used in the two prior paired print packets, whole-scan routing, missed-print packet or the separate documentary-year target review. Use membership only, including unindexed edge endpoints and exact prior bytes. The six generated rescan controls are represented by their source scans. Retain 321 unique representatives. Unobserved duplicates remain possible. These exclusions restrict inference to the resulting pool.

## Predictors and executed comparator

A suffix is exactly one underscore and one ASCII letter following an ASCII digit at the end of the filename stem. Of 636 scans, 116 qualify. There are no repeated stems after removing that suffix, so this cannot assign a companion. Of 557 representatives 105 qualify, and 65 of the final 321 qualify. Sort eligible scans by original digest then basename before any sampling. Use Python 3.11. Each list costs 40 reviews.

1. Suffix is a simple random sample without replacement of 40 among 65 with Random(2026122901).
2. Ink is the top 40 by descending score from the frozen ink.py, then ascending digest and basename. The score uses reduced grayscale at most 640 pixels on the long side, discounts the outer 4%, rewards pale quiet areas with sparse dark strokes and penalizes texture and large tonal changes. The code digest is 4abf526731c698c83120a63291442acdf5b6958894ba77b449508387ca4e02be. It was pinned before any real score. All 636 scores are finite and distinct. Pale fronts, diagrams and scratches can score highly. Faint pencil and dark backs can be missed.
3. Blind is a simple random draw without replacement of 40 from the entire 321 using a separate Random(2026122902).

Both candidates share five positions with blind, and the candidates share six with each other. Require a union of 105. Use exactly these draws, no substitutions. Eligible snapshot SHA-256 ff5f1b9c32f16a9f8ca3cf2de179e8c6ea8644d15c494422d11dc6a7b48b7aa5. Score file SHA-256 4df2a221ac0dcf2ad065ef3b48be17caf8fb5097680f7692c7106bf7816f05b1. Before freeze only membership, predictor values, overlaps and design assumptions may be inspected. Pin lists, code and inputs after freeze and before rendering. Pin scoring and all packet commitments before reading.

Each comparison has 35 exclusive positions per side. Under independent confirmations at assumed rates 25% and 5% for candidate-only and blind-only positions, exact binomial convolution gives 80.87% chance of gaining at least five. At 15% versus 5%, it is only 33.54%. These are design calculations conditional on passing controls with resolved outcomes. Shared items cancel. Dependence, ambiguity or low prevalence can make the decision less sensitive. Neither calculation forecasts actual prevalence.

## Blind material and controls

Use only the approved packet. Sort the 105 distinct scans by digest then basename. Sample five unique repeat originals with Python Random(2026122903), append those repeats in draw order, then append three synthetic positives and three synthetic negatives in variant order. Shuffle once with the same stream. Assign unique opaque eight-character IDs by repeated choices from ABCDEFGHJKMNPQRSTUVWXYZ23456789 using that stream. Use controls.py SHA-256 1a307928cfffb5d3c461c154744ce7303bfc195e9bdb9695368edeb347cc34ec. Positive controls are invented photo reverses with handwriting or stamps. Negative controls are a blank, a written standalone memo and a ruled test chart. Controls test instructions and gross errors. They cannot certify real-scan sensitivity.

Present all 116 entries in 29 ordered 1600 by 1600 sheets in row-major order. Four 800 by 800 cells each contain one opaque ID and the complete EXIF-oriented scan on white. Fit RGB within 768 by 736 using Lanczos without enlargement. No crops, enhancements, metadata, side labels or extra derivatives. Use JPEG quality 90 with 4:4:4 chroma. Repeat pixels before compression must match except for ID. Record private ordered key, manifest with sheet hashes and common instructions. Readers see only the instructions and sheets. Keep every file, key, name, literal mark, reading and per-item result private. Public output is code, frozen protocol, digests and aggregates only.

Use a fresh blinded Astra reader and an independent Gemini reader, under coordinator control. If Gemini is unavailable, the coordinator may designate a fresh Claude reader after the reset instead, before either role starts. Pin both roles in advance. Never use two Astra readers. Neither predictor is a model judgment. At most two simultaneous readers. Each reads all sheets in manifest order with identical instructions, no communication or other access. A role may use two sequential isolated chunks of 15 then 14 sheets, combined in order. Seal until both are complete and the coordinator releases them. No substitution based on responses.

## Reference

Classify each cell independently. Never describe, identify or compare people. No transcription, guesses from file order or outside information. Return only an ordered JSON array with one object per ID containing id and label. Use one label.

- PHOTO_FRONT when a photographic image dominates, even with a border, handwriting or stamp.
- BACK_WITH_WRITING_OR_STAMP when the visible side is recognizably the reverse of a photograph or photo card and carries added writing, a stamp, cancellation or processing imprint. Require reverse evidence such as photographic paper backing marks, a divided photo postcard layout or a clearly bounded print verso. Blank printed lines or manufacturer stock branding alone do not count as added marks.
- BACK_BLANK for an identifiable photographic reverse without those added marks.
- MOUNT_OR_CARD for a mount or card that is neither a dominant photographic front nor a secure photographic reverse.
- DOCUMENT for a standalone written or printed document or form. Ink alone cannot establish a photographic reverse.
- OTHER for other clearly recognizable material.
- UNSURE for ambiguous role, possible but unresolved marks, unclear reverse evidence or insufficient detail.

Only two matching BACK_WITH_WRITING_OR_STAMP votes count as one hit. Score everything else zero. Track as unresolved every disagreement and either reader's UNSURE, including double UNSURE. Matching other definite labels are resolved negatives. Report per-arm consensus label counts, per-reader abstentions, disagreements, total agreement, marked hits and combined secure backs including blank. Report the broader non-front classes separately. Never infer that a suffix denotes a particular variant or supplies a linked front.

## Inference and action

Missing, additional, duplicate or out-of-order readings, a changed commitment, a missing required scan or a custody failure block inference. Report INCONCLUSIVE without repair or imputation. Each reader must call at least two of three positive controls marked backs, no negatives marked backs and at least four of five repeats identically. A control failure makes both comparisons INCONCLUSIVE. Exclude controls and repeats from all study denominators.

For each candidate versus blind report hits per 40, shared hits, exclusive hits, the net gain and gain divided by 40. Shared ambiguities cancel. Bound the gain by subtracting unresolved blind-only scans for the lower limit and adding unresolved candidate-only scans for the upper. Each comparison is a separate fixed-queue decision.

- ADOPT for offline review within this pool if the lower limit is at least five.
- REJECT if the upper limit is below five, including a well-resolved zero yield.
- INCONCLUSIVE otherwise.

If either passes, recommend only passing methods. If both pass use the higher lower limit, then the higher observed gain, then the cheaper suffix rule. Otherwise the overall decision is REJECT only if both reject. If either is inconclusive and neither adopts, report INCONCLUSIVE. No automatic linking or change to the archive.

Report exact marginal 95% equal-tail hypergeometric limits for the population count and fraction of confirmed marked backs and of all confirmed backs in each probability sample, retaining counts whose two inclusive tails are each at least 0.025. Population sizes are 65 and 321. These intervals refer to fixed consensus outcomes under sampling without replacement. They do not measure reader error or give joint coverage. The ink list is fixed and ranked, so report its exact observed yield and unresolved bounds only. No superpopulation significance claim or generalization to another source.

If confirmed marked backs exist, propose a separately frozen blind documentary-year reading on the backs themselves. Never transfer a year to an exposure or unlinked front.
