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

**Residual privacy items handled after the check:** ledger ordinals removed (phase-3 correction: the sorted
rows were still joinable, 4 of 38 unique on their retained fields; the rows are now removed and only
aggregate counts remain; earlier commits still hold the fuller versions); the death-date wording removed; the phase-1 UX receipt now uses route patterns.
Earlier commits on this branch still contain the earlier versions; history was not rewritten.

Also noted: the structural route test can pass on the resolver's definition alone (weak test); the
browser check's photo-rendered and no-match conditions are coarse.

## 4. Phase-3 verification (Codex `gpt-6.2-sol` high, read-only, on `ebfce0b0`): REJECT, then repairs

Verdict on `ebfce0b0`: REJECT (each item PARTLY). Full report kept outside the repo; the rows below
quote its findings. "Old-bad" = the new tests run against the previous commit's code extracted to scratch.

| Item | Verifier finding | Repair | Old-bad / new-good |
|---|---|---|---|
| Alias collision | Fixed on all four grid/timeline surfaces; but a registry-load failure left a partial alias map and reopened the leak; photo and event detail pages unscoped | `_cache_registry_rows` returns None (deny) when the alias build failed or the registry is unavailable; one check on photo page, modal and download (both route modules); event detail shows only this archive's participants and photos, 404 otherwise | 16 new tests fail on `e19b8ad1`, all pass on `c2309fc9` (controls render). Not covered by this round: read-only `/api/photo/...` endpoints, the `/events` list, navigation arrows (see section 5) |
| Timeline person filter, life events | (audit items 6-7) | Person and events scoped; fragment builds the same decades (`e19b8ad1`) | 5 of 6 fail on `ebfce0b0` |
| Dates | `2013.11.09` and tab-separated timestamps became a capture year; `before the 1930s` read as the 1930s; decade estimates dropped a supplied range; malformed estimate could raise; decade midpoints could become training `true_age` | Broader clock formats; qualifiers before decades; supplied ranges kept; malformed labels ignored; `age_year` (documented range of at most 4 years, or a best-year estimate) for age badges and the ground-truth writer | 10 new tests fail on `e19b8ad1` |
| EXIF tag round trip | Kept at ingest, not in Postgres | Not fixed: the Postgres photo schema carries no date metadata at all; DATE-META-POSTGRES-001 (schema decision) | n/a |
| Browser timestamp check | `--only-timestamp` without arguments reported success with zero runs; negative control too broad | All three timestamp arguments required; empty run list is a failure; negative checks the "Date:" row and capture-date elements only | 3 new tests fail on `e19b8ad1` |
| Model-role gate | Near-miss role passed; hook exited 1 (fail open) in a read-only sandbox; payload in process arguments | Exact role line; stdin only, no temp files; a failing checker inside the script blocks (exit 2). The launcher itself could still fail open (section 5) | 5 of 13 new tests fail on the old hook |
| Claims | Withdrawn miss rate, systematic-bias wording, live-behaviour wording, "rejected" on an interval reaching 0, five vs six call sites, joinable ledger rows | Reworded in place; ledger rows removed (aggregates only) | n/a |

## 5. Second verification (Codex, on `c2309fc9`): REJECT, then repairs (round 3)

Resolved by the verifier: registry-load failure, timeline person filter, supplied ranges, the CLI
vacuity. Repairs below for its other findings; "old-bad" = these tests against `c2309fc9`
(22 fail there, all pass on the next commit).

| Finding | Repair |
|---|---|
| New: cache readable before its alias map (race) | Build-in-progress flag; scoped checks deny while it is set or the alias map is absent |
| New regression: a just-created event (no participants) returned 404 to the admin | Admin setup path: an event with no participants stays reachable for admins; events with participants follow the archive rule |
| New regression: prev/next arrows chose neighbours from unscoped lists | One visibility predicate per request filters person, collection and explicitly passed neighbours |
| `/events` list showed every archive's events; participant query unpaginated | Shared `filter_events_for_request` with a paginated participant reader for the list and the timeline |
| `11/09/2013`, `20131109`, `2013-11-09 151641` became documented 2013 | Untagged digits-only values whose first year is 1990 or later are unverified |
| `before the 1930's` with a curly apostrophe | Apostrophes normalized |
| Decade string in `best_year_estimate`, 100-year ranges fed training labels | Estimates feed ages only with a plain four-digit best year and a range of at most 10 years |
| Renderer could raise on malformed ranges | Ranges validated before rendering |
| Role line could be a quoted example or one of several | Exactly one declaration, and it must be the first non-blank line |
| Launcher could exit non-blocking if the script cannot open | The configured command itself converts any failure to exit 2 (tested at the entry point) |
| Negative browser control searched the whole page | Only capture-date fields (metadata Date row, date badges, overlay date, AI date estimate) |

Still open (stated, not fixed): read-only `/api/photo/...` endpoints (PHOTO-API-SCOPE-001); public image
URLs are unauthenticated by design (ASSET-ACCESS-POLICY-001); identity membership is derived from
alias-expanded photo IDs, so an identity seen only in an ambiguous duplicate counts in both archives
(IDENTITY-SCOPE-COLLISION-001); Postgres date round trip (DATE-META-POSTGRES-001); no rendered browser
run of the round-3 negative control yet.


## 6. Third verification (Codex, on `e1fae4e1`): REJECT, then repairs (round 4)

Resolved by the verifier: the launcher, curly apostrophes, and the earlier registry, person-filter,
range and CLI items. Old-bad for this round: 15 new tests fail on `e1fae4e1` and pass on the next
commit. The admin `seq=1` arrow test passes on both (the verifier's probe used a person context the
fixture does not build), so it is a control, not evidence; the fix passes the predicate through.

| Finding | Repair |
|---|---|
| New: a failed cache build left the flag set (scoped photos denied until restart) | `_build_caches` discards a failed build so the next request retries; the authorization map reads one snapshot of both maps |
| New: admin exception opened another archive's photo-linked event; a failed lookup looked empty | Setup path only for an event with no participants and no photos, confirmed by a successful complete read |
| `seq=1` admin path dropped the navigation filter | Predicate passed through |
| Photo-only events hidden; short server pages; unstable pagination; filter form lost the archive | One ownership rule (participant in the archive or a photo it may show) for list, detail and timeline; paginated reads ordered by event and checked against the server count; form keeps the prefix |
| `2013-11-09T151641Z`, `09/11/2013 03:16 PM`; `1999-2001` lost its range | Explicit clock detection; untagged year ranges stay documented ranges |
| Malformed supplied ranges still fed training; `"1920-1930"` read as `[1, 9]`; infinite bounds raised | One strict `parse_range` (exactly two finite numbers) shared by the resolver and the renderer; malformed supplied ranges give no training age |
| Indented first line passed as a declaration | The declaration must be the first non-blank line at column 0 |
| Negative control missed the AI range; year-first assumption | Whole AI date field selected; expected year extracted and validated |

Release blockers per the verifier (not fixed tonight): public read-only `/api/photo/...` GET endpoints
(PHOTO-API-SCOPE-001) and alias-derived identity membership (IDENTITY-SCOPE-COLLISION-001); the Postgres
date round trip blocks shipping production date persistence as working; no rendered browser run of the
negative control on the exact candidate yet. Public-by-link images remain a policy item.

## 7. Fourth verification (Codex, on `fb4d0b79`): REJECT, then a final bounded round (round 5)

Resolved by the verifier: prev/next including admin `seq=1` (its old/new probe with a person context
showed the foreign neighbour on the old commit and the next Rhodes photo on this one), the launcher,
renderer ranges and apostrophes. Old-bad: 14 new tests fail on `fb4d0b79` and pass here.

| Finding | Repair |
|---|---|
| A failed build could erase a concurrent successful retry | The re-entrant build lock is held across the build and its failure reset; leftover failed state is rebuilt |
| Admin setup granted on an incomplete read (short page, no count) | Setup access requires both link tables read completely with the server's row count |
| Paging ties; a photo-link read failure hid participant-owned events | Order by event and member; ownership established by whichever complete read succeeded |
| Event created from the Fox archive got a Rhodes link | The creation form posts within the archive |
| `2013-1109` became documented (regression); `151641 UTC` reached training | A digital-era untagged value is documented only as a valid year range or a person-entered approximate form |
| Fractional bounds truncated to a 10-year span | Range bounds must be whole years |
| Form feed before a role line passed | Control characters in a dispatch prompt block it |
| Expected timestamp parsing; refreshed AI markup unselectable | ISO `YYYY-MM-DD` required; both AI date renders carry the test id |

Residual (stated, not fixed): authorization uses one per-request snapshot, so a cache invalidation
racing a request can use the previous generation; single-event detail reads are not paginated beyond
the API row cap. Release remains on hold; see PHASE3_STATUS.md section 4.
