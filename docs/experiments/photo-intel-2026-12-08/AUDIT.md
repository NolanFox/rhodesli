# Independent acceptance pass and targeted repair (2026-12-08)

Auditor: Codex `gpt-6.2-sol`, reasoning effort high, `read-only` sandbox, service tier default
(included ChatGPT plan; no paid API). It did not write any of the code. Brief: adversarial review of
`git diff origin/main...HEAD` for leakage, statistics, claims vs evidence, chronology semantics,
safety and public identifiers. It ran the new tests (34 passed) but had no access to the data.

**Verdict on the first submission: REJECT** (6 FAIL, 2 CONCERN, 1 PASS).

| # | Finding (auditor) | Severity | Repair (one targeted pass) | Status |
|---|---|---|---|---|
| 1 | Holdout leakage: withholding was per face, so a mis-dated copy of a near-age sitting could stay in the gallery; strict k-reciprocal graph kept the query's exposure mates and the mates of withheld photos; "no bridges" overstated | P1 | `age_gap_holdout_exclusions` now decides per exposure/sitting group; `withheld_exposure_rows` removes every row of withheld groups and the query's mates from the graph and from all three conditions' galleries; renamed "withheld-exposure-free graph" | Fixed; holdout numbers re-measured (>=20y fell 89.4% to 84.6%) |
| 2 | Exposure map built from anchors only, no exact-file duplicate sets; crop cache lacked row IDs; controls not labelled | P1 | One shared `snapshot_groups` (all 3,285 faces, SHA-256 duplicate sets) used by every runner; cache stores `face_ids` and runners refuse a misaligned cache; controls carry an explicit note | Fixed |
| 3 | Chronology: unsourced years could make "strong"; unknown roles outranked review; `AFT 1900` treated as a 1900 death; disputed years used the first claim; model-inferred portraits suppressed flags; injection counted "explained" | P1 | `DateClaim` keeps qualifier bounds (about/before/after/between); conflicts compare latest death with earliest birth; disputed claims become a range; "strong" needs human labels, human-verified in-scene roles and sourced dates, else "review" with listed reasons; portraits label flags "explained" instead of suppressing them; injection reported by severity | Fixed; 7 new and 2 updated tests |
| 4 | Crawler accepted remote bases and third-party traffic and followed redirects; outputs could overwrite inputs or canonical files | P1 | Loopback-only unless `--allow-remote`; same-origin request interception; no redirects in link checks; `safe_paths.assert_safe_output` in every runner and the cache/challenger CLIs | Fixed |
| 5 | Claims exceeded measurements (flip-TTA and AdaFace gains with zero-inclusive CIs; mixed comparators in AD-255; shortlist control conflated; kinship breakdown not reproducible; UX search finding over-read) | P1 | RESULTS, AD-255 and ROADMAP rewritten: zero-inclusive CIs labelled inconclusive, each comparator named, confusion share now computed by the runner, UX search stated as unverified | Fixed |
| 6 | Shadow suggestions could show a distant third card; "inbox" population wrong | P2 | At most two cards; INBOX-state membership; reports correct matches kept when weak is collapsed | Fixed; re-measured |
| 7 | AUC mishandled ties; DIR definition | P2 | Tie-averaged ranks (`scipy.stats.rankdata`); DIR described as a fraction of all known queries with achieved FPIR | Fixed |
| 8 | Chronology collapse non-deterministic; face-age flags not collapsed | P2 | Deterministic ordering; face-age flags collapse per exposure | Fixed |
| 9 | Public identifiers: collection slug with a full name in the UX receipt; unsalted anonymizer | P2 | Slug redacted (history rewritten before first push); anonymizer salted per run (`RHODESLI_ANON_SALT` or random, never written) | Fixed |
| 10 | Requested tests | PASS | 34 then; 46 after repair (plus the existing 757-test ML suite) | |

A second audit round was not run (the brief allowed one pass plus one targeted repair). Repairs are
covered by tests and every affected experiment was re-run on the repaired code; residual risk is
that a reviewer would find further issues in the repaired code itself.
