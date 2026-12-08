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

## 2. Verification of the repairs

See the second Codex pass appended below this section when it completes; the coordinator does not
mark a P1 closed on its own judgment.
