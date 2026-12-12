# Which file order keeps related images within a short browse?

## Question and scope

For an offline browse of this one target source, does sorting by the embedded four-digit counter instead of ordinary filename order bring materially more independently corroborated related scans within a short review window? A relationship here is a duplicate exposure or a different exposure at the same sitting as judged in existing blinded whole-scan packets. Report both types separately. This decision never links fronts to backs, identifies people, assigns historical events, infers chronology or changes any record.

This is a secondary analysis of existing blinded judgments with a new endpoint. The prior file-order test compared immediate directed neighbors to operation clocks and failed its support gate. Here the endpoint is **undirected local access to known related scans**, without clocks. Earlier duplicate and sitting summaries are known. Their panelists saw no filenames. Real source data were never used to train or fit either order. No new independent reader replication is claimed. We screened unlabeled graph support at several distances before freezing. No outcome-by-order table may be consulted before freeze.

## Membership and executed methods

Use the complete 636-file source, a single held-out source and collection with no explicit album keys. Require unique basenames, unique leading five-digit counters and unique trailing four-digit counters before any optional underscore-letter suffix. All 636 belong in each order, even those without a reviewed link. No other source enters either order. Use ordinary sorted basenames as baseline. Sort by the final four-digit integer ascending for the candidate. Require no ties. Distance is absolute difference in zero-based ranks, without wraparound or gap imputation. Direction reversal leaves all distances unchanged.

Test a budget of at most 40 nearby files per scan, 20 before and 20 after. At the ends use only existing positions. Both orders offer 12,510 unordered within-window comparisons. This budget is a practical design choice made after checking unlabeled support, not an optimized distance. Also report radii 1, 5, 10 and 40 descriptively without changing the decision.

Use only the existing 134 direct nonidentical M2 candidate pairs. Require 95 direct pairs with both ends in this target, in 65 connected components. Retain excluded endpoints as bridges when grouping and keep exact-byte duplicates together. Require that all target repeat components are closed within this source. Never infer a link transitively. Score only these 95 direct observations. The unjudged remainder of the 12,510 comparisons is unknown, never a negative. The analysis measures access to known material in the previously reviewed frame. It cannot estimate the precision of all nearby files, the accuracy of dates or archive-wide recall.

The executed baseline includes 19 reviewed edges and the candidate includes 33 at radius 20. They share 14. The 5 baseline-only edges occupy 5 components. The 19 candidate-only edges occupy 15 different components. Two of those also have a shared edge. The primary metric credits an additional direct link once per component per method even where a shared link already exists. Also report unique components reached by either method, so the distinction remains visible. Use private digests to pin the order predictions and analysis before combining with votes.

## Blinded reference

Use the completed independent Sonnet and Opus whole-image reads from the earlier paired print studies only on coordinator authorization. Match each packet key to its own complete set of votes by opaque ID. Require 60 candidate pairs from the first packet and 74 held pairs from the second. Their disjoint union must equal the original 134 edges. Discard the other packet rows, which served as controls. Both old reader roles are from the same provider and may share errors. No new readers, new scans or new labels. Retain all earlier eligibility and control limitations. Use labels only, no text, reasons or identity information.

Two identical SAME_PRINT or two identical SAME_SITTING labels confirm an edge. Two DIFFERENT labels reject it. Every other pair, including a split between the two positive categories, is unresolved and yields zero. Tabulate all four statuses by review wave and window, plus totals. Report the same-print and same-sitting gains separately. A gain entirely from repeated images supports only repeat navigation, not discovery of different views.

## Decision

For each method count components containing at least one confirmed edge within its window that is outside the competing window. Call these wins. One shared positive contributes equally to both raw yields and cannot itself produce a win. Let D be candidate wins minus baseline wins. Count unresolved-only opportunities on each side, excluding components already won on that side. Lower D subtracts the baseline's unresolved-only components. Upper D adds the candidate's unresolved-only components. The target is a net gain of five such components. Require at least eight observed wins across the two sides for either conclusive decision.

- INCONCLUSIVE on broken custody, nonmatching frame, missing or invalid votes, fewer than eight observed wins or unresolved bounds spanning the five-component threshold.
- ADOPT if eligible and lower D is at least five. Use the embedded order only as a local secondary browse for the supported type of evidence.
- REJECT if eligible and upper D is below five. Keep ordinary order.

This is a finite decision. With 15 versus 5 exclusive opportunities, independent equal confirmation probabilities of 0.65 per component and no unresolved outcomes, the probability of passing the gain and support conditions is 82.45% by binomial enumeration. At 0.50 it is 55.05%. These are planning scenarios under independence, not measured accuracy.

## Dependence and adverse checks

Resample 65 whole components with replacement in ascending minimum target digest order. Use NumPy Generator(PCG64(2026123101)) to draw a single 10000 by 65 array of integers in [0,65). Sum the signed wins with multiplicity and report linear 2.5 and 97.5 percentiles, plus the minimum and maximum D from omitting one component. These are concentration checks for this source, without a claim of between-album or between-source uncertainty.

As an adverse control randomly permute the ranks of all 636 files relative to their known links 10,000 times, using a separate NumPy Generator(PCG64(2026123102)), one permutation per draw starting from ascending basename order. Count confirmed direct edges at distance at most 20 for each permutation, including multiplicities only once per edge. Report the median and 95th percentile and both observed edge counts. Also check exact equality under reversal. Neither control can change the selected radius or rescue a failed comparison. Never use the new order for automatic linking.
