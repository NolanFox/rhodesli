# Photo intelligence campaign: baseline and experiment results (2026-12-08)

Coordinator: Opus 5.5 (`claude-opus-5-5`), standard mode. Research specialist: Fable 5.1 High
(response-side receipt `claude-fable-5-1`, effort `high`; 5.2 was requested but the runtime's
`fable` alias resolved to 5.1). Independent acceptance: Codex `gpt-6.2-sol` (AUDIT.md). All work ran
offline on an Intel i9-9880H CPU; no service was woken, no paid call made, canonical embeddings
untouched (challengers live in shadow files). Numbers below are from the **repaired** protocol
(after the acceptance pass). Receipts: `receipts/` (identity ids salted per run). Inventory:
`INVENTORY.md`. Literature: `FABLE_RESEARCH.md`.

## Corrections (2026-12-08 recovery; independent claims audit in `receipts/claims_audit.md`)

The numbers below are offline results on the 2026-03-31 snapshot; nothing here was measured on the
deployed site, and no second team has reproduced them. Read them with these corrections:
- "Production" in tables and receipts means the stored-vector offline baseline (C0), not the deployed system.
- "Correct and under Tier 1" is 72.9% (409 of 561), not 73.3%.
- The large-gap error concentration is a label-pair statistic: the most-confused pair accounted for 64 of
  74 errors (20+ years) and 102 of 115 (30+). The runner does not establish their relationship or
  matched ages; "a father/son pair" is an unverified interpretation.
- Age gaps use estimated capture years (Gemini labels, CORAL fallback), and CORAL may date colour
  prints too early (PHASE2_RESULTS); the 20+/30+ slices rest on 11 and 9 people.
- Prototypes (-5.5 [-11.5, 0]) and AdaFace (no established gain) are "not adopted on this snapshot",
  not general rejections; both intervals include zero. S-norm's loss applies to the tested cohort setup.
- Bootstrap intervals resample identities but stay face-weighted; "P(<=0)" is the share of bootstrap
  draws with a non-positive delta, not a p-value.
- The acceptance pass was an independent code review of the first submission; the repaired run was
  re-executed by the campaign, not independently reproduced.
- "Untested" now excludes multiscale detection consistency, selected People search checks and a small
  TrOCR test (phase 2); true detector recall, general search quality and the generation-aware prior
  remain untested.

## 1. Benchmark protocol (AD-253)

- Ground truth = human anchors of CONFIRMED identities only (635 faces, 92 identities). Model
  candidates are never labels.
- **Exposure/sitting groups**, one map shared by every runner: same photo, identical file SHA-256,
  or two faces anywhere in the archive with embedding cosine >= 0.85 and aligned-crop correlation
  >= 0.90 (or cosine >= 0.97). Calibrated on the two duplicate pairs Dot verified non-biometrically
  on Dec 7 (02044/02155, 02151/02179): both merge. A visual check of the widest merged group showed
  one studio sitting (two crops of one frame plus two other poses), so groups mean "one exposure or
  one sitting". 369 near-duplicate links; the 635 anchors form 420 groups. A query never sees its group.
- Full-gallery closed-set identification, misses counted: 561 queries. Open-set: 63 probes
  (single-group identities removed from the gallery). DIR at FPIR = fraction of ALL known queries
  identified at rank 1 under the threshold that admits that fraction of unknown probes.
- **Age-gap holdout (new instrument):** for each query, every same-person exposure group with any
  member within N years of the query (or undated) is withheld; impostor galleries untouched. Years:
  Gemini labels (271 photos) else the production CORAL decade model (430 photos; 4.1-year mean
  disagreement with Gemini on 47 overlaps). Years are estimates.
- Identity-level cluster bootstrap, paired for deltas; "inconclusive" whenever a 95% CI touches 0.
  Pre-registered identity-hash dev/test split; no hyperparameter was tuned on this data.
- Controls (deliberately relaxed, not results): label shuffle 19.2% (chance under the identity skew);
  no exposure dedup 97.4%; legacy top-5 shortlist filter (also no dedup) 98.8%; gallery including
  model candidates 97.5% (+0.2, CI [0, +0.9]).

## 2. Baseline (stored w600k_r50 embeddings, best-linkage Euclidean; offline, not the deployed system)

| Measure | Value |
|---|---|
| Rank-1, 561 natural queries | 97.3% [94, 99] (identity-macro 86%) |
| Rank-5 / MRR | 98.8% / 0.980 |
| Low-quality tercile (feature norm) | 94.1% [84, 98] |
| Correct and under Tier 1 (<0.85) | 72.9% (409 of 561) |
| Unknown probes given a Tier-2 suggestion (<1.30) | **100%** (63/63; median best distance 1.23) |
| Open-set DIR at FPIR 5% | 96.8% at distance 1.14 (achieved FPIR 3/63) |
| Verification TAR at FAR 1e-3 / 1e-2 | 5.2% / 34.6% (genuine median cosine 0.365) |
| **Age-gap holdout rank-1** | **96.7% (>=10y; 516 q, 21 people), 84.6% [76, 99] (>=20y; 479 q, 11 people), 61.9% [47, 92] (>=30y; 302 q, 9 people)** |

Natural labels look solved because almost every query has a near-age sitting of the same person.
Withheld, performance falls steeply. One label pair accounts for 64 of the 74 errors at >=20y and
102 of the 115 at >=30y (computed by the runner, `confusions`). The runner does not record their
relationship or ages; reading it as kin resemblance at matched ages is an unverified interpretation.

## 3. Experiments (same queries, paired deltas vs C0; percentage points)

| Condition | All 561 | Low quality | >=20y holdout | >=30y holdout | Verdict |
|---|---|---|---|---|---|
| C1 flip-TTA (re-embedded r50 + mirror) | +0.2 [0, +0.3] | +0.5 | +0.4 [0, +1.1] | +1.7 [0, +2.9] | inconclusive, small |
| C2 S-norm (inbox cohort) | +0.4 [0, +0.6] | +1.1 | +0.4 [0, +1.1] | **-1.7 [-4.0, -0.5]** | not adopted: hurts at large gaps |
| C3 quality-weighted prototype | **-5.5** [-11.5, 0] | -1.6 | n/a | n/a | not adopted (interval reaches 0; child queries -16.7) |
| C4 k-reciprocal (k1=20, k2=6, lambda=0.3; shared graph) | +0.4 [-0.8, +1.0] | +1.1 | +4.8 [-3.3, +8.8] | +7.6 [-7.0, +14.3] | inconclusive; see section 4 |
| C5 AdaFace IR-101 WebFace4M (flip) | -0.4 [-0.6, 0] | -0.5 | +0.6 [0, +2.2] | 0.0 [-1.5, +0.5] | no gain; do not swap |
| C5 + S-norm (pre-registered) | -0.2 | 0.0 | +0.8 [-0.6, +3.3] | -0.3 | no gain |

Pairwise verification: k-reciprocal TAR at FAR 1e-3 5.2% to 26.0% (1e-2: 34.6% to 43.4%) on all
cross-exposure anchor pairs; not yet checked identity-stratified. No condition improves open-set
DIR at FPIR 5% (95.5-97.0% vs 96.8%; prototypes 89.7%).

## 4. k-reciprocal: identity-stratified, withheld-exposure-free check

The shared k-reciprocal graph contains every face, including copies of withheld sittings, so a
pooled gain can come from bridges that would not exist for a truly unseen sitting. Here, per query,
every row of every withheld exposure group and the query's own exposure mates are removed from the
graph AND from all three conditions' galleries; queries are sampled identity-stratified (at most 6
per person, seed 17).

| Holdout | n (people) | Baseline | k-recip, shared graph | k-recip, withheld-exposure-free graph |
|---|---|---|---|---|
| >=20y | 61 (11) | 85.2% | 85.2% (+0.0) | 88.5% (+3.3 [0, +10.0], P(<=0) 0.33) |
| >=30y | 42 (9) | 69.0% | 71.4% (+2.4 [0, +7.1]) | 71.4% (+2.4 [-5.4, +9.8], P(<=0) 0.38) |

Verdict: inconclusive. Point estimates are positive but every CI touches 0 and only 9-11 people
carry the slices. Do not use it as the auto-cluster scorer; re-test when more people have
long-span anchors, and test it as a pairwise verification signal identity-stratified first.

## 5. Degradation robustness (query crop degraded, gallery clean, 561 queries)

Comparator here: production recognizer re-embedded with flip-TTA (not the stored vectors), against
AdaFace IR-101 with flip-TTA; identical aligned crops and degradations.

| Degradation | w600k_r50 (flip) | AdaFace IR-101 (flip) | Paired delta [CI], P(<=0) |
|---|---|---|---|
| none | 97.5% | 97.0% | -0.5 [-1.0, 0] |
| 16 px | 93.9% | 95.9% | +2.0 [0, +6.2], 0.03 (inconclusive) |
| 24 px | 95.5% | 96.4% | +0.9 [-0.8, +5.7] |
| Gaussian blur sigma 2 | 97.0% | 96.8% | -0.2 |
| JPEG q10 | 95.5% | 97.3% | +1.8 [-0.4, +5.5], 0.09 |
| fade + grain | 96.4% | 96.6% | +0.2 |

On already-aligned crops with synthetic degradation, the r50 recognizer with flips drops 3.6 pt at 16 px (real small-face accuracy unknown). AdaFace's
advantage at extreme low resolution and heavy JPEG is suggestive but not established, and it costs
0.5 pt on clean crops. Label selection bias matters: unlabeled faces are far smaller than labeled
anchors (under 48 px: 12.4% vs 1.1%; under 32 px: 4.9% vs 0.5%), so discovery targets are harder than
this benchmark. A quality-routed challenger for faces under ~32 px needs a labeled small-face set
first. Detection is the other half: 171 stored faces (5.2%) are only re-found in a local window around
their box and 5 not at all.

## 6. Implemented improvement: shadow suggestions with calibrated bands

`rhodesli_ml/shadow_suggestions.py` (offline; not imported by `app/`): human-anchor galleries
only; best identity plus the runner-up only when within 0.05 (never more than two cards); bands
strong < 0.85, plausible < 1.14 (the FPIR-5% point on only 63 probes; re-measure), weak < 1.30.

| Measure (same 561 known queries / 63 unknown probes) | Production (best only, < 1.30) | Shadow |
|---|---|---|
| Correct identity among shown cards | 97.3% | 97.9% (1.04 cards per face) |
| Correct identity shown if the weak band is collapsed | n/a | 97.3% |
| Unknown probes given a strong or plausible suggestion | 100% given a suggestion | 4.8% (the rest only "weak") |
| Correct best matches that fall in "weak" | n/a | 3 of 546 |
| INBOX-state faces (1,688) with a suggestion | 1,615 | 423 strong/plausible, 1,192 weak-only |

In the offline replay, collapsing the weak band keeps the one-card baseline's correct count (546 of 561) while removing about
three quarters of the suggestions an INBOX reviewer would see. A product decision for the owner;
nothing changes in production.

## 7. Contextual evidence (issue #16, AD-254)

On the snapshot: 54 identities with lifespans, 769 annotations (621 human). Flags (all "review",
because no in-scene role has been verified by a person): 0 co-presence, 2 OUTSIDE_LIFESPAN, 6
FACE_AGE (for example, a face estimated as an infant annotated as a 36-year-old), 10
DUPLICATE_DATE_SPREAD (one studio sitting carries estimates of 1943, 1955, 1965 and 1970), plus 9
self-contradictory birth records reported as disputed ranges. Synthetic injection on 50 real
co-present pairs: 50/50 recovered (all "review"). Legacy auditor on the same data: 154 checks, 2
point-estimate "impossible" flags, 0 age flags. Named flags stay in a local file, not in git.

## 8. What failed, what is untested

- Rejected: quality-weighted prototypes, S-norm, AdaFace swap, InsightFace genderage for age
  slices, CORAL-only child slice (24 documented child queries, all trivially correct).
- Inconclusive: flip-TTA; k-reciprocal for identification (pooled and stratified); AdaFace on
  synthetic low resolution and heavy JPEG.
- Untested: KP-RPE ViT challenger, quality-routed ensemble, detector multi-scale recall,
  generation-aware context prior (data linkage missing), interactive search, any production surface.
- Limits: 9-11 people carry the large-gap slices; photo years are estimates; the snapshot is
  2026-03-31; open-set rests on 63 probes.

## 9. Runtime (Intel i9-9880H, CPU only)

Crop cache 11.5 min; AdaFace embedding 16.5 min (3,280 faces, flip-TTA); CORAL dating 2.2 min
(477 photos); main benchmark 68 s; degradation 19 min; stratified k-reciprocal check 15 min.
