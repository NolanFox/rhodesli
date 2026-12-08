# Fable 5.2 synthesis, phase 2 (verbatim, 2026-12-08)

Provenance: `claude-fable-5-2`, effort high, standard tier, run through the exact-model guard
(`scripts/model_guard/pinned_claude_run.py` in the owner's research repo), no tools, one turn, 180 s,
17,840 output tokens; receipt verdict PASS with every assistant event carrying model
`claude-fable-5-2`. Input: a 31k-character casebook assembled by the Opus coordinator from this
session's results (it truncated two of the nine birth records and three sitting groups, as the answer
notes). The coordinator's response to each critique is in PHASE2_RESULTS.md section 5. Reproduced
verbatim below; it is model output, not a source. One name is replaced by its identity ID ([cca5f7ff]) because that person was born in 1926 or 1928 and no death is cited here.

---

**Scope note.** The casebook excerpt contains only 7 of the 9 birth records (it cuts off after Big Leon Capeluto), the literature list is truncated to its tail plus the top-8, and the sitting-group detail stops at group 6. I reason only from what is present.

## A. Birth records

Source counts here are Ancestry attachment counts, not date attestations. The PAGE fields carry no dates, and censuses and most manifests give ages only, so I discount "N sources" heavily and weigh record class instead.

| Person | Preferred | Rule | Competing reading kept | One discriminating record |
|---|---|---|---|---|
| Moise Capeluto | 8 Nov 1905 | Self-report-derived federal records (SSDI, alien case file) over an informant-derived death index. The two alien-file indexes are one record, not two. | 5 Nov 1905 (Florida Death Index). The obituary ran 6 Nov 1978, so "5 Nov" may be death-date contamination; this is a hypothesis. | The alien case file (A-file) at NARA Kansas City, which holds his own signed forms. |
| Louis Pizante | Unresolved, leaning 15 Jul 1899 | An exact day cannot come from the 1940 census it is attached to, so its real source is unknown. An exact date still implies some record once stated it. | abt 1901 (the value a 1940 census age would produce). "abt 1903" has 0 sources and is dropped. | His Social Security Applications and Claims entry (already attached at person level). |
| Rahamin Capeluto | 10 Aug 1884 | Earliest sworn self-report (Declaration of Intention) plus later independent classes (1940 alien registration, grave index). The draft card is one record entered twice. | 9 Sep 1885 (1942 draft card, also a signed self-report, so a real competitor). "abt 1887" is census age noise. | The 1940 Alien Registration form (AR-2) image: a second self-report two years before the draft card. |
| [person cca5f7ff] | 17 Jun 1926 | Civil birth registration index over a memorial index; two censuses can check the year by age. | 27 June 1928 (one Find a Grave entry). | The Buncombe County birth register entry behind the NC index (roll NCVR_B_C013_66002). |
| Zeb Capuano | 28 Dec 1893 | Sworn naturalization petition, with a death index attached to the same date, over a single WWI draft card. | 5 Jan 1891 (WWI draft card, a signed self-report and the earliest adult record). "abt 1895" has 0 sources. | The 1908 manifest (T715, page 142, line 17): the stated age separates 1891 from 1893. |
| Mose Capelluto | Unresolved | One source each, and day, month and year all differ. That is the signature of two different men merged, not a transcription variant. | 5 Ag 1913 (1939 Rhodes community archive, created in the birth jurisdiction, Italian month form) vs 11 Feb 1911 (Rio immigration card). | The Rio immigration card image, parents' names field, compared with the father named in the 1939 Rhodes record. |
| Big Leon Capeluto | 28 Jun 1902 | Preponderance across independent classes over decades (draft card, petitions, SSDI) against a memorial index. | 29 Jun 1902 (one sworn petition), the strongest competitor by quality. 24 June 1904 is the weakest. | The WWII draft card image (signed, full date), which settles both day and year. |
| Records 8 and 9 | Unresolved | Not present in the casebook. | n/a | n/a |

Three cross-record observations:

- **Correlated Find a Grave errors.** [cca5f7ff]'s and Big Leon's minority dates both come from Find a Grave, both spell out "June", and both are two years late. They share a 1940 census page, so one memorial contributor may explain both. Treat them as one correlated witness.
- **Unsupported metadata value.** Moise's `birth_year` of 1904 matches no BIRT event at all; it is a separate defect from the alternate-copying bug.
- **Cache picks the weaker value.** In 4 of 7 records the `gedcom_matches` cached year agrees with the weaker alternate, so the cache cannot arbitrate.

## B. Critique of phase 2

**Solid**
- **Within-exposure CORAL spread** (8 years across five prints of one negative, 27 years inside one sitting). This needs no dating judgment, so it is clean evidence that CORAL responds to crop, tone and paper.
- **NEWMAN over "PERMAN".** It is corroborated by an independent gold imprint from the same studio on item 02.
- **Inscription dates as bounds.** Item 09 (photo on or before 1 June 1924) is correctly framed.
- **Gemini document extraction is incomplete.** The Capouano declaration omission is a concrete, checkable miss.

**Weaker than stated**
- **"Production 640 re-finds 504/505."** This is the same detector re-finding its own detections, which is a determinism test, not recall. True recall is unmeasured.
- **Tiling adds faces.** About 6 clear faces in 1,342 is roughly 0.4%, judged by one unblinded reader. The sample excludes zero-face photos, where misses matter most, and oversamples crowded photos.
- **Detector README inconsistency.** It says the sheet shows 40 C detections at score >= 0.6, but only 17 exist at that score. Thresholds 0.6 and 0.8 were also chosen after the run.
- **87% large-face re-find.** It was dismissed as box geometry without investigation. A coordinate mismatch (rotation or pre-resize) could also affect stored crops, so it is a possible integrity bug.
- **CORAL "pulls toward the 1940s-50s".** The direction is plausible, but it rests on 7 groups from one collection that appear to have been chosen because CORAL was off. The adjudicator also saw the CORAL years (anchoring) and viewed each image once, downscaled. No error rate can be quoted.
- **Clothing windows.** Clothing gives an earliest date; older sitters wear dated styles, so windows may skew early.
- **Color heuristic.** Pixel colorfulness has no validation against hand labels. Toning, yellowing, hand tinting and scanner casts inflate it, and fading deflates it (Gemini itself called a faded color print black-and-white). The test is one-sided: it only catches too-early dates on color prints. The honest claim is "17-26% of color-flagged prints are probably too early, if the flag is precise".
- **CORAL uses color as a cue.** The 10-year median gap between color and mono prints suggests this, which makes the heuristic partly a test of the model's own shortcut.
- **Item 06 "doubtful".** A printed exchange-name phone number does not exclude the early 1950s. This is a lead, not a refutation.
- **Item 13.** It is labeled both "later annotation" and "near-contemporary"; the annotation time is simply unknown.
- **Items 11 and 12.** The typed caption likely derives from the border inscription, so they are one witness, not two.
- **"0 conflicts" in GEDCOM linkage.** This is true by construction when linking on identifier equality. Coverage by identity (36/113) hides that the three identities with 377 anchors have no identifier.

**Methodological errors**
1. **Single-reader gold.** The orchestrator read the 14 items while looking at Gemini's answer, which biases toward confirmation. Item-level exact agreement is about 8/14, too few for a rate.
2. **Selection on visible text.** Item 09 had empty `visible_text` yet a rich inscription, so false negatives across the archive are unmeasured.
3. **Circularity.** Gemini dates made with GEDCOM context cannot validate ages, birth years or chronology. Which of the 271 photos saw context must be flagged before any audit.
4. **Phase 1 carry-over.** One father/son pair drives 86-89% of large-gap errors, so the 30-year figure is essentially one pair.

## C. Literature versus prior research

I cannot verify the arXiv items from the casebook, and the worker left weights and licenses unchecked. Treat them as leads.

**Genuinely new and worth testing**
- **The shortcut probe (E3).** Phase 2 independently points at tone and color shortcuts.
- **Split-conformal intervals (E5).** This turns a biased point estimate into an honest range.
- **VLM OCR challengers with bootstrap CIs (E7).** This extends the prior TrOCR test; it is not new in kind.

**Already done or covered:** A1 is this session's detector probe. The claims ledger and studio-imprint clustering are prior ideas that phase 2 has now made feasible.

**Do not pursue**
- KP-RPE or any recognition swap, since it is new biometric matching and phase 1 rejected its cousins.
- OpenPAE personalized age and MobileAgeNet, which are face-attribute inference tied to identity.
- Subtracting apparent age from photo dates to infer birth years.
- Retraining CORAL on Gemini labels (circular).
- Production tiling (gain under 1%).
- External old-photo sets before their data links are verified.
- E2, unless restricted to photos Gemini dated without GEDCOM context, and then only as an audit.

**Ranked experiments (pre-registered)**
1. **Blind documented-date gold set.** At least 60 photos, two independent readers who do not see model output. Success: readers agree on year for at least 90%. The bias claim is confirmed only if signed CORAL error is positive before 1935 and negative after 1960, with bootstrap 95% CIs excluding zero.
2. **Shortcut probe on CORAL, run locally.** Use original, grayscale and sepia versions of 130 color and 130 mono prints; add Gemini only if the free tier allows. Shortcut confirmed if grayscale moves color prints at least 5 years earlier (paired test, p < 0.01). Rejected if the shift is under 2 years.
3. **Split-conformal intervals on the gold set, stratified by color.** Success: held-out coverage of 85-95% at nominal 90% and median width of 25 years or less. If wider than 30 years, the site shows CORAL as "unknown".
4. **OCR bake-off.** 30 backs and mounts, double-keyed, in three strata (typed, ink, embossed). Success: best offline model has CER of 0.15 or less on typed and 0.30 or less on ink, date fields exact in at least 80%, and a CI upper bound below Gemini's CER. If embossed name accuracy is under 50%, route embossed items to humans.
5. **Box-geometry and zero-face audit.** Success: a cause is found that lifts large-face re-find to 99% or more. Tiling is adopted only if a 30-photo owner audit of zero-face photos finds at least 1 usable face per 20 photos with 20% or fewer non-faces; otherwise close the detection line.
6. **Studio active-year bounds.** Use verified imprints only (Newman, Gus, H. Tarr, Ferrara, Village Photographers). Success: at least 5 studios have cited active ranges, at least 80% of their photos get a bound under 25 years, and no bound contradicts an inscription.

## D. Architecture

Use one append-only `claims` table plus a derived `resolved` view. Nothing writes back to the GEDCOM or other canonical records.

**Fields**
- `claim_id`, `subject_type` (photo, person, document), `subject_id`, `attribute` (date_taken, birth_date, death_date, place)
- `earliest`, `latest`, `bound_type` (exact, on_or_before, on_or_after, window), `verbatim` (for example "Rodi. 24-12-38")
- `provenance_class`, `citation` (repository, collection, page, image or crop path)
- `extractor` (owner, second reader, Gemini version, CORAL version), `verified_by`
- `inputs_seen` (pixels, back text, gedcom_context), `derived_from` (claim ids), `known_bias`
- `exposure_group_id`, `status` (active, disputed, superseded)

**Provenance classes**
- **D1 documented, on the object or original image:** inscriptions, stamps, sworn or civil records read by a human.
- **D2 documented, derived:** indexes, compiled captions, memorial indexes, GEDCOM events without a viewed image, annotations of unknown date.
- **D3 physical bound:** studio active years, print process, adjudicated clothing windows.
- **E1 model estimate from pixels only:** CORAL, Gemini without context.
- **E2 model estimate with context:** Gemini with GEDCOM.
- **U unknown:** stored explicitly.

**Precedence**
- D1 > D2 > D3 > E1 > E2.
- Documented intervals intersect; estimates never narrow them and display only when no D claim exists.
- Conflicts inside a class are never auto-resolved. They show as disputed until a human resolution claim cites its rule.
- `birth_year` and `birth_date_full` become projections of the resolved view. This removes the nine contradictions without touching the source tree.

**Circularity guard**
- The chronology checker reads D1-D3 only.
- It rejects any claim whose `derived_from` ancestry or `inputs_seen` includes the fact under test.
- E2 never enters a check.
- Estimates are pooled per exposure group, and a documented date on one copy propagates to its siblings as D2.

## E. Visitor value

1. **"How we know" badge and evidence drawer.** Each photo shows documented, estimated or unknown, with the inscription crop, transcription and citation. Acceptance: every photo page shows exactly one state, no estimate appears without a range and the word "estimate", and 4 of 5 test visitors correctly say whether a given date is documented.
2. **Dedications trail.** Transcribed and translated inscriptions placed on a map and timeline (Buenos Aires 1924, Rodi 1938, Lago Albano 1946), built from documented claims only. Acceptance: every item is D1 or D2 with a double-read transcription, signers are labeled as signers and never as sitters, the owner approves the deportation-related captions, and illegible parts (the final digit of "Agosto 192?") appear as open questions that visitors can answer.
3. **Same-sitting stacks and studio pages.** Duplicate prints collapse into one occasion with one date window, and photos are browsable by verified studio. Acceptance: all 7 adjudicated groups render as single stacks, studio pages exist only for human-verified imprints (the unverified "Chait" is excluded), and each page shows the mount crop and cited active years.