# Phase 2 independent audit and targeted repair (2026-12-08)

Auditor: Codex `gpt-6.2-sol`, reasoning effort high, read-only sandbox, included plan (no paid API).
It wrote only the timeline-route hunk that it then audited along with everything else. Scope:
`git diff bbcb9ff8..5bffb3b3`. **Verdict on the submission: REJECT** (4 P1, 15 P2, 2 P3). One
targeted repair followed (commit after 5bffb3b3); a second Codex pass checks whether each repair
resolves its finding (section 2).

## 1. Findings and repairs

| # | Sev | Finding (short) | Repair | Status |
|---|---|---|---|---|
| 1 | P1 | Rhodes timeline emitted a bare `/api/timeline/more` sentinel; the middleware skips bare `/api/` paths, so the fragment ran unscoped and could return the other archive's photos | Shared resolver `_resolve_community_photo_scope` resolves the default community for root and bare-API requests; the sentinel always carries `/c/{slug}`; tests for the bare endpoint and the emitted sentinel | Fixed |
| 2 | P1 | Fail-open when the default community row is missing or the client fails to initialize | The resolver fails closed whenever a database is configured (`SUPABASE_URL` or fixture) or a client exists but the community or its scope is unavailable; tests for missing default community (timeline, bare fragment, collections) | Fixed for collections, timeline and lazy endpoint; the pre-existing `/photos` guard is unchanged |
| 3 | P1 | Authorization through filename-hash aliases could let a same-named photo cross archives; collection fallback dropped registry keys | Collections and timeline authorize by durable registry ID only (no alias widening); the JSON fallback keeps the registry key; duplicate-basename test | Fixed |
| 4 | P1 | A birth dispute named a possibly living person (born 1926 or 1928, no cited death); receipts paired names with stable IDs; detector CLI had a personal path default | Name replaced by identity ID in findings and the verbatim synthesis; receipts stripped of titles and quoted transcriptions; document ledger uses hashed photo refs; repo-relative default | Fixed |
| 5 | P2 | Collections enumerate `photo_index.json` even in Postgres mode | Not changed (pre-existing loader gap) | Deferred: COLLECTIONS-POSTGRES-001 |
| 6 | P2 | Timeline person metadata and life events not community-scoped; fragment offset can skip a decade | Not changed | Deferred: TIMELINE-SCOPE-REST-001 |
| 7 | P2 | Person filter compares face lookup IDs with cache IDs | Not changed | Deferred: TIMELINE-SCOPE-REST-001 |
| 8 | P2 | Batching edge cases | Only rows with an image count; fragments only for htmx requests; pages clamp; tests | Fixed except deferring collection-wide counts on fragment requests |
| 9 | P2 | Date heuristic edge cases; human-corrected labels called estimates | Human-corrected labels are documented; date-only legacy values and EXIF tag retention stated as limits | Partly fixed |
| 10 | P2 | New provenance fields not round-tripped in Postgres; timeline bypasses the resolver; six call sites, not five | Claims limited to JSON mode and unit tests; count corrected | Documented |
| 11 | P2 | Fixture could activate on Railway; app save paths still write JSON | Refuses on any `RAILWAY_*` variable; docstring requires a copied `DATA_DIR`; test | Fixed |
| 12 | P2 | Fixture semantics differ from PostgREST | `neq` excludes NULLs, `like` is case-sensitive; remaining subset documented | Partly fixed |
| 13 | P2 | `record:` with an empty citation counted as documentary; xref-bearing metadata counted as GEDCOM | Empty or trivial citations are "missing"; structured source types deferred | Partly fixed |
| 14 | P2 | `FROM ... TO`, dual years, unsourced-exact eclipsing sourced | First two parse as ranges (tests); the third deferred | Partly fixed |
| 15 | P3 | Search contract changed (any order, all words) | Documented; order and case test | Documented |
| 16 | P2 | Browser check passed vacuously on the timestamp step; counts not sets; exit 0 on failure | Step removed with reason (covered by unit test); person ID sets compared; nonzero exit on failure | Fixed |
| 17 | P2 | Baselines and metric definitions unclear | Baseline receipts labelled; visible vs DOM targets; spelling coverage stated | Fixed |
| 18 | P2 | Color claims are threshold crossings; split not reproducible; exposure vs sitting; detection cause unsupported | Wording corrected; script emits the print/slide split; 8 years within one exposure vs 27 within a sitting; follow-up geometry audit found duplicate stored entries, not a coordinate bug | Fixed |
| 19 | P2 | Historical qualifiers; no ledger for document totals | Qualifications added; names-free `receipts/phase2/document_ledger.json` | Fixed |
| 20 | P2 | Builder and browser output paths | Builder refuses canonical or non-empty output directories; interaction check compares parsed origins | Partly fixed |
| 21 | P3 | Dead parsers, always-true assertion | Removed | Fixed |

## 2. Verification of the repairs (Codex, second pass on 0048d292): REJECT for release

| # | Verifier status | What it found | Round-2 repair (next commit) |
|---|---|---|---|
| 1 | Resolved | Sentinel carries `/c/rhodes`; bare endpoint scoped | Test now also requires the Rhodes result, not just absence |
| 2 | Partly | Root `/photos` still unscoped when the default row is missing; a cold client failure gives 500 on `/timeline` | `/photos` and its bare `/api/photos/more` now use the same resolver (this also closes a pre-existing production leak: the root photo grid's later pages came from an unscoped bare endpoint); a 500 during a database outage is pre-existing behaviour of every page and does not leak data (left as is) |
| 3 | Partly | The resolver still received alias-expanded membership from `_get_community_photo_ids` | New `_get_community_registry_photo_ids` returns raw membership (cached only alongside the same membership result); test proves the hash alias is excluded. Note: storage serves photos by basename from one flat folder, so two different photos cannot share a basename there |
| 4 | Partly | ID prefix + exact dates joinable via tracked data; ledger hashes joinable; UX receipts kept person URLs; history keeps the name | Row and mention withheld entirely; ledger has no photo references; receipts use `/person/<id>`, `/photo/<id>`. The archive's own tracked data already records a death for this person, so the facts were already public; pushed history was not rewritten |
| 8 | Partly | `HX-Request: false` still got a fragment; header counted path-less rows | Fragment only when the header equals `true`; header counts renderable photos |
| 11 | Partly | Copied `DATA_DIR` only in prose | Unchanged; documented as an operator rule |
| 12-15 | Docs needed one correction | Fixture docstring overstated NULL parity | Docstring now lists loose `eq`, NULL-excluding `neq`, substring `like` |
| 16 | Partly | Search could pass if the query was ignored; photo step accepted any page | Checks the query reached the URL, a no-match control returns fewer people, and the photo image actually rendered |
| 17 | Partly | Scoped "before" values not in a receipt | Labelled as phase-1 observations, not receipts |
| 18 | Partly | Pre-1950 metric not emitted; dedup evidence missing | Script emits print/slide split (both thresholds derivable from rows); `receipts/phase2/detection_box_audit.json` added (264 duplicate pairs = 176 extra copies in 15 photos; best-IoU median 1.0) |
| 19 | Partly | "26" left in one place; agreement is not independence | Count reconciled to 24; "agreement only" wording |
| 20 | Docs partly accurate | `--overwrite` blocked by the builder's own output | Canonical guard limited to files the builder never writes; test rebuilds its own output |
| 21 | Resolved | | |
| New | Regression | Timeline collection dropdown shrank with active filters | Options come from archive membership, independent of filters |
| New | Regression | Confirming an unchanged estimate made it an exact "documented" year | Reverted: a person-confirmed estimate stays an estimate with its range, labelled "reviewed by a person" |

## 3. Final narrow check (Codex, third pass on 6e5e8649): REJECT, one P1 edge remains

Resolved: root `/photos` and bare `/api/photos/more` fail closed; batching; the timeline dropdown and
confirmed-estimate regressions. Confirmed from code: the bare `/api/photos/more` leak exists at
`bbcb9ff8` and on `origin/main` today (fixed on this branch).

**Still open (blocks release):** P1-3 edge case. If the SAME image file is registered in two archives
under different IDs (an inbox ID in one, its filename hash as the registry ID in the other), `/photos`,
its lazy endpoint and the timeline can still admit it through the reverse alias and show the other row's
metadata. Collections are fixed. Mitigation in practice: photos are stored by basename in one flat
folder, so the two rows point to one file, and the snapshot has no duplicate basenames. A proper fix
authorizes each photo-cache entry through all registry rows that map to it (refactor of the photo-grid
ID handling), with a collision test on all four surfaces.

**Residual privacy items handled after the check:** ledger ordinals removed (rows sorted, not joinable to
the earlier version); the death-date wording removed; the phase-1 UX receipt now uses route patterns.
Earlier commits on this branch still contain the earlier versions; history was not rewritten.

Also noted: the structural route test can pass on the resolver's definition alone (weak test); the
browser check's photo-rendered and no-match conditions are coarse.
