# Rhodesli: Project Backlog

**Version**: 52.0 — March 30, 2026
**Status**: ~3977 tests passing, v0.99.56, 972 photos, 3757 identities (1765 non-merged), ~164 confirmed
**Live**: https://rhodesli.nolanandrewfox.com

---

## Current State Summary

Rhodesli is an ML-powered family photo archive for the Rhodes/Capeluto Jewish heritage community. It uses InsightFace/AdaFace PFE with Euclidean distance metrics, FastHTML for the web layer, Supabase/Postgres for auth and structured data, Railway for hosting, and Cloudflare R2 for photo storage. Admin: NolanFox@gmail.com (sole admin). 95 sessions have delivered deployment, auth, core UX, ML pipeline, stabilization, share-ready polish, ML validation, sync infrastructure, family tree, social graph, map, timeline, compare tool, sharing design system, feature audit polish, match page polish, year estimation tool, community bug fixes, estimate page overhaul, Postgres migration, observability (Sentry/PostHog/Resend), GEDCOM integration, auto-clustering, and ~4283 tests across 299 photos, 894 identities (69 confirmed). Community sharing live on Jews of Rhodes Facebook group (~2,000 members).

---

## ★ Research Desk Program (2026-07-13 pivot — Session 170 replan)
The active program. Full plan + kill list: `docs/strategy/2026-07-reengagement/RESEARCH_DESK_PLAN.md`.
- **RESEARCH-DESK-001** (P0, NEXT): Session 171 — first hand-built Morning Mystery (Belle Isle) +
  case/run contract + Riders R1 (tree-leak data bug), R2 (ML_SERVICE_TOKEN rotation). Prompt:
  `docs/prompts/session-171-prompt.md`.
- **RESEARCH-DESK-FB-172** (P0, interactive): FB capture v2 — the PRIMARY supply line. One-pass
  extractor (Lessons 192-196 fixes), live run with Nolan browsing 5-10 posts, full comments +
  commenter names → Rhodes corpus via `/admin/rhodes-inbox`. ≤5 min/post target.
- **RESEARCH-DESK-SEQ** (P1): W1-S3…W2-S10 per plan — evidence-packet assembler, frozen candidate
  slate, investigator runs, sealed-verdict review page, checkpoint/resume runner, first unattended
  run, supply pilot.
- **COMPARE-EPHEMERAL** (P3, deprioritized per owner directive 2026-07-13): ephemeral anonymous
  compare + batch-reject of the 51 pending entries. Was GROWTH_ROADMAP A1/A5. Consent-class item —
  do not schedule without owner ask.
- **DEPRIORITIZED by the pivot** (do not schedule without a new decision): WORKSPACE-002..006,
  Growth Phases B/C/D beyond riders, FB DOM extraction sophistication, PRD-038 Phase 5
  as-specified (labels reuse in Retrieval 2.0), pgvector, frontend framework migration.

## Photo-intel campaign follow-ups (2026-12-08; docs/experiments/photo-intel-2026-12-08/)
- [x] **PHOTO-DATE-SCAN-001** (phase 2, review branch): scan/EXIF timestamps no longer become photo years at the five call sites; documented dates beat estimates; ingest stores `exif_datetime`; photo page labels file timestamps (AD-256). Finding: production's Postgres photo loader never reads `date_taken`, so the live site was not showing scan years. Remaining: **PHOTO-META-ROUNDTRIP-001** below.
- [x] **UX-ENV-001** (phase 2): credential-free local environment (`app/fixture_supabase.py`, `scripts/build_local_fixture.py`) running the production Postgres code path for both archives; `scripts/ux_interaction_check.py` drives real clicks on iPhone 13 emulation and desktop.
- [ ] **PHOTO-META-ROUNDTRIP-001 (P1, verify first):** `PhotoRegistry.load_from_postgres` selects no metadata columns, so person-entered date, caption and back transcription are not read back after a restart in Postgres mode. Check the live `photos` schema (read-only) before fixing.
- [ ] **PHOTO-THUMBS-001 (P1, visitor performance):** grids display full scans (1,800-3,800 px, several MB) as thumbnails; serve resized thumbnails.
- [ ] **FOX-TIMELINE-EMPTY-001 (P2):** after community scoping the Fox timeline has no photos (no Fox photo has a date estimate); depends on the documented-date claims layer (AD-256), not on CORAL (probable early bias).
- [ ] **TIMELINE-CONTEXT-SCOPE-001 (P3, owner design call):** Rhodes historical context events show on the Fox timeline.
- [ ] **MOBILE-NAV-PREFIX-001 (P3):** mobile menu "Compare"/"Estimate" link to root tools without the archive prefix.
- [ ] **DATE-CLAIMS-001 (P1, next phase):** append-only claims table with provenance classes D1/D2/D3/E1/E2/U and the "How we know" badge (AD-256; ROADMAP_NEXT section D).
- [ ] **DOC-BIRTH-LINKS-001 (owner):** 36 photographed documents (24 Belgian Congo directory entries on 22 photos, 13 US Declarations of Intention, 1 gravestone) state birth dates; only 2 are tied to a confirmed person. Deterministic proposals exist (11 exact date agreements with the tree, 15 probable, 3 conflicts; `receipts/phase2/document_ledger.json`, named version kept local); owner confirms.
- [ ] **DUP-FACE-ENTRIES-001 (P2):** `embeddings.npy` holds 176 exact duplicate face entries in 15 photos (mostly three copies each); check whether face counts, crops or clustering double-count them. (The large-face "re-find 87%" was this artifact; no coordinate bug.)
- [ ] **COLLECTIONS-POSTGRES-001 (P2, audit):** collections enumerate `photo_index.json` even in Postgres mode (`PhotoRegistry` has no `list_photos`); a stale or missing snapshot gives stale or empty collections.
- [ ] **TIMELINE-SCOPE-REST-001 (P2, audit):** timeline person-name metadata and life events are not community-scoped; person filter compares face lookup IDs with cache IDs.
- [ ] **ML-LINK-BIRTHS-001:** link GEDCOM birth years to confirmed identities (31 of 92 anchored identities have one locally); prerequisite for the generation-aware prior (AD-255).
- [ ] **ML-BANDS-001 (owner decision):** banded shadow suggestions + runner-up on close calls (AD-255).
- [ ] **CHRONO-REVIEW-001:** surface `rhodesli_ml/chronology.py` flags in an admin review list. The 9 "self-contradictory" birth years are competing BIRT events copied from the tree; evidence-weighted preferences and discriminating records are in PHASE2_HISTORICAL_FINDINGS section 4 (owner resolves; nothing changed).

## Session 164 Follow-ups (PRD-064 GEDCOM redesign)
- **SESSION-164-VERIFY** (P1, user-gated): after the Pro upgrade lifts the 402 restriction, confirm REST 200 + `/health supabase: ok`, then browser-verify landing, People, a person page, the **relationships/family page** (GEDCOM-backed), GEDCOM admin version list, 404. Re-run a real GEDCOM upload via the admin route to exercise the v10 atomic import + "what's new" diff_summary end-to-end. Screenshots → docs/screenshots/session-164/.
- **TEST-DEBT-130** (P3): `tests/test_supabase_data.py::TestMigrationIdempotency::test_upsert_is_idempotent` + `TestSaveRegistryDualWrite::test_save_registry_calls_supabase_sync` assert behavior of `identity_overrides`, removed in Session 130. Pre-existing stale tests (last edited Session 114). Update or remove.
- **GEDCOM-SOURCES-MEDIA** (P3): sources/media_objects have no canonical current-state DB table (preserved losslessly in R2 snapshot + raw.ged.gz). If in-DB current-state is later wanted, add additive tables + importer upserts.
- **R2-HISTORY-GC** (P3): a rolled-back atomic import leaves content-addressed orphan artifacts in R2 (harmless, dedup-reusable). Add a periodic GC that deletes artifact prefixes with no matching `applied` `gedcom_versions` row.

## Session 167 Follow-ups (multi-track autonomous sprint)
- **DETROIT-CANDIDATE-FORCE-167** (P1, ✅ RESOLVED in shadow harness): photo 02068 now **PASSES** (Detroit · high · CORRECT under both candidate + candidate_with_prior; was Brooklyn since Session 154). Candidate-force injects every GEDCOM place at its true `year_distance` so Detroit lands at d=0; the genuine Brooklyn/Detroit residence tie is then resolved by the Belle Isle Conservatory visual (Rule 3). Fresh-context fixture (`tests/fixtures/session167_gedcom_context.json`, drops the Session-156-detached Harry) is complementary. Bounded eval $0.19, 39 tests, Codex P0/P1 none. Commits `5a49bfca`/`e967fa57`/`5ea3f189`/`f6011f70` (merged to main). Eval: `docs/feedback/session-167-detroit-eval.md`. NOTE: this is in the SHADOW eval harness (`scripts/session153_shadow_eval.py`) — see DETROIT-PROMOTE-167 to ship it.
- **DETROIT-PROMOTE-167** (P1, OPEN — the production ship): promote the candidate-force step (deterministic GEDCOM-place injection at true year_distance) from the shadow harness into the production prompt builder `rhodesli_ml/gemini_extraction.py`, so live `/tools/estimate` + platform reanalysis benefit. Re-validate on 02068 + 01659 + the Detroit regression set; then a one-photo real-pipeline check (Lesson 208) before declaring done. Path B (multi-frame) stays optional for genuinely visual-only frames. Source: Session 167 Detroit breakthrough.
- **DETROIT-GUARD-VALIDATE-167** (P1): the toothy sycophancy guard is prompt-only — `evaluate_result` doesn't verify the cited GEDCOM event exists. Add structured `prior_decision`/`confirming_event`/`year_distance`/`round_2_5_winner` fields + mechanical validation (exact citation substring in supplied GEDCOM context, numeric year_distance, winner consistency) + `primary_correct`/`detroit_gate_pass` grading + word-boundary alias matching. Source: Track D audit P1+P2.
- **DETROIT-PROVENANCE-167** (P2): `scripts/session153_shadow_eval.py` defaults `experiment_id` to `session154_...` and the Detroit output overwrites the session-154 json. Derive defaults from a required session label + timestamped filename + refuse overwrite without `--overwrite`. Source: Track D audit P1.
- **NL-QUERY-REDOS-167** (P2, PRE-EXISTING): `rhodesli_ml/nl_query.py` catastrophically backtracks (>120 s timeout in `re`) on very-long input — `test_nl_query::test_very_long_input` fails. NOT introduced by 167 (byte-identical to origin/main); latent because CI runs only the app suite, not `rhodesli_ml/tests/`. `/tools/search` is semi-public → mild DoS vector. Fix the regex (bound quantifiers / input length cap) + add the ML suite to CI. Source: Session 167 merge gate.
- **TRACK-E-COMMIT-167** (P1): Track E's tested RHODES-WIKI-004 work (dossier auto-update + Menasche wiki page + FB-pipeline fixes, 249 tests) is committed-pending on branch `session-167/rhodes-wiki-004` in `/Users/nolanfox/rhodes-wiki` — the rhodesli commit-hook (M12) blocks committing a sibling repo from this session. Open a dedicated rhodes-wiki session to review + commit + finish (the wiki `index.md`/`log.md` updates). Source: meta-lessons M12.
- **HARNESS-CROSS-REPO-GUARDS-167** (P2): two inconsistent cross-repo guards. (a) M8 — the `.claude/settings.json` `deny` on `Write(/Users/nolanfox/rhodes-wiki/**)` does NOT enforce under `defaultMode: bypassPermissions` (an accidental rhodesli process could corrupt rhodes-wiki); consider a hook that hard-blocks writes outside the repo root. (b) M12/M13 — the PreToolUse commit-hook greps the literal phrase "git commit" anywhere in a command, so it breaks sibling-repo commits AND trips on doc prose; parse the actual git subcommand + no-op when `$REPO` != rhodesli root. Source: meta-lessons M8/M12/M13.
- **SELF-SERVICE-ARCHIVE-ENABLE-167** (P2): Track C shipped the "Create Your Archive" flow OFF behind `SELF_SERVICE_ARCHIVE_ENABLED`. D1 decided (any logged-in user, 3/user cap). To launch: set the flag true, add a nav CTA to `/create-archive`, and schedule per-community permission enforcement (WORKSPACE-006) so a new owner can triage their own archive. Source: `docs/feedback/session-167-track-c-decisions.md`.

## Session 166 Follow-ups (multi-model photo estimate + bug fixes)
- **ESTIMATE-BACKFILL-166** (P2, ✅ CLOSED-AS-NO-OP Session 168 — confirmed a near-no-op by the Session 167 Track A survey, commit `2b7aacae`: only 2 photos fell in the dead-loader window, both Fader with no GEDCOM context, so re-running changes nothing): the GEDCOM context loader was dead from Session 164 → Session 166 (~2 months, Lesson 205), so every date/location estimate computed in that window ran **visual-only with no genealogical enrichment**. Now that enrichment is restored, re-run estimates for GEDCOM-linked photos whose stored `date_labels` were produced visual-only in that window (filter: `reanalyzed_at` between 164 and 166, or `gemini_config.enrichment_level='none'` on a GEDCOM-linked photo). Use `scripts/multimodel_photo_estimate.py` or a batch variant. Will sharpen many estimates (age-anchoring + spouse-death ceilings).
- **GEMINI-LOG-AUDIT-166** (P2): because `log_gemini_call` rejected the whole insert on the drifted `contract_valid`/lineage columns (Lesson 105/152, fixed `bf8ff267`), an unknown number of interactive/admin estimate calls **never logged to `gemini_api_calls`** since the lineage fields were added. Cost/usage analytics for that window are undercounted. Optionally backfill from app logs, or just note the gap in any cost report. Going forward logging self-heals.
- **GEMINI-API-CALLS-SCHEMA-166** (P3): the proper fix is to add the missing lineage columns (`contract_valid`, `prompt_manifest_id`, `prompt_hash`, `full_response_hash`, `request_surface`, `request_mode`, `shadow_run_id`, `prompt_family`, `prompt_version`, `prompt_variant`, `prompt_contract_version`, `related_state_event_id`) to the live `gemini_api_calls` table so lineage is queryable as columns instead of buried in `gemini_config._lineage`. Migration only; the code already passes them.
- **PHOTO-ESTIMATE-EXPERIMENTS-TABLE** (P3): if DB-queryable cross-provider experiments are wanted at scale, add an append-only `photo_estimate_experiments` table (one row per model per run) instead of the repo-artifact approach. Documented upgrade path in AD-251.

## Active Bugs

### Session 163 follow-ups (Supabase recovery)
- **OPS-002** (P1, ✅ SHIPPED Session 167 Track A — `scripts/supabase_monitor.py` + `tests/test_supabase_monitor.py`, commits `5c4801b9`/`5260cea5`; verified Session 168. NOTE: duplicate ID — there is a separate unrelated "OPS-002: CI/CD pipeline" item later in this file; the monitor is done, that CI/CD item stays open): **Supabase health/size monitor + keep-alive.** A silent free-tier pause/over-quota took the site down with no alert. Add a scheduled check (cron/routine) of `/health` `supabase` field + Management-API project status (`status != ACTIVE_HEALTHY` or `supabase != ok` → alert), plus an optional lightweight keep-alive query to prevent inactivity auto-pause. Keep DB comfortably < 500 MB (target ≤ 300 MB post-Session-164), not at 92%. Source: OD-015, Lesson 200.
- **GEDCOM-TEST-FIX** (P1, OPEN → Session 164): `tests/test_gedcom_versioning.py:649` asserts inserted rows SURVIVE a failed import — this institutionalized the bloat bug. Invert it to assert a failed import leaves ZERO rows. Source: Lesson 199, Codex audit.

### Session 161 post-execution audit follow-ups
- **RHODESLI-INBOX-008** (P2, OPEN): `mark_approved` race-loser leaves filesystem in `pending/` while Supabase is at `approved` (`app/rhodes_inbox.py:344-347`). Single-admin local-dev MVP — drift is documented design (AD-RID-6) and the reconcile script handles it. Fix when a 2nd admin scenario lands. Source: `docs/session_context/session-161-post-execution-audit.md` P2-1.
- **RHODESLI-INBOX-009** (P2, OPEN, low priority): `mark_approved` retry-after-upsert path silently skips filesystem move if `src.exists()` is False. Edge case requires manual filesystem mutation between Supabase write and filesystem move; drift detector covers the operational failure mode. Fix: add an `assertion` in `test_mark_approved_creates_row_when_missing` that the filesystem was moved, OR raise if both src and dst missing. Source: `docs/session_context/session-161-post-execution-audit.md` P2-3.
- **RHODESLI-INBOX-010** (P3, OPEN): `mark_rejected` reuses `approved_by` column for the rejector's email (`app/rhodes_inbox.py:417`). Schema overloads two meanings. Either add `rejected_by`/`rejected_at` columns or rename `approved_by`/`approved_at` to `actor`/`actioned_at`. Source: `docs/session_context/session-161-post-execution-audit.md` P3-3.
- **RHODESLI-INBOX-011** (P3, OPEN, low priority): `prefill_description` is computed at `app/upload_routes.py:407` but never passed to `upload_area`. Either delete the variable or extend `upload_area` signature to accept description prefill. Source: `docs/session_context/session-161-post-execution-audit.md` P3-4.

### Session 158e Codex audit follow-ups
- **CUTOVER-DEPENDENCY-SCAN-001** (P2, OPEN): L188 prescribes a `pg_depend` scan in cutover-style scripts to enumerate dependent views/matviews BEFORE DROP. The 158e patch in `scripts/session158b_cutover_rename.py:86-87` only hard-codes `current_gedcom_individuals` + `current_gedcom_families` drops for THIS cutover. Future cutover-style operations would re-hit the same class of bug. Other v1 views still alive and read by app code: `current_gedcom_events`, `current_gedcom_relationships` (`app/relationship_routes.py:513`), `current_gedcom_records`, `current_gedcom_sources`, `current_gedcom_media_objects`, `current_gedcom_entity_redirects`. Scope: write a generic `pre_drop_dependency_scan(conn, drop_targets) -> list[dependent_objects]` helper in `scripts/_db_cutover_helpers.py` (new file). Source: Codex 158e audit P2.
- **CUTOVER-ROLLBACK-FAMILIES-VIEW-001** (P3, OPEN): `cutover_rollback()` does NOT recreate `current_gedcom_families` view (intentional — v1 schema retired and exact WHERE clause unverified). However, `scripts/run_combined_pipeline.py:257` reads the view and silently sets families to `[]` on failure (line 258). If rollback is ever invoked before manual view recreation, GEDCOM context loses family edges silently. Mitigation options: (a) capture original view DDL via `pg_views.definition` BEFORE drop and store as a string for rollback, (b) make `run_combined_pipeline.py` raise (or warn loudly) instead of silently empty-defaulting on view-missing. Source: Codex 158e audit P3.
- **VACUUM-FULL-RETRY-158F** (P3, LOW): Phase 158e-5 VACUUM FULL halted at table 1/7 on `statement_timeout`. DROP already reclaimed the bulk (1.3 GB), but additional bloat reduction on `gedcom_individuals_v2`, `gedcom_relationships`, `gedcom_events`, `gedcom_records` could reach ~1,000 MB DB total. Next session: run `VACUUM FULL <table>` per-table with `SET LOCAL statement_timeout='15min'`. Source: 158e auto-generated report.

### Session 158b deferred items (rolled to 158c)
- **PRD-063-DAY-3-IMPL** (P1, ROLLED to 158c): Cutover phases 158b-3 through 158b-9 all gated on Phase 158b-2 historical backfill (running in background at 158b close) AND on Supabase pooler psycopg2 access (broken across 158 + 158b — 0/3 PASS today). 158c re-probes pooler; if healthy, runs RENAME / DROP / VACUUM via psycopg2. R2 archive at `gedcom-version-snapshots/2026-05-08-session-156/v9/` still provides rollback path. Source: Session 158b assessment.
- **POOLER-OUTAGE-001** (P1, OPEN, target 158c first action): Supabase pooler `aws-0-us-west-2.pooler.supabase.com:6543` returns SSL connection closed unexpectedly on 100% of psycopg2 connection attempts in both 158 (yesterday) and 158b (today). Persistence >24h is unusual and suggests sustained degradation, not transient. Mitigation: open Supabase support ticket; consider direct (non-pooler) connection at `db.fvynibivlphxwfowzkjl.supabase.co:5432` (may be IPv6-only per Lesson 175); fallback is manual SQL via Supabase Studio web UI. Lesson 184 candidate (sustained pooler outage). Source: Session 158b carry-verify + pooler probe.
- **GEDCOM-UAT-156** (P1, ROLLED to 158c/159): Track E re-deferred again. v2-aware importer design likely deferred to 159 unless 158c has time after cutover. Source: Session 158/158b deferral.
- **HISTORICAL-BACKFILL-REDESIGN-001** (P1, RESOLVED in Session 158b commit `5799700a`): Chunked-write redesign shipped at `scripts/session158b_historical_backfill_chunked.py`. Read-aggregate-upsert per version_id chunk; never accumulates full dataset; per-chunk peak memory ~50 MB. EXECUTE in progress at session close (chunks 1-5/10 individuals complete).
- **CODEX-157B-P2-001** (P2, OPEN, low priority): Codex 157b audit P2 — B1 catch-up boundary uses strict `>` (could miss exact-boundary rows); recommend `>=` plus `ON CONFLICT`. Not blocking cutover (zero post-cutover deltas observed). Source: `docs/feedback/session-158-codex-audit-of-157b.md`.
- **CODEX-157B-P2-002** (P2, OPEN, low priority): Codex 157b audit P2 — B1 family catch-up has thinner field set than 156's family backfill (drops marriage_event_json, events_json, notes_json, citations_json). If post-cutover families ever appear, those JSONB fields would default-empty in v2. Source: `docs/feedback/session-158-codex-audit-of-157b.md`.
- **CODEX-157B-P3-001** (P3, OPEN): B3 query timing reports "100 iter" but bulk + is_current paths actually run 25; clarify the headline or run all paths at 100 iter. Source: `docs/feedback/session-158-codex-audit-of-157b.md`.
- **BROWSER-VERIFY-METHOD-001** (P2, OPEN): Per retroactive 157b /session-review SF-1: prompt-mandated Chrome MCP browser verify but 157b shipped curl-based instead. User confirmed for 158 to use Chrome MCP. Carries to 158b for the post-cutover verification phase. Source: `docs/feedback/session-157b-retroactive-review.md`.
- **TEST-MARKER-AUDIT-001** (P2, OPEN): The `slow` marker on `make test-fast` hides 4 tests that were silently broken since their creation (community fail-closed, stale `bg-black/70` assertion, sibling tests in `test_inline_find_similar.py`) — surfaced + fixed in Session 157b Track A2.2 only because Session 156's secrets upload exposed them in CI. Audit which `slow`-pattern tests in `tests/` deserve unmarking (i.e., are fast enough that the marker is unjustified) and which actually need the marker. Add a structural test that fails if a `slow`-marked test runs in <500ms (the marker is for genuinely slow tests, not for hiding flaky/broken ones). Source: `docs/feedback/session-157b-retroactive-review.md` C-3, promised in Session 158 assessment but not actually logged until Session 158 self-review.
- **CODEX-FINAL-PASS-157B** (P2, ✅ CLOSED Session 168 — resolved by the Session 158 Z-pre Codex audit of 157b's commits, `docs/feedback/session-158-codex-audit-of-157b.md`, which covered the dual-read helper + catch-up backfill): Codex final-pass audit on 157b's own 18 commits (`7e11642d..c553644c`) was deliberately deferred at 157b closeout (step 12 of 12) to keep budget headroom. Session 158 ran a Codex audit on 157b commits as Z-pre (`docs/feedback/session-158-codex-audit-of-157b.md`) — that DID cover the dual-read helper + catch-up backfill. So this item is RESOLVED in spirit; remove or mark CLOSED in the next BACKLOG sweep. Source: `docs/feedback/session-157b-retroactive-review.md` C-4.
- **PHASE-158-1-USER-DECISION-NOT-RECORDED** (P3, RESOLVED in 158 self-review): The Phase 158-1 proof file `docs/feedback/session-158-change-history-proof.md` now records "User chose: Option A — full historical backfill (via AskUserQuestion, 2026-05-09)" at §1.4-decision. Source: Session 158 self-review.
- **HISTORY-HELPER-MISSING-JSONB-FIELDS** (P1, RESOLVED in Session 158 commit `6aa87fc7`): Both Codex 158 final-pass P1 + /session-review subagent C-0 independently flagged that `INDIVIDUAL_HISTORY_FIELDS` was missing the JSONB columns where the actual changes between distinct payload_hash states live. Fix shipped: extended `INDIVIDUAL_HISTORY_FIELDS` to include all 6 JSONB columns (`names_json`, `events_json`, `family_as_spouse_json`, `family_as_child_json`, `notes_json`, `citations_json`). New regression test `test_history_select_includes_rich_json_fields` enforces this. 25/25 dual-read tests pass. Helper is now ready for 158b's historical backfill to surface meaningful change-over-time data.

### Session 157 deferred items (rolled to 157b)
- **SESSION-HISTORY-DRIFT-001** (P3, OPEN, target 157b Track Z-pre.1): `docs/roadmap/SESSION_HISTORY.md` ends at Session 153b. Sessions 154, 155, 156, 157 are all missing — pre-existing harness drift not caught at the time of those closeouts. 157b Track Z-pre.1 backfills at minimum 156 + 157 (154/155 optional, else carry this BACKLOG forward). Source: Session 157 closeout audit.
- **BROWSER-VERIFY-157** (P2, RESOLVED in Session 157b Track Z-pre.2): 6 canonical pages verified via curl on 2026-05-09. All 200 except 404 (styled). Belle Isle person page renders with full descriptive title — confirms Session 156 work intact past 600s cache TTL. `docs/feedback/session-157b-browser-verify.md`.
- **SESSION-REVIEW-SKIP-157** (P2, RESOLVED in Session 157b Track Z-pre.3): Retroactive `/session-review` ran cleanly on Session 157, no usage-limit failures. Output at `docs/feedback/session-157-retroactive-review.md` (commit `ed1081b2`). 157b's own /session-review runs at step 11 of closeout.
- **PRD-063-DAY-2-IMPL** (P1, RESOLVED in Session 157b): All 4 phases shipped. B1 catch-up backfill: NO-OP (0 post-cutover rows). B2 dual-read helper `app/gedcom_dual_read.py` + 13 tests + wired into `_load_gedcom_individual`. B3 query timing: GREEN (medians within 5%, v2 wins p95 on 3/4). B4 confidence assessment: PROCEED for 158 cutover.
- **GEDCOM-UAT-156** (P1, DEFERRED to 158, ROLLED FROM 157b): User decision per orchestrator recommendation — avoid adding ~250 MB to v1 right before 158 DROP releases that disk anyway. E1 sha256 freshness check passed (file unchanged since Session 156). `docs/feedback/session-157b-track-e-deferred.md`.
- **BUDGET-CANARY-001** (P2, RESOLVED in Session 157b): Lesson 182 written (`tasks/lessons/harness-lessons.md`), index entry added to `tasks/lessons.md`. Pattern validated in 157b: Subagent #1 returned 123,791 tokens / 18-min wall-clock (clear PASS), Subagent #2 launched in parallel without throttling.

### Session 156 deferred items
- **NOTES-BACKFILL-156** (P2, RESOLVED in Session 157b NO-OP): Dry-run survey confirmed 0 deltas — no historical orphan corpus exists. The Lesson 179 round-trip fix shipped in Session 156 is sufficient. Script at `scripts/session157_notes_backfill.py` retained for idempotent re-run if needed. `docs/feedback/session-157b-notes-backfill-report.md`.
- **CI-SUPABASE-ENV-002** (P2, RESOLVED in Session 156): Verified post-push run 25538869646 — `test_identity_suggestions::test_table_exists` now PASSES with secrets present. The remaining CI failure is a different test (CI-COMPARE-FAIL-156).
- **CI-COMPARE-FAIL-156** (P2, RESOLVED in Session 157b): Root cause was GitHub secrets enabling auth in CI (uploaded in 156). Fix: `monkeypatch.setattr(is_auth_enabled, lambda: False)` in test (`f1a8fe16`). Reproduced locally with `SUPABASE_URL=...` env vars. Push to verify CI green expected at session push.
- **CODEX-AUDIT-156** (P2, RESOLVED in Session 157b): Codex CLI v0.130.0 / gpt-5.5 / xhigh / 124,861 tokens. 0 P0, 2 P1 non-blocking, 2 P2, 1 P3. Saved at `docs/session_context/session-157b-codex-audit.md`. Notable P2-B (UNIQUE(payload_hash) global despite community_id) surfaced for PRD-063 Day 3 schema review in Session 158. Commit `b55124c2`.
- **PRD-LOCATION-001** (P2, OPEN): Iterate on Gemini prompt until it correctly predicts Detroit on photos 02068 + 01659. Sycophancy guard (AD-242) didn't fire on 02068 in Session 154 Phase A3 retest (raised confidence on wrong NYC answer from medium→high). Manual Detroit override applied in Session 156 Track F4 is a stopgap. Two follow-up paths from Session 154 BACKLOG PROMPT-A-ITERATION-001: (Path A) Round-2.5 GEDCOM residence-distance scoring forcing Gemini to compute date-distance per candidate before naming primary; (Path B) PRD-061 multi-frame approach pooling 02068 + 01659 for joint visual evidence. User explicitly noted: "we need to keep trying until we are able to replicate it with gemini". Source: Session 156 Track F4.
- **TEST-ISOLATION-156** (P3, RESOLVED in Session 157b): Diagnosis disagreed with prompt premise — tests fail under both sequential AND xdist alike, hidden by the `slow` marker pattern in `make test-fast`. Two distinct issues: (1) community helpers fail-close to `set()` when Supabase unavailable (3 tests), (2) stale `bg-black/70` assertion replaced by `bg-black/80` for CONFIRMED face labels (1 test). Bonus fix: `test_flip_icon_badge_on_card` used stale `from app.main import _photo_cache` binding. 2 sibling tests in test_inline_find_similar.py needed same patch (post-merge fixup `385e7888`). Commits `ed7949c8` + `385e7888`.
- **WORKTREE-ABS-PATH-LEAK** (P2, OPEN): `Agent({isolation: "worktree"})` did not isolate filesystem writes for Track B subagent — the agent wrote files to `/Users/nolanfox/rhodesli/scripts/` and `/Users/nolanfox/rhodesli/backups/` (main repo paths) instead of the worktree at `.claude/worktrees/agent-a70ad4cbcba751574/`. The agent ALSO committed those files to its worktree branch via copy. Pre-merge `cmp` verified the main filesystem files were byte-identical to the worktree-branch versions, but if they hadn't been, we'd have silently committed the wrong version on merge. Add either: (a) an agent prompt template warning that writes should use relative paths, OR (b) a structural check that warns at merge time if files were both untracked-in-main AND in-worktree-commit. Source: Session 156 closeout.
- **GEDCOM-V2-OTHER-TABLES** (P1, OPEN, target 158b): Track B Day 1 built `gedcom_individuals_v2`, `gedcom_families_v2`, `gedcom_change_manifest` only. `gedcom_records`, `gedcom_events`, `gedcom_relationships` v2 are NOT yet built. v1 still authoritative through 158. **157b Track B4 recommendation**: keep v1 alive for these reads, DROP only individuals + families from v1 in Session 158/158b. Source: Track B return value note 5; 157b confidence assessment §"Open issues for Session 158".
- **PRD-063-DAY-3-IMPL** (P1, ROLLED to 158b — see top entry): Original "target 158" item; now superseded by the Session-158-deferred-items entry above. Kept for cross-reference traceability — DO NOT DUPLICATE-COUNT when planning. Cutover reads to v2 (re-point `current_gedcom_individuals` view OR drop view + route through dual-read helper); DROP v1 `gedcom_individuals` + `gedcom_families` (R2 archive at `gedcom-version-snapshots/2026-05-08-session-156/v9/` provides rollback path); VACUUM FULL on Supabase; re-query DB size (target 600-700 MB from 2.22 GB); re-run `scripts/session157b_query_timing.py` post-cutover sanity; browser-verify all canonical pages + GEDCOM-aware pages. Wire bulk read path (`_load_gedcom_individuals`) to v2 if not already. Source: 157b Track B4 confidence assessment.

### Session 154 deferred items
- **HARRY-REPAIR-001** (P1, RESOLVED in Session 156): Harry Fox anchor repair shipped (Track A). Detached `inbox_1fea75ce2caf` + `inbox_e507a54f204a` from Harry Fox; created new identity `ef39908e-...` "Belle Isle Conservatory Young Man c.1917-1918" with provenance note + GEDCOM Harry Isaackovitz candidate link + audit_log row. Source: Session 156 commit `dd7b617f`.
- **PROMPT-A-ITERATION-001** (P1, OPEN): Phase A3 Detroit gate FAILED on photo 02068 (NYC predicted across all 3 variants WITH GEDCOM context; AD-242 sycophancy guard did not fire — raised confidence on wrong answer from medium→high). Two follow-up paths: (Path A) explicit Round-2.5 GEDCOM residence-distance scoring step that forces Gemini to compute date-distance per candidate before naming a primary; (Path B) PRD-061 multi-frame approach pooling 02068 + 01659 + any other Belle Isle frame for joint visual evidence. Both require new design work. Source: `docs/feedback/session-154-shadow-eval-detroit-rerun.md`.
- **SUPABASE-PRUNE-EXEC-001** (P1, DEFERRED-PERMANENTLY): User decision in Session 155 — REJECT band-aid prune, implement PRD-063 fully. Session 156 shipped PRD-063 Day 1; Sessions 157-158 complete the migration. Storage benefit lands in 158 when v1 dropped. The prune plan commit `1e0b0fbc` is preserved as fallback if 156-158 falls behind schedule. Source: Session 155 user decision 2.
- **PRD-063-WRITE** (P1, RESOLVED in Session 155 + Session 156): PRD shipped at `docs/prds/063_gedcom_mirror_efficient_redesign.md` (221 lines). Day 1 implementation (B3 backup + B4 schema + B5 backfill) shipped in Session 156. Day 2 (full backfill + dual-read) in Session 157. Day 3 (cutover + drop v1 + VACUUM FULL) in Session 158. ~98% storage reduction projected (45× smaller after cutover).
- **TEST-MARKER-AUDIT-001** (P2, ✅ PARTIAL Session 168 F6): the `slow` auto-marker (conftest path
  list) was hiding fast, fully-mocked regression guards from CI — exactly how this session's F4/F5
  breakage stayed latent. Promoted the split-brain / data-integrity guards OUT of slow (fast, <3.5s,
  all passing under xdist): `test_supabase_data`, `test_data_integrity{,_audit,_report}` (+104 tests
  now in `make test-fast` + CI, 4512→4616). `test_public_photo_viewer` (9.6s, renders full pages)
  correctly LEFT slow. Remaining: a timing-based structural guard ("fail if a slow-marked test runs
  <500ms") is deferred as brittle/flaky-prone; the path-list audit + promotion is the robust win.
- **CANONICAL-COMMUNITY-URL-168** (P2, OPEN — Fable G5): FastHTML's auto-`<link rel=canonical>` uses the
  post-CommunityMiddleware path, so `/c/<slug>/...` pages emit a canonical WITHOUT the community prefix
  (contradicts og:url; search engines index non-Rhodes content under Rhodes URLs). Fix: `fast_app(canonical=False)`
  in `app/main.py` + add `Link(rel="canonical", href=canonical_url)` inside `og_tags()` (nav.py). Deferred from
  Session 168 R2: touches the global `<head>` in main.py — needs cross-page browser verification. Source: Session 168 Fable G5.
- **SHARED-PERSON-BADGE-PUBLIC-168** (P3, OPEN — Fable G9 / COMMUNITY-004): `_cross_community_badge` is on
  admin/ML surfaces only; add to the public people grid + person-page name block. Deferred from Session 168 R2:
  potential N+1 (identity_communities lookup) on a hot public page — must precompute the set once per request
  / verify caching before adding to an 88-item loop. Source: Session 168 Fable G9.
- **UPLOAD-DESC-PREFILL-168** (P3, OPEN): wire the rhodes-wiki FB caption into a real description field on `/upload`. Session 168 (F10) removed the dead `prefill_description` variable (it was assigned from the caption but never rendered — the upload form has no description field). To realize the intended UX, add a description `Textarea` to `upload_area()`, thread a `prefill_description` param, and persist it through the upload POST. Source: Session 168 Fable dive F10.
- **APP-MAIN-WIRE-DB-SIZE** (P2, ✅ DONE — verified wired at `app/main.py:8098` `register_admin_db_routes(app)`; closed Session 168): Add 1-line `register_admin_db_routes(app)` to `app/main.py` after the `from app import event_routes` block (line 8055) to surface `/api/admin/db-size` for OD-013 storage monitoring. Code edit blocked at Session 154 end by clear-gate hook at 700+ transcript lines; staged for follow-up after `/clear`. Source: Session 154 Track E E3.
- **HOOK-ALLOWLIST-FIX** (P2, OPEN, partially-fixed Session 154): `pre-work-clear-gate.sh` allowlist had `$REPO/BACKLOG.md` (root) but the actual file in this repo is `$REPO/docs/BACKLOG.md`. Same gap existed for `tasks/lessons.md` and `docs/prompts/`. Session 154 patched these in commit covering this BACKLOG update; verify the patch via `pytest tests/test_hooks_clear_gate.py`. Add a structural test that asserts EVERY file path referenced from session-defaults.md as a session-end artifact is in the allowlist. Source: Session 154 closeout.
- **MERGE-SCRIPT-CWD-FIX** (P2, RESOLVED): Pre-check in `scripts/merge.sh` (verified in Session 156 merge) aborts with explicit error if `GIT_COMMON_DIR != GIT_DIR && != ".git"`. Guard fired and was satisfied during Session 156 Track B merge. Source: Lesson 176 implementation.
- **CI-SUPABASE-ENV** (P2, RESOLVED in Session 156): All 5 secrets uploaded via `gh secret set` (Session 156 Track C). `gh api repos/.../actions/secrets` returns `total_count: 5`. Tracking final CI green status as CI-SUPABASE-ENV-002.
- **CODEX-FULL-AUTO-HANG-DIAG** (P3, OPEN): Codex CLI v0.125 `--full-auto` has hung on stdin in 4 consecutive sessions (152, 153, 153b, 154). Substituted Claude general-purpose subagents per session-defaults.md fallback policy. Diagnose the hang: try `codex exec "<positional arg>"` (without `--full-auto`), try `codex exec <<< "heredoc"`, try `echo "..." | codex exec -`. If all hang, escalate upstream. Source: Session 154 codex audit provenance doc.
- **PHOTO-FACES-BBOX-BACKFILL** (P3, OPEN): `photo_faces` Supabase rows have `bbox=None` while `embeddings.npy` has populated bbox values for the same face_ids. Track B noted this as harmless write-time omission, but a script that reads bbox from Supabase would silently get None. Either backfill or document the read-time fallback contract. Source: Session 154 Track B B1 deep-dive.

### P0 — Fox Family Unusable (Session 96c-cont4 + 96d) — ALL FIXED in Session 96d
- ~~**COMMUNITY-007**: Fox Family sidebar counts not community-scoped~~ FIXED (Session 96d) — proposals.json read + community filter
- ~~**COMMUNITY-008**: Fox Family bottom nav bar uses bare URLs~~ FIXED (Session 96d) — community_url_prefix on all nav links
- ~~**COMMUNITY-009**: Upload Review + GEDCOM triage pages not discoverable~~ FIXED (Session 96d) — already in sidebar, verified
- ~~**COMMUNITY-010**: Proposals not surfaced in Fox Family sidebar~~ FIXED (Session 96d) — sidebar reads proposals.json
- ~~**COMMUNITY-011**: Cluster review page not community-scoped~~ FIXED (Session 96d) — proposals filtered by community identity set
- ~~**COMMUNITY-012**: To Review section shows flat faces without proposal info~~ FIXED (Session 96d) — badge shows "Matches [Name] (XX%)"
- ~~**COMMUNITY-013**: Admin page headers show "Rhodesli" instead of community name~~ FIXED (Session 96d) — admin headers use community name
- ~~**COMMUNITY-014**: Cross-community photos/faces have no community indicator~~ FIXED (Session 96d) — "From [Community Name]" badges on neighbor_card + discovery cards

### P1 — Community Link Scoping — MOSTLY FIXED (Session 111 + 111b)
- ~~**COMMUNITY-015**: Internal photo/person links don't include community prefix.~~ MOSTLY FIXED (Session 111b) — 80+ links fixed across 11 route files. Regression test `test_community_prefix_audit.py` prevents future regressions. Remaining edge cases may exist in dynamically generated JS or template strings. Source: Session 96d browser verification, Session 111b comprehensive sweep.

### P1 — Default Community Routing Risk (COMMUNITY-017) — HARDENED (Session 115)
- **COMMUNITY-017**: ~~Root URL `/` defaults to Rhodes community.~~ HARDENED (Session 115, PRD-052). Neutral root landing (Session 100), `is_community_explicit()` guard on uploads, hidden form field carries community context, non-admin uploads go to moderation queue. 27 safety tests in `test_community_routing_safety.py`. Comprehensive audit of 120+ routes — 95+ admin-guarded, 5 intentionally public documented. **Remaining**: (1) Upload form dropdown for explicit community selection (WORKSPACE-001), (2) Community selector on first visit (WORKSPACE-005). These are nice-to-have — current guards prevent data pollution. Source: Session 96e-cont5 feedback, Session 115 audit.

### P2 — Community Routing Polish (COMMUNITY-018, Session 133)
- **COMMUNITY-018a**: Add `request` parameter to `/admin/communities` GET handler for nav_bar prefix. Currently community management pages don't pass request to `_admin_nav_bar()` — acceptable for single-admin but fragile for multi-admin. Source: Session 133 community audit DOC-5.
- **COMMUNITY-018b**: Consider extracting community_slug from Referer header in middleware for HTMX requests. Currently HTMX POST paths in admin context lack community prefix (DOC-1) — acceptable because operations target entities by ID, but fragile if community-scoped operations are added later. Source: Session 133 community audit recommendation.
- **COMMUNITY-018c**: Move admin POST routes under `/api/admin/` prefix for consistency with middleware `/api/` skip rule. Low priority — functional correctness not affected. Source: Session 133 community audit recommendation.

### Session 143/144 Items

- [x] **AD-232**: Single source of truth — no JSON fallback in postgres mode. 7 loaders, 19 tests. Session 143.
- [x] **FB-001**: Doubled face card text (nested `<a>` tags). Session 143.
- [x] **FB-002**: Face overlay label positioning. Session 143.
- [x] **HD-032**: Transcript-based /clear hook replaces counter file. Session 143.
- [x] **Phase 5**: 275/279 Fox photos Gemini batch. Session 143.
- [x] **FACE-OVERLAY-EDGE**: Face overlay labels overflow right edge — max-width 120px + text-overflow ellipsis. DONE (Session 144b).
- [x] **BATCH-GEDCOM-38**: 36/41 photos re-run with GEDCOM context ($1.65). 277/282 now have GEDCOM. 5 remain (rate-limited). DONE (Session 144b).
- [x] **GEO-001** (GEO-DUAL-WRITE): 533 locations geocoded to Supabase photo_locations table (96.2% match). DONE (Session 144b).
- [x] **ANCHOR-UI-001**: "Compare with anchor photo" admin button on photo page. DONE (Session 144, commit 79e2a559).
- [x] **SORT-001** (P1): Person page "Sort: Earliest First" doesn't work — photos unsorted. FB-007. DONE (Session 144b, date labels dual-keying).
- [x] **DISPLAY-0PCT** (P1): Family resemblance matches show 0% when calibrator gives 27-32%. DONE (Session 144b).
- [ ] **FB-013**: GEDCOM change detection → auto re-run trigger. Future feature. Session 143.
- [ ] **FB-014**: Photo co-occurrence as life event evidence. Future feature. Session 143.
- [ ] **TIMELINE-002** (P2): Person page inline timeline section — render event groups directly on person page instead of separate /timeline route. PRD-059. Session 144b.
- [x] **DATA-AUDIT-001**: 55 CONFIRMED with empty anchors (not 20). 23 candidates promoted to anchors, 31 merged ghosts (filtered by app), 1 empty shell (Solomon Galante). DONE (Session 144b).
- [x] **DATA-AUDIT-002**: 52 multi-hop merges flattened (not 48). 50 two-hop + 2 three-hop chains. 0 circular, 0 dangling. DONE (Session 144b).

### Session 153b → 154 Queue (2026-04-19)
Source: `docs/assessments/session-153b-assessment.md`, `docs/feedback/session-153b-shadow-eval-results.md`, `docs/feedback/session-153b-harry-repair-decision.md`. Composed into `docs/prompts/session-154-prompt.md`.

- [ ] **ML-154-001 (P0)**: `gemini_api_calls` table missing `experiment_id` column — every Supabase write in 153b shadow eval run failed with PGRST204. Fix: `ALTER TABLE gemini_api_calls ADD COLUMN experiment_id TEXT;`. Session 154 Phase A0.
- [ ] **ML-154-002 (P0)**: `scripts/session153_shadow_eval.py` does not pass `gedcom_context` to Gemini — candidate 3-round prompt references biographical context 15+ times but script only sends collection/source/filename. Shadow eval results invalidated. Fix: add `resolve_gedcom_context()` helper + `gedcom_context` kwarg to `build_prompt()`. AD-241 planned. Session 154 Phase A1.
- [ ] **ML-154-003 (P1)**: Add iterative refinement / prior-prediction retry variant to shadow eval and production option in `rhodesli_ml/gemini_extraction.py`. AD-242 planned. Session 154 Phase A2.
- [ ] **ML-154-004 (P1)**: Shadow eval has no retry-with-backoff — 503/504 from Gemini counts as permanent fail. Add exponential backoff (2s, 5s, 15s × 3 attempts). Session 154 Phase A0.
- [ ] **DATA-154-001 (P0)**: Face-ID discrepancy in Harry Fox repair — Codex cited `inbox_1fea75...`, breakthrough doc cited `inbox_2bc31a40c34a`. Hard blocker on anchor repair. Resolve via grep of embeddings.npy + `photo_faces` table + `identities.anchor_ids`. Session 154 Phase B1.
- [ ] **DATA-154-002 (P1)**: Strengthen-or-falsify Bessie = 3009 hypothesis. Three tests (multi-frame triangulation in 01659, kinship proximity to Leona and other Bessie-adjacent identities, Ancestry 1910s Bessie photo search). Current confidence: POSSIBLE trending WEAK (~40%). Session 154 Phase B2.
- [ ] **CITATION-154-001 (P0 from 153 Codex audit)**: Belle Isle archival citation — confirm 02068 + 01659 at Belle Isle Conservatory Detroit via Burton Historical Collection or Detroit Historical Society catalog. Session 154 Phase C1.
- [ ] **DATA-154-003 (P1 from 153 Codex audit)**: Irving anchor verification — confirm seated-left man in 02068 IS Irving Fox by embedding distance to his 8 confirmed anchors. Session 154 Phase C2.
- [ ] **OPS-154-001 (P2)**: Codex CLI `--full-auto` stdin hang — occurred in Sessions 152, 153, 153b (3 consecutive). Investigate whether `--full-auto` needs TTY; otherwise switch Codex audits to interactive invocation or document substitution pattern.
- [ ] **OPS-154-002 (P2)**: `scripts/compute_embedding_baselines.py` times out on Supabase `photo_faces` fetch. Reduce page size or scope filter. Session 153b used a targeted alternative (`scripts/session153b_bessie_neighbors.py`); full baselines still deferred.
- [ ] **MCP-154-001 (P3, architectural)**: Claude Chrome `upload_image` cannot upload local files (cross-tab imageId limit + CORS + file:// scheme rejection). Escalated to user in 153b. No in-session fix possible. Re-evaluate after Claude Chrome MCP version bump.
- [ ] **DOCS-154-001 (P2)**: 78 docs over 300-line cap (pre-existing, flagged by `scripts/harness-check.sh`). Split per Lesson 106 rule — don't trim content, create sub-files under a subdirectory.
- [ ] **SESSION-HISTORY-154-001 (P2)**: `docs/roadmap/SESSION_HISTORY.md` stops at Session 144b. Sessions 145-153b live in ROADMAP "Recently Completed" pending archive at next natural trim point.

### Session 148c — Fader Identification Feature Ideas (2026-04-14)
Source: Session 148c learnings (docs/session_context/session-148c-learnings.md)

- [ ] **FEATURE-F1**: Gemini Event Context Analyzer — Classify event type (wedding, family gathering, formal portrait, casual), identify role indicators (bride/groom position, clothing formality, spatial arrangement). Strongest identification signal found in Session 148c. File: new `rhodesli_ml/event_analyzer.py`. Effort: ~2-3 sessions. Source: Session 148c methodology.
- [ ] **FEATURE-F2**: Kinship-Aware Search — Weight search results by co-occurrence frequency, embedding kinship distance, and age consistency. Current embedding-only search misses family context. File: `app/identity_routes.py`, `core/neighbors.py` extension. Effort: ~1-2 sessions. Source: Session 148c — kinship embedding proved weak signal alone.
- [ ] **FEATURE-F3**: Cross-Photo Person Tracker — Find same unidentified person across collection by embedding clustering, then surface as "appears in N photos" candidates. File: new endpoint + batch script. Effort: ~1-2 sessions. Source: Session 148c — manual cross-photo tracking was most time-consuming step.
- [ ] **FEATURE-F4**: Investigation Workflow UI — Structured accept/reject/possible with evidence trail for identity candidates. Replace ad-hoc investigation with guided workflow showing signals, confidence, and decision history. File: new route + PRD needed. Effort: ~2-3 sessions. Source: Session 148c — investigation was entirely manual with no UI support.
- [ ] **FEATURE-F5**: Genealogical Cross-Reference — Auto-generate "who could be in photos from year X" lists from GEDCOM data (alive, right age, right location). File: new `scripts/genealogical_candidates.py` + UI surface. Effort: ~1-2 sessions. Source: Session 148c — manual cross-referencing of family trees was effective but slow.
- [ ] **FEATURE-F6**: Name Collision Detector — Flag when same name appears in same era/geography across GEDCOM records (e.g., Abraham Fader vs Abraham Al Fader). Prevent misidentification from genealogical name collisions. File: GEDCOM query + admin warning UI. Effort: ~1 session. Source: Lesson 171.
- [ ] **DATA-FMT-001**: Investigation data → Supabase table schema (`identification_investigations`) — Store structured investigation records (candidate, signals evaluated, evidence, decision, confidence) rather than markdown logs. Enables analytics on identification methodology effectiveness. File: SQL migration + app integration. Effort: ~1 session. Source: Session 148c.

### P1 — PostgREST Filter Injection (SEC-001) — Session 134
- **SEC-001**: `.or_()` in nl_query_executor.py takes raw PostgREST filter strings. Currently safe due to hardcoded allowlist in NL parser, but will become P0 if Gemini-assisted parsing (TOOLS-004 Phase 2) passes user-controlled strings. `_sanitize_postgrest_value()` added as defense-in-depth but the underlying `.or_()` pattern should be replaced with parameterized filters. **Must fix before TOOLS-004 Phase 2 ships.** Source: Session 134 security audit Finding 1.

### P3 — Security Audit Deferred Items (SEC-002/003/004) — Session 134
- **SEC-002**: ILIKE wildcard escaping — `_escape_ilike()` added in Session 134. DONE but verify on edge cases. Source: Session 134 Finding 2.
- [x] **SEC-003**: CSRF check added to `/tools/search` POST — `_check_origin()`. DONE (Session 144b).
- **SEC-004**: Invite code timing side-channel — `in` operator on list is not constant-time. Negligible at current scale (1-3 codes). Use `hmac.compare_digest()` if code space expands. Source: Session 134 Finding 7.

### P1 — Session 138 Feedback Items (2026-03-26)
- [x] **FB-002**: No direct navigation to merged identity from focus mode. DONE Session 141 — merge toast now includes "View [Name]" link to surviving identity.
- **FB-003/FB-010**: Merge should auto-confirm + advance to next person in focus mode. PRD-058 written (Session 141 Track E). Needs implementation.
- **FB-004**: Confirm vs Identify conceptual separation. "Confirmed" conflates cluster validation with name identification. Needs PRD to redesign.
- **FB-005**: Need filtered view for unidentified confirmed people (confirm without name).
- [x] **FB-007**: Can't choose which face crop is the hero thumbnail. DONE Session 141 — primary_face_id field + admin star button + wired through render paths.
- **FB-008**: Bulk merge (Merge Selected) fails in focus mode. Only single merge works.
- [x] **FB-001/FB-011**: 750/1000 faces in photo_faces have NULL bbox/quality — crops missing on R2. DONE Session 139 — 418 crops regenerated and uploaded.

### Session 142 — Fixes Shipped + Remaining (2026-03-27)
- [x] **FB-001**: Similar Identities links → person page (was review grid). DONE.
- [x] **FB-002**: Compare "View Photo" missing community prefix. DONE.
- [x] **FB-003**: Multi-merge Focus mode breaks after first. DONE.
- [x] **FB-004**: "Confirm as [Name]" now merges. DONE. (Updates Session 138 FB-003/010)
- [x] **FB-006**: Bulk merge "already merged" toast improved. DONE.
- [x] **FB-007**: Similar panel filters merged identities. DONE.
- [x] **FB-008**: Neighbor fetch limit 20→100. DONE.
- [x] **FB-010**: Face overlay → person page. DONE.
- [x] **FB-011**: "Confirm Only" button added. DONE. (Updates Session 138 FB-004)
- [x] **FB-012**: Expansion panel cleared after confirm. DONE.
- [x] **CSRF**: inbox confirm missing _check_origin. DONE (Codex audit).
- [x] **Merge side effects**: confirm+merge runs annotations + recalibration. DONE.
- **FB-009** (P2): Speed Loop auto-suggestion for obvious matches. DEFERRED (user approved) — feature gap needing proposal pipeline work.
- **BATCH-001** (P2): Batch Gemini script atomic JSON writes. Codex finding.
- [x] **BATCH-002** (P2): Batch Gemini results should also write to Supabase date labels. DONE (Session 144, read-merge-write).
- [x] **BATCH-003** (P1): Gemini API call audit logs verified — all 82 batch rows present in Supabase. Bug was fixed in Session 144. DONE.
- **BATCH-004** (P0): GEDCOM preload optimization for batch scripts — load once, not per photo. Codex speed audit.
- **BATCH-005** (P1): Resume Gemini batch for remaining 199 Esther/Albert photos after quota resets.

### P2 — Missing Embeddings (EMBED-001)
- ~~**EMBED-001**: Reduced from `124` missing embeddings to `2` archival face records after local InsightFace rerun regenerated 130 embeddings.~~ FIXED (Session 96e-cont12) — the final `2` archival records were crop-matched back to current detections and embedded. Final local audit reports `0` missing embeddings. Root cause was registry/artifact drift plus staged-upload publication gaps.

### P2 — Batch-Wide Orphan Detection (INGEST-001)
- **INGEST-001**: `process_directory()` does per-file orphan checks but not a batch-wide sweep. Cross-file grouping by `create_inbox_identities()` can leave faces unlinked that per-file checks don't catch. Fix: Add post-batch orphan sweep in `process_directory()` after all files processed. Source: Session 96e-cont10 root cause analysis, Lesson 121.

### P1 — Shadow Reconcile Automation (DATA-009)
- **DATA-009**: Supabase backfills/shadow syncs are additive-only, so audited corrective snapshots can still leave stale rows behind. Session 96e-cont12 had to export and prune `112` stale identity rows manually. Fix: add a dry-run-first `--prune-stale` reconcile mode that emits a checked-in diff artifact before deleting anything. Source: Session 96e-cont12 production reconciliation.

### P1 — Cross-Store Drift Monitoring (DATA-010)
- **DATA-010**: We still lack automatic detection when volume JSON, Postgres shadow tables, and derived artifacts drift apart. Fix: nightly snapshot compare of counts + hashes across identities, photos, face counts, and embedding coverage, with an artifact written for review and alerting on divergence. Source: Session 96e-cont12 root-cause analysis.

### P1 — Canonical Actor Attribution & Entity Timelines (AUDIT-001) — PARTIAL (Session 113)
- **AUDIT-001**: **Phase 1 DONE (Session 113)**: 22 audit_log calls across identity_routes, match_facecompare_routes, cluster_review_routes. New `app/audit.py` with fire-and-forget `log_audit()`. All admin actions (confirm, reject, merge, rename, detach, skip, tag, compare, cluster review) now logged to Supabase `audit_log` table with actor, action, entity_id, metadata, timestamp. **Remaining**: (1) actor fields on canonical registry/photo mutation records, (2) Supabase-backed read path for audit history, (3) admin timeline UI on `/person` and `/photo`, (4) optional public contributor page. Source: Nolan feedback + Session 96f attribution review + Session 113.

### P1 — Annotation Approval State Drift (AUDIT-002)
- **AUDIT-002**: During the Session 96f attribution review, the matching `name_suggestion` annotations for the observed `Jenny israel` / `Emily israel` renames still showed `status=pending_unverified` with null `reviewed_by/reviewed_at`, even though registry history, `audit_log.json`, and `user_actions.log` all showed approval events. Fix: investigate annotation replay/sync/reapproval semantics, reconcile existing rows, and add an integrity check that flags approval-state mismatches. Source: `docs/assessments/session-96f-attribution-findings.json`.

### P0 — Speed Loop Tag Save (BUG-001) — FIXED Session 102
- ~~**BUG-001**: Speed Loop tag assignments silently dropped. Face lookup cache not cleared after Postgres save path.~~ FIXED (Session 102) — `46f259e` clears face lookup cache in Postgres save path. Browser verified: pending count decremented after Ignore Stranger action. Source: FB-141, Session 101 triage.

### P1 — Rhodes Photos in Fox Family (DATA-019) — FIXED Session 102
- ~~**DATA-019**: Community-batch-20260214 included Rhodes-community photos alongside Fox Family photos, causing them to appear in Fox Family speed-run.~~ FIXED (Session 102) — community reassignment script. Browser verified: "Bohor Sabatai Soriano" absent from Fox Family people. Source: FB-129.

### P1 — Postgres Name Overwrite (DATA-020) — FIXED Session 102
- ~~**DATA-020**: Non-blocking Postgres shadow sync could overwrite production name ("Charles Fox") with local auto-generated name ("Unidentified Person 2986").~~ FIXED (Session 102) — guard skips name field when local is auto-generated and Postgres has a real name. Source: FB-122.

### P2 — Unwired Route Detection (TEST-002) — FIXED Session 102
- ~~**TEST-002**: No test to detect admin routes without navigation entries.~~ FIXED (Session 102) — `test_unwired_admin_routes_detection` with explicit skip list. Source: FB-132, Lesson 138.

### P2 — Test Ordering Flakiness (TEST-001)
- ~~**TEST-001**: 31 tests fail in full suite but pass individually.~~ FIXED (Session 96e-cont12 closeout) — cache/env leakage fixtures were tightened, calibration early stopping was stabilized, and the final `/timeline` empty-filter failure was closed. Full suite now passes: `4098` app + `566` ML.

### P1 — Upload Pipeline Bugs (UPLOAD-002)
- **UPLOAD-002**: Two bugs found in upload pipeline (Session 96e-cont5): (1) Rhodes community excluded from `photo_communities` tagging — uploaded photos invisible in community-scoped Photos view despite "success" message. FIXED. (2) Supabase sync after ingest loads from Postgres (old data) instead of JSON (new data) when DATA_SOURCE=postgres — new photos never reach Supabase. FIXED. Both bugs mean uploads appeared successful but photos were invisible. Root cause: pipeline written for DATA_SOURCE=json, not updated for Postgres migration.

### P1 — Proposals API Incomplete
- **COMMUNITY-016**: `/api/proposed-matches` only reads `registry.list_proposed_matches()`, not `proposals.json`. Sidebar counts include both sources (via `_compute_sidebar_counts`), so Fox Family shows "17 Proposals" in sidebar but "No pending proposals" in content. Fix: API endpoint must also read proposals.json, same as sidebar does. Source: Session 96e-cont4 browser verification.

### P2 — Session 102 Gaps (2026-03-15)
- ~~**PERF-007**: Similar panel results not community-scoped~~ FIXED (Session 103) — find-similar and speed-run suggestions now filter by community, same-community first. Source: Session 102 audit.
- ~~**TEST-003**: DATA-019 community reassignment script lacks automated test.~~ FIXED (Session 103) — 2 tests in `tests/test_session102_gaps.py`. Source: Session 102 audit.
- ~~**TEST-004**: DATA-020 Postgres name protection guard lacks dedicated unit test.~~ FIXED (Session 103) — 3 tests in `tests/test_session102_gaps.py`. Source: Session 102 audit.
- ~~**OBS-003**: FB-142 keyboard vs button `input_method` tracking not implemented.~~ FIXED (Session 103) — `input_method` parameter added to 6 speed-run routes + 4 tests. Source: Session 102 prompt Phase 3.

### P0 — Upload Pipeline + Contributor UX (2026-03-15)
- **UPLOAD-003**: Upload pipeline broken AGAIN — approved photo leads to 404 dead link (`/photo/inbox_efea638c_0_unknown_1`). Compare Upload loses user attribution (shows "anonymous"). No thumbnails for 2/3 pending uploads. This is the 6th upload regression. Fix: end-to-end audit of upload → staging → R2 → Postgres → photo page pipeline. Consider removing approval gate for contributor uploads (auto-approve logged-in users). File: `app/upload_routes.py`, `app/admin_routes.py`, upload processing pipeline. Effort: ~2-3h. Source: FB-170, Claude Benatar real-world failure.
- **UX-077**: Compare tool not self-explanatory for contributors — Claude Benatar couldn't figure out how to use `/tools/compare` and fell back to Messenger. Logged-in Compare uploads should auto-save to archive. Fix: guided UX flow, clearer instructions, auto-save for authenticated users. File: `app/compare_routes.py`, `/tools/compare` page. Effort: ~2h. Source: FB-170.
- **UX-078**: No clear "is this the same person?" workflow for community members — the core use case that Rhodesli exists to serve has no obvious entry point. Contributors should be able to upload two photos and get a clear answer. File: Compare tool UX redesign. Effort: ~3h. Source: FB-170, Claude Benatar interaction.

### P1 — Session 103 Triage (2026-03-15)
- **FB-161**: Dismissed/skipped identities re-appear in speed-run queue — Skip action logs but doesn't track reviewed IDs; offset-based queue regenerates and re-shows skipped items. Fix: track reviewed identity IDs per speed-run session (client-side hidden field or server-side session set) and exclude from `_get_speed_run_clusters()`. File: `app/cluster_review_routes.py`. Effort: ~30 min. Source: Session 103 triage.

### P2 — Session 103 Triage (2026-03-15)
- **FB-149**: Post-merge enrichment too slow — after merging into named+tree-linked person, panel still shows suggested matches/name input instead of auto-advancing. Fix: detect merge-into-complete-identity and skip enrichment, auto-advance to next cluster. File: `app/cluster_review_routes.py` merge handler. Effort: ~45 min. Source: Session 103 triage.
- **FB-151**: Suggestion name truncated in Speed Loop — "Roland F..." not enough to decide. Fix: show full name or at least first+last. File: `app/cluster_review_routes.py` `_speed_run_cluster_card()`. Effort: ~10 min. Source: Session 103 triage.
- **FB-152**: No way to inspect suggested match from Speed Loop — can only confirm/reject blind, no "let me look first" flow. Fix: make suggestion thumbnails link to person page (new tab). File: `app/cluster_review_routes.py`. Effort: ~10 min. Note: Partially fixed by FB-150 P0 fix (thumbnails now link to person page). Source: Session 103 triage.
- **FB-154**: Finding identity by number too hard — 7 steps to reach a specific identity. Fix: add `/person/{id}` direct URL that auto-detects community, or add global admin search. File: `app/page_routes.py`. Effort: ~30 min. Source: Session 103 triage.
- **FB-155**: "View in Admin Queue" link missing community prefix (COMMUNITY-015) — URL is `/?section=...` should be `/c/{slug}/...`. Systemic issue needing sweep of all internal links. File: multiple route files. Effort: ~2h (systemic). Source: Session 103 triage. Related: COMMUNITY-015.
- **FB-156**: Workstation search for identity by number returns no results — search only shows first 150 cards, doesn't match "Person 4066". Fix: add numeric ID matching to search, or increase result limit. File: `app/browse_routes.py` search endpoint. Effort: ~20 min. Source: Session 103 triage.
- **FB-157**: Identity cards in manual search/similar panel have no clickable link to person page — thumbnail and name should link to `/c/{slug}/person/{id}`. File: `app/browse_routes.py` neighbor card rendering. Effort: ~15 min. Source: Session 103 triage.
- **FB-158**: Manual search results show no distance/match score — similar panel shows "83% match" but manual search results have no score. Fix: add distance/confidence display to search result cards. File: `app/browse_routes.py`. Effort: ~15 min. Source: Session 103 triage.
- **FB-163**: No community badge on tag search results — cross-community results shown without community indicator. Fix: add community badge to tag-search result rows. File: `app/identity_routes.py` tag-search endpoint. Effort: ~15 min. Source: Session 103 triage.
- **FB-164**: "Go to Face Card" link goes to current face, not search result — clicking search result should navigate to that person's face card. File: `app/identity_routes.py` tag-search endpoint. Effort: ~15 min. Source: Session 103 triage.
- **FB-165**: Speed-run cluster cards need face crop ↔ source photo toggle — can't see source photo context (who else is in frame). Fix: add photo preview toggle (P key or click) showing source photo with face highlighted. File: `app/cluster_review_routes.py` `_speed_run_cluster_card()`. Effort: ~1h. Source: Session 103 triage.
- **FB-166**: GEDCOM link results need more context — search returns name+dates but no family tree context (parents, spouse, children) or relationship path. Fix: add inline family preview before Link action. File: `app/page_routes.py` GEDCOM search. Effort: ~2h. Source: Session 103 triage.
- **FB-167**: GEDCOM birth year inconsistency (1891 vs 1889) — data quality issue in GEDCOM import, multiple date records not clarified. Fix: show all date variants with source attribution. File: GEDCOM import pipeline. Effort: ~1h. Source: Session 103 triage.

### P1 — Community Middleware Audit (2026-03-16)
- **MIDDLEWARE-001**: Systematic audit of all data-modifying routes that use `request.state.community`. CommunityMiddleware defaults to Rhodes when no `/c/{slug}/` prefix — has caused data-in-wrong-community 7+ times. Audit upload, match, merge, annotate, cluster-review routes. File: app/main.py CommunityMiddleware + all route files. Effort: ~1h. Source: Session 107 — James Henry Fields upload bug. See `docs/session_context/session-107b-context.md`.

### P1 — Approvals UX (2026-03-16)
- **APPROVAL-001**: Batch select checkboxes on approvals page — port pattern from pending uploads (select all, floating action bar). File: `app/admin_routes.py`. Effort: ~1h. Source: Session 107 user feedback.
- **APPROVAL-002**: ~~Show submission timestamp on approval cards~~ — DONE (Session 107b). `_format_submitted_at()` renders relative time on each card.
- **APPROVAL-003**: ~~Auto-confirm identity on approve~~ — DONE (Session 107b). Checkbox "Also confirm this person" (default checked), wired to `registry.confirm_identity()`.
- **APPROVAL-004**: ~~Store annotation_id in rename history~~ — DONE (Session 107b). `rename_identity()` accepts optional `annotation_id` stored in event metadata.
- **APPROVAL-005**: ~~Person page suggestion provenance~~ — DONE (Session 107b). `_name_provenance_line()` shows who suggested + when approved (admin only).
- **APPROVAL-006**: Email digest/batching for approval notifications — currently sends N individual emails for N approvals. Needs PRD. Source: Session 107 user feedback.
- **APPROVAL-007**: ~~Anonymous pending upload auto-expiry~~ — DONE (Session 107b). Startup cleanup marks entries expired when staging dir gone + older than 24h.
- **APPROVAL-008**: Person page full audit trail — all name changes with actor + timestamp, not just approved suggestions. Effort: ~1h. Source: Session 107b prompt.
- **APPROVAL-009**: Approvals page consistent UX with pending uploads — select, action bar, keyboard shortcuts. Effort: ~1-2h. Source: Session 107b prompt.

### P2 — Session 106 User Triage (2026-03-16)
- **FB-004**: Consistent face crop ↔ source photo toggle across all views — currently some views show crop only, some show source photo. Need a consistent pattern (click to toggle, or always show both). File: multiple route files. Effort: ~2h. Source: Session 106 triage. See `docs/session_context/session-106-feedback.md`.
- **FB-005**: Raw internal IDs shown to users — identity cards display hex IDs like "4ffef472" or numbers like "3980" instead of "Unknown Person" or clean sequential labels. File: `app/main.py` identity card rendering. Effort: ~30 min. Source: Session 106 triage. See `docs/session_context/session-106-feedback.md`.
- **FB-009**: Compare search dropdown persists after person selection — after selecting a person (e.g., Morris Shane), the search dropdown and results list remain visible. Should collapse/clear after selection. File: `app/compare_routes.py`. Effort: ~20 min. Source: Session 106 triage. See `docs/session_context/session-106-feedback.md`.
- **FB-010**: Compare tool shows all communities — searches across ALL communities. No way to filter by community. At scale (hundreds of communities) this becomes unusable noise. Fix: default to current community, add community filter dropdown. File: `app/compare_routes.py`. Effort: ~1h. Source: Session 106 triage. See `docs/session_context/session-106-feedback.md`.
- **FB-012**: Compare tool UX doesn't help reach identification conclusions — tool shows data but doesn't guide user to a verdict. Consider: summary verdict, mutual match indicator, "likely same person" / "unlikely" with explanation. File: `app/compare_routes.py`. Effort: ~2h. Source: Session 106 triage. See `docs/session_context/session-106-feedback.md`.

### P1 — Session 100b Dogfood (2026-03-13)
- ~~**DOGFOOD-001**: Confirmed faces show "Needs review" on bbox overlap~~ FIXED (Session 100b) — show identity name for confirmed faces
- ~~**DOGFOOD-002**: Photo metadata save silently loses data~~ FIXED (Session 100b) — duplicate routes removed, page_routes.py with logging now active
- **DOGFOOD-003**: Person → photo flow can land on wrong photo — Examples: Rica Revah, Jacob Cohen. Needs investigation of photo_id resolution in person gallery. Source: Session 100 dogfood feedback.
- **DOGFOOD-004**: Photo overlays obscure caption/provenance text — Lower-left overlay covers inscriptions. Need below-image placement or dismissability. Source: Session 100 dogfood feedback.
- **DOGFOOD-005**: Confirmed-people filtering missing — Can't filter by GEDCOM link status, linked vs unlinked. Source: Session 100 dogfood feedback.
- **DOGFOOD-006**: Link Tree affordance awkward — Button easy to miss, #gedcom anchor unreliable. Source: Session 100 dogfood feedback.
- **DOGFOOD-007**: Dismissed/declined faces lack explicit state — UI doesn't communicate dismissed state clearly. Source: Session 100 dogfood feedback.
- **DOGFOOD-008**: Source provenance capture at upload too weak — Bulk Facebook imports need lower-friction URL attachment. Source: Session 100 dogfood feedback.
- **DOGFOOD-009**: Session 99 variant="session99" creates code duplication — Decision needed: keep or discard legacy. Source: Session 100b audit.

### P1 — Visual Confirmation Gate (DATA-011)
- **DATA-011**: Admin must see the actual face crop before confirming an identity. Currently possible to confirm orphan/wrong faces without visual verification. Fix: add a visual gate in the admin confirm workflow that renders the face crop and requires explicit approval. Source: Session 100b dogfood. Priority: P1.

### P1 — Data Integrity CI for CONFIRMED Identities (DATA-012)
- **DATA-012**: Automated test that every CONFIRMED identity's anchor_ids exist in both embeddings.npy and photo_index.json face_to_photo. Run in CI and pre-deploy. Prevents orphan face references from reaching CONFIRMED state. Source: Session 100b dogfood. Priority: P1.

### P1 — Contributor Activity View by Email (UX-061)
- **UX-061**: Admin needs to see all submissions from a specific contributor in one place. Currently no way to filter annotations/uploads by contributor email. Needed for follow-up conversations with testers. Fix: add contributor filter on /admin/approvals and /admin/audit, or dedicated /admin/contributors page. Source: Session 100d — Nolan couldn't find what lil_lover_52388@yahoo.com had submitted.

### P1 — Proposals Supabase Sync (DATA-013)
- **DATA-013**: Proposals are JSON-only (not in Supabase). No backup if Railway volume is lost. proposals.json was last generated 2026-03-10 with only 17 proposals. Fix: (1) Add proposals table to Supabase, (2) sync on generation, (3) add staleness warning in UI when proposals are >24h old. Source: Session 100d data integrity audit.

### P1 — Silent Supabase Sync Failures (DATA-014) — MOSTLY FIXED (Session 105/105b)
- **DATA-014**: Shadow writes now log at ERROR level. save_registry/save_photo_registry postgres paths use strict=True (synchronous). photo_faces written alongside photos. Remaining: registry.py history events and user action logging still have silent failures. Source: Session 100d audit, fixed Session 105/105b.

### P1 — Dead Sync Functions (DATA-015) — FIXED Session 105b-cont
- ~~**DATA-015**: `sync_birth_year_estimate()` and `sync_person_comment()` in supabase_data.py are defined but never called from any app route.~~ FIXED (Session 105b-cont) — `sync_birth_year_estimate()` wired into admin birth year accept route (`admin_routes.py`). `sync_person_comment()` wired into comment save path (`person_routes.py`). Structural tests verify both remain wired. Source: Session 100d data integrity audit.

### P1 — Proposal Regeneration After Upload (DATA-016)
- **DATA-016**: After new photos are uploaded and processed, proposals.json is NOT automatically regenerated. Admin must manually run `cluster_new_faces.py`. This means new uploads don't produce ML match suggestions until a manual step happens. Fix: auto-regenerate proposals after upload processing completes, or add a "Regenerate Proposals" button in admin UI. Source: Session 100d — proposals stale since March 10.

### P1 — Recently Confirmed View in Speed-Run (UX-067)
- **UX-067**: After confirming clusters in speed-run mode, there's no way to see what you just confirmed. Confirmed identities disappear from the queue and are mixed into the general People list. Need: "Recently Confirmed" section on the cluster review page showing the last N confirmations with undo capability. Source: Session 100d — Nolan confirmed proposals but couldn't find them afterward.

### P1 — Tree First-Load Performance (PERF-002)
- **PERF-002**: Family tree cold load is ~6.4s. Needs to feel instant. Profile D3 rendering, GEDCOM data fetch, and node count. Consider lazy loading branches or caching the initial render. Source: Session 100 Fox Family audit.

### P1 — Multi-Face Batch Tagging UX (UX-062)
- **UX-062**: Dense photos with 10+ faces require too many tiny clicks. No per-photo batch confirmation flow exists — each face must be tagged individually. Need: batch select faces on a photo, assign all to one identity, or confirm all detected groupings at once. Source: Session 100 Fox Family face tagging audit.

### P2 — Date Ordering Transparency (UX-060)
- **UX-060**: Users should understand why photos are ordered the way they are. Add sort indicator or explanation (e.g., "Sorted by upload date" label, or sort toggle). Source: Session 100 dogfood issue #16. Priority: P2.

### P2 — Fox Family Missing R2 Crops (CROP-001)
- **CROP-001**: Some Fox Family face crops show as grey boxes / "?" because the crop file was never uploaded to R2 during ingest. Root cause: R2 upload in background ingest may have failed silently, or crops were generated with a naming mismatch. Fix: audit missing crops, regenerate from raw photos, upload to R2. onerror fallback added in Session 100d-cont. Source: Session 100c assessment.

### P2 — Speed-Run Progress Count Instability (UX-063)
- ~~**UX-063**: Speed-run progress bar shows different totals (222, 30, 251) as state changes shift the cluster pool.~~ FIXED (Session 100f) — replaced with cumulative progress counter ("5 confirmed / 2 skipped / 1 rejected / 214 remaining"). Total snapshotted on page load.

### Session 100e Fox Family Triage Feedback (FB-1 through FB-21)

- ~~**FB-1**: Can't see all faces in cluster — "+36 more" overflow hides most faces~~ FIXED (Session 100f) — all faces shown in scrollable grid, no cap
- ~~**FB-2**: Crops not clickable to source photo~~ FIXED (Session 100f) — each crop links to source photo in new tab
- ~~**FB-3**: No way to name or GEDCOM-link from speed-run~~ FIXED (Session 100f) — post-confirm enrichment panel with name input and GEDCOM link button
- ~~**FB-4**: Workflow unclear — no guidance for new users~~ FIXED (Session 100f) — instructional text added at top of speed-run and batch pages
- ~~**FB-5**: No merge capability in speed-run~~ FIXED (Session 100f) — merge search typeahead in post-confirm enrichment panel
- **FB-6**: Age-based cluster splitting — clusters with mixed ages need splitting before confirm. ML problem, requires PRD-038 Phase 5 (more Fox-family labels + slice gate data). Source: Session 100e triage.
- ~~**FB-7**: Speed-run workflow unclear~~ FIXED (Session 100f) — same as FB-4, workflow guide added
- **FB-8**: Keyboard accessibility beyond Y/N/S/D — Tab navigation, screen reader labels needed for non-keyboard-native users. Source: Session 100e triage. BACKLOG: UX-068.
- ~~**FB-9**: Confirm (Y) very slow response — possible double-accept~~ FIXED (Session 100f) — 300ms Y key debounce + next-card pre-fetch
- ~~**FB-10**: No history of previous actions in speed-run~~ FIXED (Session 100f) — recent actions sidebar showing last 10 actions with undo
- **FB-11**: PRD-038 longitudinal reranker not wired into clustering — rollout gates closed pending more labeled data. Not actionable until Phase 5 evidence collected. Source: Session 100e triage.
- ~~**FB-12**: Face crops too small, too much wasted space~~ FIXED (Session 100f) — crops sized to 112px in speed-run, 80px minimum in batch grid
- ~~**FB-13**: Speed-run confirm-only flow is low value — batch select is faster~~ FIXED (Session 100f) — batch cluster validation page shipped (PRD-040)
- ~~**FB-14**: Counter going DOWN is confusing — no sense of progress~~ FIXED (Session 100f) — cumulative progress counter with snapshot total
- **FB-15**: Can't verify potential false positive without source photo context — clickable crops (FB-2) partially addresses. Full source photo preview panel deferred. Source: Session 100e triage. BACKLOG: UX-069.
- ~~**FB-16**: Unknown person — unclear what to do~~ FIXED (Session 100f) — workflow guide text explains confirm/reject/skip/dismiss
- ~~**FB-17**: Still way too slow — needs to feel instantaneous~~ FIXED (Session 100f) — next-card pre-fetch via hidden HTMX request + 300ms debounce
- **FB-18**: No visual feedback on action — did it work? — optimistic UI pre-fetch helps but full loading skeleton deferred. Source: Session 100e triage. BACKLOG: UX-070.
- ~~**FB-19**: Undo not discoverable — Z exists but unclear~~ FIXED (Session 100f) — undo banner with full context ("Undo: Confirmed Person X — N faces (Z)")
- **FB-20**: Optimistic UI for instant feedback — pre-fetch implemented, full optimistic pattern (slide animation, server confirmation) deferred. Source: Session 100e triage. BACKLOG: UX-071.
- **FB-21**: Design for real users (Claude Benatar, community power users) — workflow guides added (FB-4/7/16). Full Benatar-oriented UX audit deferred. Source: Session 100e triage. BACKLOG: UX-072.

### P1 — Fox Triage Feedback (FB-100 through FB-119) — 2026-03-14
See `docs/feedback/2026-03-14-fox-triage-feedback.md` for full details. P1 items:
- **FB-100**: No cross-community badge on speed-run suggestions (extends COMMUNITY-014)
- **FB-103**: Merge from speed-run silently fails / no confirmation
- **FB-104**: Enrichment flow order wrong — should be merge → name → GEDCOM, not name → merge
- **FB-105**: Performance very slow on merge/similar/rename (related to PERF-002)
- **FB-106**: Speed-run person links go to public page instead of admin
- **FB-110**: No GEDCOM linking from speed-run enrichment panel
- **FB-113**: "Under Review" badge contradicts CONFIRMED state on public person page

P2 items: FB-101, 102, 107, 108, 109, 111, 114, 115, 116, 117. See feedback doc for details.

### P2 — Speed-Run Source Photo Preview (UX-069)
- **UX-069**: Full source photo preview panel in speed-run for verifying false positives. Clickable crops (FB-2) partially addresses but hover-to-preview or inline source photo would be better. Source: Session 100e FB-15.

### P2 — Speed-Run Processing Indicator (UX-070)
- **UX-070**: Full loading skeleton / processing indicator for speed-run actions. Pre-fetch helps but visual feedback that an action was processed is still weak. Source: Session 100e FB-18.

### P2 — Speed-Run Optimistic UI (UX-071)
- **UX-071**: Full optimistic UI pattern — slide current card out immediately on action, show pre-fetched next card, confirm server-side in background, revert on failure. Source: Session 100e FB-20.

### P2 — Speed-Run Accessibility (UX-068)
- **UX-068**: Keyboard accessibility beyond Y/N/S/D — Tab navigation between cards, screen reader labels, focus management. Source: Session 100e FB-8.

### P2 — Real User Design Audit (UX-072)
- **UX-072**: Full UX audit from the perspective of non-technical users (Claude Benatar, community power users starting new archives). Self-evident workflows, not just keyboard shortcuts. Source: Session 100e FB-21.

### P1 — Data Integrity CI Test for CONFIRMED Faces (PERF-003)
- **PERF-003**: anchor_ids on CONFIRMED identities must reference valid face_ids in both embeddings.npy and photo_index.json. Add a CI test that validates this invariant on every commit — broken anchors cause silent face display failures. Source: Lesson 134, Session 100 audit. Priority: P1.

### P1 — Tree First-Load Profiling (PERF-004)
- **PERF-004**: Tree page first-load is ~6.4s — need to profile and identify the bottleneck (Railway cold start? DOM size? Supabase GEDCOM query? D3 rendering?). Related to PERF-002 but focused on diagnosis rather than solution. Source: Session 100 audit. Priority: P1.

### P1 — Per-Photo Multi-Face Batch Tagging (UX-073)
- **UX-073**: Holocaust collage and similar dense photos have 11+ faces requiring individual tagging. Need a per-photo batch confirm flow where admin can see all detected faces on a single photo and confirm/name them in one pass. Complements UX-062 (general batch tagging) with photo-centric workflow. Source: Session 100 audit. Priority: P1.

### P2 — Correct-Date Route Duplication (UX-074)
- **UX-074**: Two routes handle the same date correction POST, creating ambiguity about which is canonical. Consolidate into a single route. Source: Session 100b-cont. Priority: P2.

### P2 — Face Cards Tiny Click Targets on Dense Photos (UX-075)
- **UX-075**: Face cards on photos with many detected faces have very small click targets, making identification difficult on mobile and imprecise on desktop. Need minimum touch target size (44x44px per WCAG) or zoom-on-hover. Source: Face tagging audit. Priority: P2.

### P2 — Speed-Run Reject Doesn't Visibly Advance (UX-076)
- **UX-076**: Speed-run reject fires undo banner correctly ("Rejected") but the card doesn't visibly advance to the next cluster — appears unchanged to the user. Confirm (Y) and Skip (S) advance correctly. Source: Session 100g browser verification. Priority: P2.

- **UX-077**: Speed-run progress counter format — 100f assessment documents cumulative format ("5 confirmed / 2 skipped / 1 rejected / 214 remaining") but production shows simple "29 clusters reviewed" count. Verify whether detailed format activates only during active session or if implementation doesn't match spec. Source: Session 100g browser verification. Priority: P2.

### P2 — Solomon Galante Empty Anchor IDs (DATA-017)
- **DATA-017**: Identity for Solomon "Solly" Galante exists but has empty anchor_ids — no displayable face. Needs investigation: was the face detached? Is there a merge chain issue? Source: Session 100b-cont3 assessment.

### P0 — Dangling Merge References (DATA-021) — DONE Session 133
- ~~**DATA-021**: 691 identities had `merged_into` pointing to non-existent targets.~~ FIXED (Session 133, 2026-03-22) — All 691 dangling merges resolved: re-pointed to final active targets or un-merged. Audit: 0 dangling. Source: `docs/session_context/session-133-dangling-merge-resolution.md`.

### P0 — Merged Identities Retaining Faces (DATA-022) — DONE Session 133
- ~~**DATA-022**: 1,858 merged identities still held anchor_ids/candidate_ids.~~ FIXED (Session 133, 2026-03-22) — All 1,858 face transfers completed. Audit: 0 merged retaining faces. Source: Session 133 data resolution.

### P1 — Orphaned Faces (DATA-023) — DONE Session 133
- ~~**DATA-023**: 212 faces in photo_faces not claimed by any active identity.~~ FIXED (Session 133, 2026-03-22) — All 212 orphaned faces resolved. Audit: 0 orphaned. Source: Session 133 data resolution.

### P1 — Multi-Claimed Faces (DATA-024) — DONE Session 133
- ~~**DATA-024**: 695 multi-claimed faces (3 original + 692 secondary from repair).~~ FIXED (Session 133, 2026-03-22) — All multi-claimed faces resolved. CONFIRMED identity wins. Audit: 0 multi-claimed. Source: Session 133 data resolution.

### P1 — Ghost Faces in CONFIRMED (DATA-025) — DONE Session 133
- ~~**DATA-025**: Netanel Menashe had 2 phantom anchor_ids.~~ FIXED (Session 133, 2026-03-22) — Ghost faces removed. Audit: 0 ghost faces. Source: Session 133 data resolution.

### P2 — Worktree Hook Scoping (HARNESS-001) — DONE Session 133
- ~~**HARNESS-001**: `pre-work-clear-gate.sh` worktree counter path shared across main and worktrees.~~ FIXED (Session 133, 2026-03-22) — derive path from `git rev-parse --show-toplevel`.

### P2 — Admin vs Share Mode Distinction (UX-064)
- **UX-064**: No deliberate product distinction between admin workstation mode and public share/contributor mode. The same sidebar shows different items per role, but the overall mode is not communicated clearly. Non-admin users may not understand they're in a limited view. Source: Session 100 Fox Family audit.

### P2 — Upload to Tree Workflow Fragmentation (UX-065)
- **UX-065**: No fluid navigation between upload review → identify → person → tree → back. Admin workflow requires jumping between disconnected pages. Need: breadcrumb trail or "next step" prompts that guide through the review pipeline. Source: Session 100 Fox Family audit.

### P2 — Date/Enrichment Transparency (UX-066)
- **UX-066**: Users can't tell if Gemini date estimation or GEDCOM enrichment has been run on a photo. "Earliest" sort feels untrustworthy without knowing the data source. Fix: show enrichment status badges on photo cards. Source: Session 100 Fox Family audit.

### P0 — Blocks Core Workflow
- ~~**UX-036**: Merge button 404~~ FIXED (Session 49D)
- ~~**UX-070-072**: Name These Faces broken on /photo/ pages~~ FIXED (Session 49D)
- ~~**UX-044/052**: Compare/Estimate upload messaging~~ FIXED (Session 49D/49E)

### P1 — Significant Friction
- ~~**UX-103**: Full-bleed photo view has no CTAs, overlays, or metadata~~ FIXED (Session 68)
- ~~**UX-037**: Merge direction unintuitive~~ FIXED (Session 86) — hx_confirm on all merge buttons with both identity names
- ~~**UX-038**: Operations on merged-away IDs return 200 silently~~ FIXED (Session 86b) — POST guards with HX-Redirect to canonical
- ~~**UX-039**: No admin controls on /person/ page~~ FIXED (Session 86) — inline rename, confirm/skip/reject, merge search
- **UX-042**: /identify/{id} shareable page has no link to source photo (critical for community onboarding)
- **UX-045-046**: No loading indicator + no auto-scroll on compare upload results
- ~~**UX-053**: Estimate upload: no photo preview~~ FIXED (Session 86b)
- **UX-054-055**: Estimate upload: no loading indicator, no auto-scroll
- ~~**UX-056**: Estimate upload: no CTAs (dead end)~~ FIXED (Session 86b)
- ~~**UX-057**: Estimate upload: file input doesn't reset~~ FIXED (Session 86b)
- **UX-080**: 404 page unstyled — Tailwind not loading
- **UX-081**: About page missing navbar
- **UX-092**: Birth year Save Edit race condition (click interference)

### P1 — From Session 69 UX Review
- ~~**UX-108**: "Heritage Archive" subtitle fails WCAG AA contrast~~ FIXED (Session 70)
- ~~**UX-109**: "To Review" color inconsistent — amber vs blue~~ FIXED (Session 70)

### P2 — From Session 69 UX Review
- ~~**UX-110**: Discovery card identity names truncated at 120px~~ FIXED (Session 70, 200px + tooltips)
- ~~**UX-111**: Discovery confidence badge no tooltip~~ FIXED (Session 70)
- ~~**UX-112**: "Confirm as {name}" button overflow~~ FIXED (Session 70, truncation + tooltip)
- ~~**UX-113**: Discovery empty state blank div~~ FIXED (Session 70, "All discoveries reviewed!")

### P2 — From Session 70
- **UX-114**: Collection dropdown `onfocus="this.select()"` is fragile — keyboard nav doesn't trigger onfocus. Replace with placeholder text or proper select component. Source: Session 69 BUG-3 fix fragility.

### P2 — From Session 67 UX Review
- ~~**UX-104**: Compare "Compare Selected Faces" button disabled state~~ VERIFIED (Session 70, already implemented)
- ~~**UX-105**: Missing "Help Identify" CTA for all-unidentified photos~~ FIXED (Session 70, amber styling)
- **UX-106**: Inconsistent contribution CTA phrasing ("Do you know?" vs "Can you help?")
- **UX-107**: "Identified" badge on person page has no tooltip or explanation

### COMPARE-002: Real-Time Compare Upload (Concrete Plan, AD-187)
- **Status**: DEFERRED — blocked by AD-007 (no ML deps in production)
- **What works now**: Archive-face comparison (pre-computed embeddings). Upload queues to R2 for batch.
- **What's needed**: GPU on Railway OR ONNX export of InsightFace compatible with PFE embeddings
- **Estimated effort**: 2-3 sessions once blocker clears
- **Steps**: (1) Export InsightFace to ONNX, (2) Add onnxruntime-cpu to production, (3) Single-face inference on upload, (4) Cosine distance vs cached embeddings
- **Trigger**: Railway GPU support announcement OR compatible lightweight model

### Deferred from Earlier Audits (Medium/Low)
- **M2**: Compare file input lacks preview feedback
- **L1**: Login inputs missing `autocomplete` attribute
- **L2**: Tailwind CDN development warning
- **L3**: Landing stats counter shows 0 before scroll
- **Pre-existing**: `test_nav_consistency` `/map` state pollution (passes in isolation)

Full tracker: [docs/ux_audit/UX_ISSUE_TRACKER.md](../docs/ux_audit/UX_ISSUE_TRACKER.md) — 100 issues total

### Session 95 Post-Ship (Nolan Feedback, 2026-03-09)

- **ROUTE-001: Deprecate /facecompare → redirect to /tools/compare** — ~~`/facecompare` redirects needed.~~ **DONE** (post-Session 95). 301 redirects from `/facecompare` → `/tools/compare` and `/facecompare/result/{id}` → `/compare/result/{id}`. Step 2 remaining: remove `match_facecompare_routes.py` once confirmed no external links depend on API endpoints. Source: Nolan feedback post-Session 95.

- **TOOLS-005: Estimate v2 — GEDCOM upload + text context + geography retry** — Allow users to upload a GEDCOM file or provide additional text context to enrich the Gemini date estimation prompt. Add a "Refine with more info" button on results page that accepts geography hints for retry. Builds on existing enrichment pipeline (`rhodesli_ml/enrichment/`). **Priority: P2** — v2 iteration on `/tools/estimate`. Source: Nolan feedback post-Session 95. See also: PRD-034 (`docs/prds/034_standalone_tool_suite.md`).

- **TOOLS-006: Self-service archive creation (community upload onboarding)** — Enable non-admin users to create their own community archive and upload photos. **PRD: `docs/prds/060_self_service_archive.md`**. Builds on WORKSPACE-001 (`create_personal_archive()` in `app/supabase_data.py`). **Priority: P2** — key to growth beyond admin-managed communities. Source: Nolan feedback post-Session 95. See also: PRD-035, PRD-036.
  - **TOOLS-006a**: Create Archive flow — CTA on landing page, name/description form, community row creation, redirect to empty dashboard. (v1, 1 session)
  - **TOOLS-006b**: Upload to own archive — reuse upload UI scoped to archive owner, R2 prefix per archive, ML pipeline runs automatically. (v1, 1-2 sessions)
  - **TOOLS-006c**: Share archive — privacy toggle (private/unlisted), shareable URL, non-owner read-only view. (v1, 1 session)
  - **TOOLS-006d**: Archive intelligence — date estimation, clustering triage, invite links with roles. (v1.1, 2 sessions)
  - **TOOLS-006e**: Archive settings — rename, description, delete, rate limits (3 archives/user, 500 photos/archive). (v1.1, 1 session)

- **TOOLS-007: Deep Comparison (Gemini-augmented face analysis)** — When ML face comparison is inconclusive (distance > 1.10), let users request a "Deep Analysis" where they provide contextual information (names, dates, locations, relationships) and Gemini performs forensic-style analysis combining visual features with historical context. Prototype in Session 104: Gemini 3.1 Pro scored 8.5/10 confidence on a pair ML scored 1.27 (false negative due to hat/glasses occlusion). Cost: <$0.01 per comparison. Workflow: Upload two photos → ML comparison → "Deep Analysis" button → user context form → Gemini forensic report → shareable result. **Priority: P1** — differentiating feature for heritage archives, proven effective. Source: Nolan idea Session 104. See: `docs/user_feedback/robert_mattatia_gemini_comparison_104.md`.

- **TOOLS-008: ML vs Gemini reliability research** — Systematic comparison of InsightFace embedding distance vs Gemini visual analysis for historical photo matching. Need to understand: (1) when does each method fail? (2) what's the false positive/negative rate for each? (3) can they be combined into a hybrid confidence score? (4) what does the literature say about LLM-based face comparison vs traditional embeddings? Session 104 showed Gemini succeeds where ML fails (occlusion), but we don't know if Gemini has higher false positive rates. **Priority: P2** — informs TOOLS-007 design. Source: Nolan feedback Session 104.

- **OBS-002: Contributor action logging** — Need end-to-end logging to reconstruct exactly what a contributor did in the app. Gaps: Compare tool uploads, page navigation, upload flow steps, error encounters. Currently only log_user_action covers admin actions. Need: PostHog event tracking for contributor flows (compare upload, upload page, approval status checks). **Priority: P1** — cannot iterate on Claude Benatar's feedback without knowing what he actually did. Source: Nolan feedback Session 104.

- **UPLOAD-001: Bulk photo import (Google Drive / local folder)** — User has 636 photos from Uncle Charlie (Fox family, digitized by cousin David) in Google Drive + Google Photos. Current web upload caps at 200 files per batch. Common use case: scanning services digitize entire collections as small JPGs (~5MB each). **Options**: (A) Local pipeline — download to folder, run `core.ingest_inbox` in batches, upload to R2, push to production. (B) Web upload in 3-4 batches of 200. (C) Google Drive API integration — paste shared folder link, app fetches + processes. Option A is fastest for immediate need. Option C is the long-term product feature for community self-service. **Priority: P1** — blocks Fox Family archive population. **Immediate action**: Run local pipeline for Charlie Fox photos. **Future**: Build Google Drive import as part of TOOLS-006. Source: Nolan feedback Session 96.

- **COMMUNITY-001: Community data scoping (PRD-035 Phase 1 gap)** — ~~Session 95 shipped community middleware but did NOT scope the actual data.~~ **PARTIALLY FIXED (Session 96)**: Photos section, sidebar counts (upload page), and admin bar now community-scoped. **Remaining gaps**: About page shows Rhodes-specific content when accessed from Fox Family sidebar (`/about` hardcodes Rhodes history). `/tools/estimate` photo picker shows Rhodes photos (by design — tools are cross-community). **Status: ~70% DONE**. Source: Nolan feedback post-Session 95, fixed Session 96.

- **COMMUNITY-002: Workspace switcher UX** — Admin users who manage multiple communities need a way to switch between them from within the app. Like Slack's workspace sidebar or Notion's workspace dropdown. Should show in the sidebar/nav: current workspace name + dropdown to switch. Notifications should be cross-workspace (user-level, not community-level). **Priority: P1** — blocks practical multi-community admin workflow. Source: Nolan feedback post-Session 95. See: PRD-035 (`docs/prds/035_multi_community_platform.md`).

### ~~P2 — Touch Targets Below 44px (UX-AUDIT-001)~~ DONE Session 127
- ~~Cluster review status badges `px-2 py-0.5` (16px height) — should be `py-1` minimum.~~ Fixed: 10 badges py-0.5→py-1.
- ~~Engagement routes pagination `px-2 py-1` (28px height).~~ Fixed: px-3 py-1.5.

### ~~P2 — SVG Accessibility Labels (UX-AUDIT-002)~~ DONE Session 127
- ~~~20 SVG icon elements across tools_routes, main.py, discoveries_routes lack `aria-label`.~~ Fixed: 33 aria attributes added.

### P3 — SQL Indexes Execution (OPS-126-001)
- `/api/admin/run-migrations` endpoint uses `exec_sql` RPC which doesn't exist on Supabase. Need to create indexes via **Supabase SQL Editor** manually, or create the `exec_sql` function first. Source: Session 126 Phase 0, Session 127 Phase 0.

### P1 — CSRF Protection (SEC-127-001)
- No CSRF tokens on any POST route. All state-changing requests rely solely on session cookies. Partial mitigation: SameSite=Strict. Full fix: CSRF middleware or Origin/Referer header check. Source: Session 127 security audit.

### P2 — Public Upload Rate Limiting (SEC-127-002)
- 6 public upload endpoints (`/api/compare/upload`, `/api/estimate/upload`, etc.) accept file uploads with no rate limiting. Can be abused for storage DOS. Source: Session 127 security audit.

### P3 — Duplicate Route Definitions (SEC-127-003)
- 3 duplicate routes across browse_routes.py/identity_routes.py/page_routes.py/photo_routes.py. Winner depends on import order. Source: Session 127 audit dead code section.

### P3 — Dead Code Cleanup (DEAD-127-001)
- `compare_v2_routes.py` — entire file is 501 stubs. `app/audit_notes.md` and `app/ui_spec.md` should be in `docs/`. Stale sys.path insertion. Source: Session 127 audit.

---

## Recent Sessions (v0.79.1 — 2026-02-28)

- **Session 77** (v0.79.1): Compare Rebuild Follow-up. Pair compare enriched with cross-photo face summaries and archive best-hit matches (AD-181). Compare uploads auto-queued to admin pending review (AD-182). Golden test suite in tests/test_compare.py. ~3752 total.

- **Session 76a** (v0.79.0): Auto-Clustering + Discoveries Redesign + Face Cards. Two-tier auto-clustering pipeline (AD-179). Discovery log as ML audit trail. Discoveries page two-tier layout. Browse cards face-dominant (200px min). Backfill: 0 Tier 1, 7 Tier 2, 652 no match. 15 new tests + 4 regression fixes. ~3742 total.

- **Session 65d** (v0.71.0): Disk Space Fix + GEDCOM Versioning + Harness. Disk: .dockerignore saves ~400MB, startup cleanup, backup pruning (AD-162). All 3 uploads verified in Chrome browser. GEDCOM temporal versioning: version tracking, field-level diffs, enrichment queue, current_* views (AD-163). Stop hook + enhanced eval script. 30 new tests. ~3553 total.
- **Session 65c** (v0.70.0): Upload Fix (MANDATORY) + Verification Sweep + Harness. Root cause: subprocess OOM from double model loading (AD-161). Fix: thread shares hybrid models. All 3 upload surfaces verified in production. GEDCOM linking verified end-to-end (6/6 PASS). Harness: assessment mandate, prompt template, eval script. ~3475 tests.
- **Session 65b** (v0.69.0): GEDCOM Linking UX + Enrichment Fix. Production verification (5/6 PASS). GEDCOM ↔ Identity linking with fuzzy Sephardic search (AD-160). Enrichment pipeline: first_order variant for full family context (AD-159 fix). API call logging: gemini_config + response_summary now populated. 28 new tests. 3521 total.
- **Session 65a** (v0.68.0): Upload Fix + Compare Overhaul + UX Polish. Upload subprocess death detection + timeout. Two-photo face comparison (/compare/pair). Face overlay toggle. Prompt fidelity audit (AD-159). 24 new tests. ~3493 total.
- **Session 64** (v0.67.0): Verify, Migrate, Harden. Harness hardening (5 skills, 3 rules, 3 hooks). Face alignment → Supabase. gemini_api_calls tracking. Centralized model config. Combined pipeline. Calibrated scores in UI. Recalibration hooks wired. AD-152. ~50 new tests. ~3450 total.
- **Session 63** (v0.66.0): Close the Gaps, Calibrate, Re-Run. Real photo face alignment (3/3 pass). GEDCOM Supabase import (21,809 individuals, 145,574 relationships). Similarity calibration (AUC=0.9577, 348 pairs). Recalibration hooks. AD-149/150/151. 29 new ML tests. ~3402 total.
- **Sessions 57-62** (v0.59.0-v0.65.0): CORAL production, MLflow, Face Compare Tier 1, Supabase migration, Gemini refinement, SSE upload, face alignment. See [docs/roadmap/SESSION_HISTORY.md](../docs/roadmap/SESSION_HISTORY.md).
- **Sessions 49B-56** (v0.55-v0.58): Similarity calibration, ONNX serving, landing page refresh, UX fixes, GEDCOM import. See [docs/roadmap/SESSION_HISTORY.md](../docs/roadmap/SESSION_HISTORY.md).

---

## Session 78 Outstanding Items (2026-02-28)

### GEDCOM Sync Follow-up
- [ ] **GEDCOM-007: Verify production tree count after deploy** — Local data/relationships.json has ~1,019 relationships (19 UUID + 1,000 GEDCOM). Supabase may only have the 19 UUID ones. After Session 78 deploy, verify /tree shows ~718 people, not just 24 confirmed identities. Source: docs/session_context/session-78-context.md.

### Compare Full Rebuild
- [ ] **COMPARE-001: Complete compare UX rebuild** — Session 77 (Codex) implemented ~25% of the original 8-phase compare prompt: archive context + auto-queue + golden tests. Remaining: full UX redesign of compare flow, upload pipeline reliability, mobile optimization, standalone compare product vision. Source: docs/session_context/session-78-context.md.
- [x] **FB-013: Compare button in Similar Identities broken** — DONE (Session 108b). Fixed: added compare_modal() to person page.
- [x] **FB-014: Photo Context modal missing "View Photo" link** — DONE (Session 108b). Fixed: renamed "Public Page" to "View Photo", made prominent.
- [x] **FB-015: Sidebar search doesn't find photos by filename** — DONE (Session 108b). Fixed: /api/search now searches photo filenames too.
- [ ] **COMPARE-002: Community-scoped compare with archive-add fallback** — "Find this person" workflow: upload reference photo → match against community faces → show matches with confidence → if not found, offer to add to archive. Triggered by David Fox/James Fields use case (Session 108). Depends on TOOLS-002 (ML service) or could work with existing on-device ML. See: docs/session_context/session-108-ux-brief.md, TOOLS-003.

### Route Error Investigation
- [ ] **BUG-004: Verify /connect and /map stability** — Both routes had 500 errors in earlier sessions (Sessions 40-41). /map depends on PhotoRegistry.get_photo() and geocoded data. /connect depends on D3.js social graph. Verify both return 200 in production after deploy, check for ISEs under edge cases (missing data, bad IDs). Source: Session 78 Track 7 prompt.

### Cross-Batch Clustering (PRD-049, Session 108 analysis)
- [ ] **CLUSTER-001: Cross-batch matching core** — New `core/cross_batch_matching.py`. Compare new faces against ALL existing identities (not just CONFIRMED). Community-scoped, co-occurrence-aware. Source: PRD-049, Session 108 clustering analysis.
- [ ] **CLUSTER-002: Wire cross-batch into upload pipeline** — After within-batch grouping in `_background_ingest()`, run cross-batch matching. Write proposals to ml_proposals + proposals.json. Source: PRD-049 Phase 2.
- [ ] **CLUSTER-003: Wire cross-batch into admin recluster** — `/api/admin/recluster` triggers cross-batch for ALL INBOX faces. Source: PRD-049 Phase 3.
- [ ] **CLUSTER-004: Post-confirm re-matching** — After confirming an identity, re-run proposals against that new confirmed anchor. Source: PRD-049 Phase 4.
- [ ] **CLUSTER-005: Upload match notifications** — Notify uploader when their photos match existing people. In-app notification + optional email via Resend. Source: PRD-049.
- [ ] **CLUSTER-006: Merge monitoring dashboard** — Flag identities with high internal face variance, undo rate tracking, identities with 10+ faces. Source: Session 108 user feedback.

### Cluster Quality Concerns (Session 113)
- [x] **CLUSTER-QUALITY-001: Harry Fox cluster — RESOLVED** — Dayton photos ARE Harry. ML distances closer to Albert are explained by genuine sibling resemblance (confirmed by David Fox: "Resembles Poppy"). Nolan dated photos via Charlie's age and compared against Albert photos from same era — doesn't match Albert. This is an ML boundary (siblings indistinguishable by embeddings), not a cluster error. See `docs/session_context/investigation-4063-harry-fox.md`.

### Per-Identity Adaptive Thresholds
- [ ] **ML-098: Per-identity adaptive thresholds for auto-clustering** — Current auto-clustering uses global thresholds (Tier 1 < 0.85, Tier 2 < 1.10). Per-identity thresholds based on within-cluster distance variance could improve precision. Big Leon's within-cluster max may exceed 1.10, meaning Tier 2 misses valid matches for high-variance identities. Requires per-identity distance stats from threshold analysis. Source: AD-179, docs/prds/024_auto_clustering.md "Out of Scope".

---

## Session 60B Findings (2026-02-22)

### ML — Progressive Refinement Completion (P1)
- [x] **ML-090: Fix enriched prompt gap** — DONE (Session 61). `call_gemini()` now accepts `prompt` parameter, `run_refinement()` passes enriched prompt. AD-139.
- [ ] **ML-091: Real 3-photo validation** — Run refinement on top photo (inbox_b5e8a89e_9, 19 facts, existing label 1950s, birth year math says 1940s). ~$0.10.
- [ ] **ML-092: Results-to-web bridge** — Script/endpoint to merge refinement_results.json into date_labels.json for admin review. Currently no connection to web app.
- [ ] **ML-093: Full 41-photo batch run** — After prompt gap fixed and validated. ~$1.31.
- [x] **ML-094: Write AD-136/137/138** — DONE (Session 61). AD-139-142 also added. See ALGORITHMIC_DECISIONS.md.
- [ ] **ML-095: CORAL retroactive run** — Run local model on all 271 photos, compare to Gemini labels. Free independent validation.

### ML — Longitudinal Face Modeling (P1) — PRD-038 | Session 97 foundation shipped
- [x] **Phase 0: Eval repair + scorer-path unification** — Mixed-schema eval scripts repaired, the golden set rebuilt, and `core/auto_cluster.py` plus `scripts/cluster_new_faces.py` now share one scorer core. See AD-217, `docs/prds/SDD-038_longitudinal_face_modeling.md`.
- [x] **ML-110: Quality-aware prototype scoring** — Bare best-linkage has been replaced by a prototype-bank scorer and offline prototype report. See AD-217, AD-220.
- [x] **ML-111: Multifeature reranker** — Temporal, quality, kinship-risk, and community features now flow into the shadow reranker. Rollout gate remains closed pending stronger slice wins. See AD-217, AD-220.
- [x] **ML-112: Active learning in review UX** — Uncertain-pair labeling now lives in the review surface with diversity caps, reversible labels, and audit trail coverage. See AD-221.
- [x] **ML-113: Longitudinal feature builder** — Year-gap, age compatibility, prototype spread, and identity-span style features are in the shadow reranker path. See AD-217, AD-220.
- [x] **ML-114: Adapter / LoRA experiment** — Gated adapter experiment harness shipped; rollout remains blocked until slice evidence improves. See AD-222.
- [x] **ML-115: Local recalibration hygiene** — Production hooks are write-only; local recalibration is explicit, tested, and status-visible. See AD-219.
- [x] **ML-116: Historical decade stratification superseded** — The old "best face per decade" idea is retired in favor of the prototype-bank approach.
- [ ] **ML-117: Rollout gate tuning with fresh Fox-family labels** — Re-run Phase 2 and Phase 4 after more confirmed life-stage examples land in the app.
- [ ] **ML-118: Prompt/state lineage migration rollout** — Apply `prompt_manifests`, `calibration_pairs`, and related lineage schema changes in Supabase and expand coverage across remaining Gemini callers.
- [ ] **ML-119: State-event coverage matrix** — Build the cross-app mutation/logging matrix so every significant app state transition is replayable and attributable.
- [ ] **ML-SCALE-001: Queued cloud extraction trigger plan** — Move offline scoring / retraining to queued cloud workers when local runtime, new-face volume, identity/embedding scale, or admin-concurrency thresholds justify it. See AD-217, `docs/architecture/ML_SERVICE.md`.
- **Context**: Nolan noted that Roland Fox has many photos across life stages (Fox Family collection). Current multi-anchor best-linkage helps (more anchors = better min-distance) but we're leaving improvement on the table. Google Photos does temporal clustering, active learning, metadata fusion. See research in session-96e-cont6 assessment.

### UX Improvements (from Production Review)
- [ ] **UX-130: Cluster splitting UI (P1)** — No way to break up a contaminated cluster in the app. Siblings get grouped together (automatically or via accidental merge) and unmerging requires manual face-by-face detach + reassignment. Core Google Photos pain point that motivated building Rhodesli. Needs PRD. Operations needed: select faces → "Move to new identity" or "Move to existing identity", with side-by-side comparison and audit trail. Discovered during Person 4063 investigation (Albert+Harry Fox faces in same cluster). Source: `docs/session_context/investigation-4063-harry-fox.md`, memory `feedback_cluster_splitting_ux.md`.
- [ ] **UX-131: In-app identity comparison tool (P2)** — Admin should be able to compare Person X to Person Y with distance matrix, centroid comparison, co-occurrence analysis, and Gemini second opinion — all from the UI. Currently requires CLI scripts and manual embedding sync. Source: Person 2491 vs Harry Fox investigation, memory `feedback_comparison_workflow.md`.
- [ ] **UX-120: Help Identify mode for non-admin users (P1)** — Primary community use case requires admin intervention. Let logged-in users suggest names for unidentified faces → admin approval queue. See `docs/session_logs/session_60b_ux_review.md`.
- [ ] **UX-121: Contribution instructions page (P2)** — /contribute page explaining: how to identify faces, submit photos, report errors. Community members arrive from Facebook links.
- [ ] **UX-122: Person page family context (P2)** — 19 relationships exist in data but aren't visible. Show family connections, timeline of appearances.
- [ ] **UX-123: Mobile photo overlay readability (P2)** — Photos with 12+ faces have overlapping labels. CSS media query for reduced label size or tap-to-show.
- [ ] **UX-124: People page search/filter (P2)** — No search input on /people page.

### Face Alignment (Session 62)
- [-] **FA-001: Batch face alignment for all 271 photos** — 127/271 aligned (Session 63/64). 144 rate-limited, retry ready: `python scripts/run_combined_pipeline.py --retry-failed results/batch_alignment_20260223_023456.json`
- [x] **FA-002: Face alignment + GEDCOM context integration** — DONE (Session 64). Combined pipeline includes GEDCOM curated context. `scripts/run_combined_pipeline.py` with `--no-gedcom` flag to disable.
- [ ] **FA-003: Mobile UI refinement for face description cards** — Cards may overlap on small screens with many faces. Needs CSS media queries. Source: Session 62 prompt 6B.
- [ ] **FA-004: Auto-trigger face alignment on new photo upload** — After upload + face detection, auto-run alignment if GEMINI_API_KEY available. Source: Session 62 prompt 6B.
- [x] **FA-005: Production test face alignment** — DONE (Session 63). 3 photos tested, 100% success, $0.03. Source: Session 62 Phase 5 deferred.

### GEDCOM Integration (Session 61C, AD-147/148)
- [x] **GEDCOM-001: Supabase GEDCOM tables** — DONE (Session 63). 4 tables created via psycopg2: gedcom_individuals (21,809), gedcom_events (40,140), gedcom_relationships (145,574), gedcom_face_links (61). Source: Session 61C, AD-147/148.
- [x] **GEDCOM-002: Admin GEDCOM link review UI** — DONE (Session 65b). Fuzzy search with Sephardic surname variants. Auto-enriches birth/death on link. Unlink with soft delete. AD-160.
- [x] **GEDCOM-006: GEDCOM temporal versioning** — DONE (Session 65d). Version tracking, field-level diffs, enrichment queue, current_* views. AD-163. Migration: scripts/supabase_migration_002_gedcom_versioning.sql. Import: scripts/import_gedcom_version.py.
- [ ] **GEDCOM-003: GEDCOM enrichment in upload flow** — When a face is identified and has a GEDCOM link, show enriched analysis popup with genealogical context (birth year, relationships, life events). Status: OPEN. Source: Session 61C, AD-147/148.
- [ ] **GEDCOM-004: "Analysis improved because..." UX feature** — Show users what GEDCOM context added vs visual-only analysis. Side-by-side or inline comparison of results with and without genealogical enrichment. Status: OPEN. Source: Session 61C, AD-147/148.
- [ ] **GEDCOM-005: Batch re-analysis with GEDCOM enrichment** — Re-run all 271 photos with first_order GEDCOM variant (fixed from curated in Session 65b). Leverage linked GEDCOM data to improve date estimation and identity confidence. Status: OPEN, pipeline fix shipped. Source: Session 61C, AD-147/148, AD-159.

### Similarity Calibration (Session 63, AD-149/150)
- [ ] **CAL-001: Community "reject" UX** — Enable explicit non-match pair collection from admin/user rejections. Feeds recalibration hooks (AD-150). Critical for calibration model improvement. Source: Session 63 Phase 9.
- [ ] **CAL-002: Active learning — surface uncertain pairs** — Find face pairs near the decision boundary (P(match) 0.4-0.6) and surface them for admin labeling. Maximizes information gain per label. Source: Session 63 Phase 9.
- [ ] **CAL-003: Calibration drift monitoring dashboard** — Admin page showing calibration model version, AUC trend, threshold history, pair count growth. Alert on drift >0.1. Source: Session 63 Phase 9.
- [ ] **CAL-004: Wire calibrated probabilities to compare UI** — Replace raw cosine similarity display with calibrated P(match) + confidence label (High/Medium/Low/Unlikely). Source: Session 63 AD-149.

### Data Layer (Session 64, AD-152)
- [ ] **DATA-002: Create Supabase tables** — Run `scripts/sql/create_face_gemini_alignments.sql` and `scripts/sql/create_gemini_api_calls.sql` in Supabase. Required for Supabase-first data layer to function. Source: Session 64.
- [ ] **DATA-003: Run alignment migration** — Execute `python scripts/migrate_alignments_to_supabase.py --execute` after tables created. Migrates 127 alignment records from JSON to Supabase. Source: Session 64.
- [ ] **DATA-004: Retry 144 rate-limited photos** — Run `python scripts/run_combined_pipeline.py --retry-failed results/batch_alignment_20260223_023456.json`. Requires GEMINI_API_KEY. Estimated cost: ~$4 at $0.028/photo. Source: Session 64.
- [ ] **DATA-005: Nightly R2 backup for critical JSON/NPY files** — Upload identities.json, photo_index.json, embeddings.npy, date_labels.json, photo_locations.json to R2 nightly. Closes "total data loss" risk. ~0.5 session. Source: PRD-027.
- [x] **DATA-006: Shadow writes for all identities + photo_index** — DONE (Session 90b). Tables created, backfill script exists, save_registry() and save_photo_registry() fire-and-forget to Supabase. Backfill on production pending.
- [x] **DATA-007: Full Postgres migration (triggered)** — Core tables created (identities, photos, photo_faces), data backfilled, DATA_SOURCE=postgres flipped on Railway. Session 93. Supplementary tables also migrated (date_labels, photo_locations, birth_year_estimates). Source: PRD-027.
- [x] **DATA-024: Single source of truth — PRD-051 Phase 1** — Supabase is the only read source for identities and photos. JSON fallback removed. `_build_caches()` and `_load_photo_dimensions_cache()` refactored. DATA_SOURCE default "json"→"postgres". Session 112. Source: PRD-051, Lessons 56→150.
- [ ] **DATA-025: PRD-051 Phase 2 — Wire remaining JSON reads** — proposals.json, annotations.json, relationships.json still read from JSON. Need Supabase-only read paths. Source: PRD-051 Phase 2.
- [ ] **DATA-026: PRD-051 Phase 4 — Remove JSON code paths** — After 48h stability, remove dead JSON read code, remove identities.json/photo_index.json from REQUIRED_DATA_FILES. Source: PRD-051 Phase 4.
- [ ] **FB-076: Community awareness on approve** — Approve endpoint doesn't update `identity_communities` table. Annotations don't store community context, making this non-trivial. Needs design decision on how to infer community. Source: Session 112 FB investigation.

### PRD Backlog — Session 91
- [-] **NOTIFY-001: PRD-028 Contributor Notifications P0** — In-app notification center, bell icon, identity confirmation trigger, auto-clustering match trigger. Origin: Claude Benatar feedback ("how does someone know if there's a match?"). PRD: `docs/prds/028_contributor_notifications.md`.
- [-] **DATA-008: PRD-027 Phase A R2 Nightly Backup** — scripts/backup_to_r2.py + scripts/restore_from_r2.py. Closes "total data loss" risk. PRD: `docs/prds/027_data_migration.md`.
- [-] **EVENT-001: PRD-011 Life Events & Context Graph** — Event model (Supabase tables), CRUD routes, photo/person/timeline integration. Flesh out stub PRD first. PRD: `docs/prds/011_life_events_context_graph.md`.
- [-] **MEDIA-001: PRD-029 Photo Backs Completion** — Media group API, Front/Back label, browse "Has back" filter, card badges. Completes work started in Session 90b. PRD: `docs/prds/029_photo_back_and_media_groups.md`.
- [ ] **BACKLOG-FLAKY-001: 8 order-dependent tests marked xfail** — Root cause: FastHTML route module loading order varies by test execution order. Proper fix needs test isolation (fresh TestClient per test or route order reset). Source: Session 90c.

### Face Card Consolidation (Session 82b gap, deferred 82f)
- [ ] **UX-204: Unify face card rendering** — 14+ inline face card rendering locations in app/main.py use bespoke code. Consolidate into reusable `face_card()` component. Major refactor. Source: 82b Phase 2, 82d assessment.

### Magnifying Glass Inspect Mode (PRD-041)
- [ ] **UX-205: Magnifying glass / lens inspect mode** — Heritage photos contain small faces in group shots (30-person weddings, classroom photos). Current zoom is binary click-to-scale(2) on compare crops only (`app/compare_routes.py:5450`). The photo lightbox has scroll-wheel and pinch-to-zoom (`app/page_routes.py:5595`) but no lens cursor — users must zoom the whole image and lose spatial context. Community members identifying faces in crowded photos cannot inspect detail without losing their place.
  - **Surfaces (priority order):** (1) Compare modal face crops — replace click-to-zoom with lens. (2) Photo lightbox — full-photo inspection with face bbox context. (3) Speed-run cluster review — 80x80px thumbs need inspect (`app/cluster_review_routes.py:1406`). (4) Identity card face gallery — browse grid, person page (`app/main.py:face_card()` line 8331).
  - **Implementation:** Pure CSS `background-image` + `background-position` lens with Hyperscript pointer tracking. A circular `<div>` follows the cursor showing 2-3x magnified region. Same image URL as `<img>` src (browser-cached, no extra fetch). Reusable `lens_image(src, alt, cls, zoom_factor=3, lens_size=150)` FastHTML component replaces raw `Img()` on lens-enabled surfaces. No React, no external library.
  - **Interaction:** Desktop: hover shows lens, click toggles sticky mode, `L` key toggles lens in compare/speed-run. Mobile: long-press (300ms) activates, drag to inspect, release dismisses. Pinch-to-zoom (existing) remains as fallback. Progressive enhancement: `@media (hover: hover)` gates desktop lens; images render normally without JS.
  - **Phases:** (1) `lens_image()` component + compare modal — 1-2h. (2) Photo lightbox integration — 2-3h. (3) Speed-run thumbnail inspect — 1h. (4) Identity card gallery — 1h. Total: ~1 session.
  - **Risks:** Large R2 photos (3000x4000px) may jank on mobile — mitigated by using browser-cached src. HTMX swap may destroy lens state — mitigated by event delegation (Lesson 39). Touch conflict with scroll — mitigated by 300ms long-press threshold.
  - **Dependencies:** Benefits from UX-204 (face card unification) but can proceed independently.
  - **PRD:** `docs/prds/041_magnifying_glass_inspect.md`
  - **Source:** Session 100 Codex research item #6, Antigravity plan review ("lens is primary workflow requirement, not polish"), Magic UI Lens pattern reference.

### 82c Gemini Branch Merge (Session 82c, stranded)
- [ ] **ML-100: Merge session-82c/gemini-rerun to main** — Branch has 14 commits of Gemini enrichment pipeline work (Asheville litmus test, batch pipeline, Gatekeeper integration). Blocked by: AD numbering conflict (branch AD-194 vs main AD-194), 82a artifacts on branch need removal. Requires deliberate merge session with conflict resolution. Source: Session 82c.

### UX Features (Session 82a ideation, deferred 82f)
- [ ] **UX-201: Missing Info Table View** — Admin view listing identities with missing metadata (no birth year, no GEDCOM link, no photos). ~30-45 min. Needs PRD. Source: 82a #21.
- [x] **UX-202: One-Click Bulk Tag Confirmation** — DONE (Session 100c). Speed-run cluster review with confirm-all/reject-all. PRD-039.
- [ ] **UX-203: Relational Context Labels** — Show GEDCOM relationships ("mother of X") on face cards. Requires Supabase GEDCOM query per identity. ~45-60 min. Source: 82a #19.

### Standalone Tool Suite (PRD-034) — Session 94
Community-agnostic versions of Rhodesli's ML tools, serving as top-of-funnel and portfolio pieces. Master PRD: `docs/prds/034_standalone_tool_suite.md`.

- [ ] **TOOLS-001: Date + Location Estimator Standalone** — Extract Gemini pipeline (`rhodesli_ml/gemini_config.py`, `rhodesli_ml/gemini_extraction.py`, `app/estimate_routes.py`) into standalone product. Engine ready, zero blockers. Includes evidence cards (AD-142) + Leaflet maps. Revenue model: free (3/month), Pro ($9.99/month), API ($0.10/photo). GEDCOM upload as premium upsell. 2-3 sessions. Source: PRD-033, PRD-034.
- [ ] **TOOLS-002: ML Service Extraction + Automated Pipeline** — Extract InsightFace into separate FastAPI service. Eliminates laptop as single point of failure (pipeline has run only 6 times in 4 months). Adds: upload webhook → detect → embed → cluster → notify. Scheduled batch: nightly recalibration + re-clustering. Unblocks TOOLS-003 (face compare). 3-4 sessions. Source: `docs/architecture/ML_SERVICE.md` (reframed Session 94), PRD-034. **Key finding:** 7 pipeline scripts exist but 9/10 steps are manual CLI commands that never run. Only face detection (step 4) is automated on Railway.
- [ ] **TOOLS-003: Face Compare Real-Time** — With ML service (TOOLS-002) running, wire real-time embedding into `/facecompare` upload flow. Web app sends photo to ML service, gets 512-dim vector, compares against archive. Calibrated scoring via AD-149. Replaces ONNX export approach (simpler, also solves operational dependency). 1-2 sessions after TOOLS-002. Source: PRD-031, PRD-034.
- [ ] **TOOLS-004: NL Query + Chatbot** — Wire `parse_query_intent()` prototype to Supabase queries. Build conversational UI with progressive refinement (PRODUCT-006 vision from Session 81). 3-5 sessions. Source: PRD-032, PRD-034.
- [ ] **TOOLS-005: Unified Product Identity** — Shared domain, design system (DD-001 archival aesthetic), Supabase auth, Stripe billing, PostHog analytics across all standalone tools. Enables cross-tool funnel analysis. Source: PRD-034.

**Existing code & artifacts:**
| Artifact | Location |
|----------|----------|
| Face Compare routes (shipped) | `app/match_facecompare_routes.py` |
| Compare v2 stub | `app/compare_v2_routes.py` |
| Face Compare tests (34+) | `tests/test_facecompare.py` |
| Gemini engine | `rhodesli_ml/gemini_config.py`, `rhodesli_ml/gemini_extraction.py` |
| Evidence card UI | `app/estimate_routes.py` |
| NL query parser | `rhodesli_ml/nl_query/` |
| ML service architecture + pipeline audit | `docs/architecture/ML_SERVICE.md` |
| Pipeline scripts (7 total, manual) | `scripts/download_staged.py`, `scripts/push_to_production.py`, etc. |
| Key decisions | AD-110, AD-117, AD-131, AD-132, AD-133, AD-139, AD-142, AD-149, AD-192, AD-201 |
| Design principles | Lesson 81 (separate tools), Lesson 82 (community-agnostic), Lesson 84 (museum-quality) |

### Workspace & Onboarding (PRD-036) — Session 95b
Self-service workspace and contribution UX. Vision PRD: `docs/prds/036_workspace_onboarding.md`.

- [ ] **WORKSPACE-001: Personal archive auto-creation** — Auto-create `"{first_name}'s Archive"` community on signup. Add `owner_id`, `is_personal`, `privacy` columns to communities table. 1 session. Source: PRD-036.
- [ ] **WORKSPACE-002: Sharing mode UX** — Lighter interaction mode for community members (browse + Help Identify + share). Distinct from admin mode. 1-2 sessions. Depends: WORKSPACE-001. Source: PRD-036.
- [ ] **WORKSPACE-003: Add photos to community** — Share personal photos into community archives with Gatekeeper approval. New `community_photo_shares` table. 1-2 sessions. Depends: WORKSPACE-001. Source: PRD-036.
- [ ] **WORKSPACE-004: Anonymous contributions** — Session-tracked suggestions from anonymous visitors. Email capture optional. Link to account on signup. 1 session. Source: PRD-036.
- [ ] **WORKSPACE-005: Community discovery page** — `/communities` public directory with search. Join button for membership. 1 session. Source: PRD-036.
- [ ] **WORKSPACE-006: Per-community permissions** — Viewer/member/admin roles per community. `community_members` table with role enforcement in middleware. 2 sessions. Source: PRD-036.

### Architecture
- [ ] **ARCH-001: Rhodesli-specific hardcoding** — 171 references to "Rhodes/Jewish/Ladino/Sephardic" in app/main.py. Heavy refactoring needed for multi-community. See `docs/session_logs/session_60b_ux_review.md` Broader Scope section.
- [ ] **REFACTOR-001: app/main.py refactoring** — 11,765 lines, 173 functions, 1,997 `_main_mod` references across 19 route files. Three-phase extraction: Phase 1 UI components (LOW risk, ~5,500 lines), Phase 2 helpers/proposals/community (MEDIUM, ~1,700 lines), Phase 3 data layer/caches (HIGH, ~3,000 lines). Phase 1 unblocks parallel worktree UX development (Lesson 88). Subsumes UX-204 (face card consolidation). PRD: `docs/prds/056_mainpy_refactoring.md`. DD-017. Source: Session 135 research audit.

---

## From Community Sharing Feedback (Session 49C)

### Quick-Identify from Photo View — DONE (Session 51, v0.51.0)
P0 tag dropdown was already implemented. Session 51 added P1 sequential
"Name These Faces" mode: admin clicks button → auto-advances through
unidentified faces left-to-right with progress tracking. See PRD-021.

### Batch Identity Entry from External Source — PARTIALLY DONE (Session 51)
"Name These Faces" sequential mode covers the left-to-right naming
use case. Remaining: bulk text paste ("Albert Cohen, Morris Franco,
Ray Franco") auto-assigned to faces. Deferred to future session.
See: docs/session_context/session_49C_community_feedback.md

### Facebook Integration Research (LOW priority)
The sharing -> comment -> identification loop works manually but is
friction-heavy. Research: can we create a bot or integration that
monitors tagged posts and pulls identifications back into the system?
Alternatively: shareable photo pages with inline commenting that
feeds back to the admin review queue.
See: docs/session_context/session_49C_community_feedback.md

---

### Estimate Page Remaining (PRD-020 P1/P2)
- [ ] Search/filter by collection, date range
- [ ] Date correction flow — "Know the date?" → Gatekeeper pattern
- [ ] Deep CTAs: "View in archive", "Help identify", "Explore era"
- [ ] Auto-run Gemini on uploaded photos when API key configured

---

## Immediate Priority (Next 1-2 Sessions)

- [x] **Quick-Identify**: Inline face naming on photo page — DONE (Session 51)
- [x] **Batch Identity Entry**: "Name These Faces" sequential mode — DONE (Session 51)
- [ ] **OPS-001**: Custom SMTP for branded "Rhodesli" email sender
- [ ] **FE-040-043**: Skipped faces workflow for non-admin users
- [x] **PRODUCT-001: Face Compare Standalone — Tier 1**: Museum-quality /facecompare page. Session 59, v0.61.0. AD-131/132/133.

## Near-Term (3-5 Sessions)

- [x] **Gemini 3.1 Pro integration**: Wired to Estimate upload (Session 52). Updated to 3.1 Pro (Session 61, AD-139).
- [ ] **ML-075: Batch Gemini Run on 271 Photos**: Run date estimation on all existing photos. Deferred from Session 52.
- [ ] **ML-096: Run compare_models.py with --photos 20**: Flash vs Pro A/B comparison on 20 photos (~$0.62). Needs Nolan approval. (Session 61)
- [ ] **ML-097: Run full 271-photo re-analysis with 3.1 Pro**: After ML-096 validates quality. Needs cost approval. (Session 61)
- [-] **PRD-015 v2**: Face alignment via coordinate bridging — design complete (AD-144), integrated with unified extraction (AD-143). Implementation TODO. Session 53 design → Session 61B update.
- [x] **Gemini unified extraction architecture**: AD-143, rhodesli_ml/gemini_extraction.py, 16 tests. Session 61B.
- [x] **PRD-023 Stage 1**: Similarity calibration — isotonic regression (better than Platt). AUC=0.9577, 348 pairs. Session 63, AD-149. Stage 2 (LoRA) deferred.
- [x] **Progressive refinement**: Pipeline fully wired — enriched prompt now sent to Gemini. Session 60 (AD-138) + Session 61 (ML-090 fixed).
- [ ] **DD-018-001**: Rename "Speed-Run" → "Cluster Review" in sidebar (P3). Source: DD-018, Session 135c.
- [ ] **DD-018-002**: Add subtitle text distinguishing Speed-Run and Focus Mode (P3). Source: DD-018, Session 135c.
- [ ] **DD-018-003**: Cross-links between Speed-Run results and Focus Mode (P3). Source: DD-018, Session 135c.
- [ ] **UX-130**: Homepage visitor experience — non-admin landing page with CTAs (P2). Source: Session 61B UX evaluation.
- [ ] **UX-131**: Photo page admin tools below evidence — collapse behind toggle (P2). Source: Session 61B UX evaluation.
- [ ] **UX-132**: Homepage "Compare a Face" CTA for non-admin visitors (P2). Source: Session 61B UX evaluation.
- [x] **FE-041**: "Help Identify" mode for non-admin users — DONE 2026-03-01 (Session 82e). /help page, Identify Mode toggle, OG cards for sharing.
- [ ] **DOC-001**: Portfolio documentation — Technical writeup of ML pipeline (InsightFace → CORAL → isotonic calibration → Gemini alignment → GEDCOM enrichment). Session 66. AD-158.
- [ ] **ML-070**: LoRA fine-tuning — Fine-tune InsightFace final layers on confirmed identity pairs. Needs 50-100+ confirmed pairs. Stage 2 of PRD-023. Session 67+. AD-158.
- [ ] **BE-031-033**: Upload moderation queue with rate limiting
- [ ] **ROLE-006**: Email notifications for contributors
- [ ] **ML-053**: Multi-pass Gemini for low-confidence re-labeling
- [ ] **BE-015-016**: Geographic data model + temporal date handling
- [ ] **FE-061-063**: Quick Compare, batch confirmation, browser performance audit
- [ ] **Overnight ML pipeline** — `scripts/ml_pipeline.py` with modes: overnight (full pipeline), interactive (quick), validate (re-check compare results). See session 54B context.
- [ ] **Playwright MCP integration** — Browser-based production testing. `.mcp.json` configured, needs first test run.
- [ ] **UX-134**: Mobile landing page horizontal overflow — `test_mobile_landing_page[chromium]` fails with 405px overflow (scrollWidth=780, clientWidth=375). Pre-existing, confirmed across multiple sessions. Source: Session 82e.
- [ ] **COMMUNITY-001: Nancy Gormezano Beta Test**: Engage Nancy as first non-family beta tester. Source: Session 49C community thread.
- [ ] **Production smoke test in CI** — Auto-run `scripts/production_smoke_test.py` on deploy
- [x] **ML-070: MLflow Integration — CORAL Training**: MLflow Model Registry + Promotion Pipeline. Session 58, v0.60.0. AD-130.
- [ ] **PRODUCT-002: Face Compare Tier 2 — Shared Backend**: Shared comparison engine between standalone and Rhodesli. Rhodesli path adds: archive identity matching, upload persistence, date context, contribute-to-archive flow. Public path: compare and discard. See AD-117, docs/session_context/session_54c_planning_context.md Part 2C.

## Medium-Term

- [ ] **OPS-002**: CI/CD pipeline (automated tests, staging, deploy previews)
- [ ] **OPS-004**: Error tracking (Sentry)
- [ ] **QA-005-007**: Mobile viewport tests, UX walkthroughs, performance benchmarking
- [ ] **AN-022**: Cross-reference genealogy databases (Ancestry, FamilySearch, JewishGen)
- [ ] **DOC-010-013**: In-app help, about page, admin guide, contributor onboarding
- [ ] **FE-080-083**: Client-side analytics and admin dashboard
- [ ] **ROLE-004**: Family member self-identification ("That's me!" button)
- [x] **Admin/Public UX Unification**: Admin bar + quick-identify inline flow — Session 60, v0.63.0
- [ ] **Confidence scores per identification**: Show which results are ground truth vs provisional. Genealogy-specific differentiation. (Source: Expert review, Session 54)
- [ ] **Identity voting / community verification**: Let users confirm/reject ML matches. Improves embeddings over time. (Source: Expert review, Session 54)
- [ ] **Processing Timeline UI**: Per-photo status display for trust restoration. (Source: Expert review, Session 54. See AD-111)
- [ ] **Observability over unit tests**: Prioritize integration tests, per-photo processing timelines, job status visibility. (Source: Expert review, Session 54. See AD-110)

## Medium-Term — New Products & ML (Session 54c)

- [ ] **ML-071: MLflow — Gemini Prompt Tracking**: Track how different Gemini API prompts yield better/worse photo context extraction over time. Log prompt text, model version, output quality metrics per run. See AD-116, docs/session_context/session_54c_planning_context.md Part 1B.
- [ ] **ML-072: MLflow — Local vs Web ML Benchmarking**: Compare InsightFace local inference vs API-based face comparison. Track latency, accuracy, cost per comparison. See AD-116, docs/session_context/session_54c_planning_context.md Part 1B.
- [ ] **PRODUCT-003: NL Archive Query MVP (LangChain)**: Natural language interface: "Show me photos from the 1930s with people who look like [uploaded face]." Chain: face detection → embedding search → date filtering → NL response. Prerequisites: similarity calibration + CORAL + stable identity matching. Estimated 2-3 sessions once prerequisites met. See AD-118, docs/session_context/session_54c_planning_context.md Part 1B.
- [ ] **PRODUCT-004: Historical Photo Date Estimator Standalone**: Upload historical photo → estimate when taken using CORAL model. Genuinely novel — no existing tool offers this. Prerequisite: CORAL model trained and validated. Could combine with face comparison in shared "faces" tool site. See docs/session_context/session_54c_planning_context.md Part 2D.

### Upload UX Remaining (from Session 60 SSE Epic)
- [ ] Face-by-face progressive rendering + overlay animations
- [ ] asyncio.Queue for concurrent upload serialization

## Long-Term

- [ ] **BE-040-042**: PostgreSQL migration (JSON won't scale past ~500 photos)
- [ ] **ML-030-032**: Model evaluation (ArcFace, ensemble, fine-tuning)
- [ ] **GEN-001+**: Multi-tenant architecture (if traction)
- [ ] **AI-001/003-005**: Auto-caption, photo restoration, handwriting OCR, story generation
- [ ] **GEO-003**: Community-specific context events (diaspora cities)
- [ ] **GEO-004: Geographic Migration Analysis**: Combine Gemini-extracted locations with GEDCOM data to trace family migration patterns (Rhodes → diaspora cities). Source: Session 54c planning.
- [ ] **KIN-001**: Kinship recalibration post-GEDCOM (19 relationships now available)
- [ ] **Session 43**: Life Events & Context Graph (event tagging, richer timeline)
- [ ] **PRODUCT-005: Face Compare Tier 3 — Product Grade**: User accounts, saved comparisons, API access, batch comparison. Post-employment priority. See AD-117.
- [ ] **PRODUCT-006: Interactive Photo Chatbot**: Conversational interface for photo analysis — user provides context, chatbot cross-references GEDCOM data, progressive refinement. Demonstrated by Asheville case study (Session 81). Each user input documented as metadata, feeds back to improve estimates. Source: Session 81 Nolan feedback, `docs/session_context/session_81_context.md` §5.
- [ ] **GRAPH-001: "Six Degrees" Connection Finder**: Graph traversal showing shortest path between any two people in the archive via photos, family, events. Novel feature. Source: Session 54c planning.
- [ ] **ML-080: DNA Matching Integration**: Explore DNA-based family matching as complement to face comparison. Community interest from Leo Di Leyo (Facebook). Source: Session 49C community feedback.
- [ ] **PARTNER-001: Institutional Partnership**: Museum/archive collaboration for expanded photo access and academic credibility. Source: Session 49C community feedback.
- [ ] **UX-110: Three-Mode Cognitive Framing**: Explore/Investigate/Curate modes with progressive complexity. Adopted conceptually, not yet built. Source: Session 50 planning.

---

## Execution Phases

### Phase A: Stabilization — COMPLETE (2026-02-08)
All 9 bugs fixed. 103+ new tests. Event delegation pattern established.

### Phase B: Share-Ready Polish — MOSTLY COMPLETE (2026-02-06 to 2026-02-19)
Landing page, search, mobile, sync, photo viewer, timeline, compare, sharing, year estimation, estimate overhaul.
Remaining: OPS-001 (branded email).

### Phase C: Annotation Engine — COMPLETE (2026-02-10 to 2026-02-13)
Photo/identity annotations, merge safety, GEDCOM, suggestion lifecycle.

### Phase D: ML Feedback & Intelligence — MOSTLY COMPLETE (2026-02-09 to 2026-02-19)
Threshold calibration, golden set, date estimation pipeline, Gemini 3.1 Pro wired to Estimate upload, ML on Railway.
Remaining: ML-053 (multi-pass Gemini), FE-040-043, progressive refinement, batch Gemini run on 271 photos.

### Phase E: Collaboration & Growth — IN PROGRESS
Contributor roles done. Community sharing live. Quick-Identify + "Name These Faces" done (Session 51). Remaining: Help Identify mode, upload moderation, notifications.

### Phase F: Scale & Generalize — FUTURE
PostgreSQL migration, CI/CD, model evaluation, multi-tenant.

### Harness Engineering — BACKLOG
- [ ] HARNESS-001: Evaluate Ralph Wiggum for overnight runs after 3+ sessions with verification gate (see HD-001)
- [ ] HARNESS-002: Consider native Tasks system for sessions with independent phases (see HD-001)
- [ ] HARNESS-003: Build session log analyzer script for docs/session_logs/*.md patterns (see HD-005)
- [ ] HARNESS-004: `run_session.sh` — manual test only, not a numbered session phase. Script splits prompts at `## PHASE` markers and runs each as separate `claude -p` invocations. Cannot be tested from within a Claude session (nested `claude -p` not supported). Session 67 Phase 5 created it, Session 68 Phase 5 confirmed it cannot run inside Claude. Needs manual validation outside a session. See `scripts/run_session.sh`, HD-018.

---

## Infrastructure & Observability (Session 95b)

- [ ] **ENV-001**: Dev/staging/prod environment separation — Separate Sentry DSNs, Railway projects, Supabase instances for each environment. Immediate: add `SENTRY_ENVIRONMENT=development` to local `.env`. Medium-term: disable Sentry in local dev (only init when `RAILWAY_ENVIRONMENT` set). Long-term: full environment split. Source: Session 95b Sentry error discussion. See OD-008.
- [ ] **OBS-001**: Observability data retention strategy — Sentry free tier retains events 90 days, PostHog free tier 1 year. If longer retention needed: export to Supabase `error_log` table via API, or upgrade tiers. Not urgent at current scale. Source: Session 95b discussion. See OD-009.
- [ ] **OBS-002**: Error classification (dev vs production) — Tag errors with source context. Dev errors should be filterable/excludable from production dashboards. Immediate fix: `SENTRY_ENVIRONMENT` tag. Source: Session 95b Nolan feedback.
- [ ] **PERF-002**: Admin workflow performance audit — Admin reports sluggishness. Investigate: Railway hobby plan cold starts / single dyno latency, full-page reloads on routes that could use HTMX partial swaps, large DOM rendering (3400+ identities in memory), Supabase query latency on uncached paths. Profile with PostHog session recordings or browser DevTools. Separate from PERF-001 (test speed) — this is runtime UX latency. Source: Session 100e Nolan feedback, OD-011 discussion.
- [ ] **EGRESS-001**: ETag/conditional fetch for Supabase cache reloads — Only download tables when data has changed. Requires custom Supabase RPC function (e.g., `SELECT md5(string_agg(updated_at::text, ','))`) to compare hashes. Would reduce egress by ~95% for read-heavy patterns. Trigger: when sustained concurrent users > 5 or egress approaches 80% of plan limit. Source: OD-011.
- [ ] **EGRESS-002**: Incremental sync for large tables — Fetch only rows with `updated_at > last_fetch_timestamp` instead of full table reload. Most impactful for identities (3413 rows) and photo_faces (2638 rows). Trigger: when any cached table exceeds 1MB. Source: OD-011.
- [ ] **EGRESS-003**: Selective column fetch — Replace `select("*")` with `select("col1,col2,...")` in cache reload queries. Quick win that doesn't require architectural changes. Source: OD-011.
- [-] **REFACTOR-001**: main.py refactoring — Phase 1 partial (Session 137): 1,127 lines extracted to 7 `app/components/` modules (badges, forms, layouts, modals, nav, toasts). 10,638 lines remaining. **Deferred**: cards.py (identity_card too coupled to main.py state) and photo.py (_build_ai_analysis_section 737 lines, worktree persistence issues). Phase 2: extract cards + photo with parameter injection pattern. Phase 3: helpers/proposals/community. PRD: `docs/prds/056_mainpy_refactoring.md`. Source: Session 135 research, Session 137 execution.

---

### Session 119-120 Feedback (UX-206 through UX-215)

- [x] **UX-206**: Merge search in Focus/New Matches view (P1) — DONE Session 120. Always-visible search box. Source: Session 119 FB-001.
- [x] **UX-207**: Approvals page not community-scoped (P1) — DONE Session 121. Pending + reviewed items filtered by community. Source: Session 119 FB-002.
- [x] **UX-208**: Always show community badge on suggestion cards (P2) — DONE Session 121. Muted for same-community, bright for cross-community. Source: Session 119 FB-003.
- [ ] **UX-209**: Skip-after-merge doesn't acknowledge contributor (P2) — Auto-resolve annotation when admin merges matching identity. Source: Session 119 FB-004.
- [ ] **UX-210**: Upload form needs annotation/notes field (P2) — Paste caption context for Gemini analysis. Source: Session 119 FB-005.
- [x] **UX-211**: Face overlay buttons too small on group photos (P1) — DONE Session 121. Minimum 28px size. Source: Session 119 FB-006.
- [x] **UX-212**: Source URL not saved during upload (P2) — DONE Session 121. Persisted through approval pipeline. Source: Session 119 FB-007.
- [x] **UX-213**: Cross-batch match notifications (P1) — DONE Session 120. Bell badge after upload. Source: Session 119 FB-008.
- [x] **UX-214**: Confirm button silently fails for unidentified (P0) — DONE Session 120. Disabled in 3 surfaces. Source: Session 119 FB-009.
- [x] **UX-215**: Community filter on Similar Identities (P1) — DONE Session 120. Same-community-first sort + dropdown. Source: Session 119 FB-011.

## Sub-Files

| File | Content |
|------|---------|
| [docs/backlog/COMPLETED_SESSIONS.md](backlog/COMPLETED_SESSIONS.md) | All completed session history (Sessions 1-46) |
| [docs/backlog/FEATURE_MATRIX_FRONTEND.md](backlog/FEATURE_MATRIX_FRONTEND.md) | Bugs + Front-End/UX items (Sections 1-2) |
| [docs/backlog/FEATURE_MATRIX_BACKEND.md](backlog/FEATURE_MATRIX_BACKEND.md) | Backend + ML + Annotations + Infra (Sections 3-6) |
| [docs/backlog/FEATURE_MATRIX_OPS.md](backlog/FEATURE_MATRIX_OPS.md) | Testing + Docs + Roles + Vision (Sections 7-10) |

## Session 171 — deferred from independent audit
- **TREE-AUTH-171** (P2, design decision): the family-tree API (`/api/tree/*`) has no auth; after the
  R1 fix the full Fox GEDCOM is served to any anonymous request at `/c/fox-family/tree`. This is
  pre-existing and consistent with the site being a public heritage archive. Decide with the owner
  whether the Fox tree should be gated (admin/login/community-membership or `community.privacy`).
  Do NOT gate silently — could break the public archive. Source: `docs/session_context/session-171-codex-audit.md`.
- **RUN-KEY-171** (P3, low risk): `investigation_runs` idempotency key is `case_ref || ':' || hash`,
  which is ambiguous if a `:` ever appears in `case_ref` (UUIDs/slugs don't today). Switch to a NUL
  delimiter or hash-the-pair if `case_ref` format changes. Source: session-171 audit.
- **PACKET-DECOUPLE-171** (P2): the W1-S3 evidence-packet assembler reads GEDCOM via
  `app.relationship_routes._load_gedcom_individual`, which pulls in `app.main` and circular-imports
  when the assembler runs standalone (e.g. an offline nightly worker). Decouple the GEDCOM read to a
  direct `gedcom_individuals` Supabase query (community-scoped) before wiring the nightly runner
  (W1-S8). Source: AD-252, `rhodesli_ml/research_desk/packet_assembler.py`.
- [ ] **TEST-DOTENV-LEAK-001 (P2, found in photo-intel phase 2):** `scripts/backfill_gedcom_estimates.py survey()` calls `load_dotenv("/Users/nolanfox/rhodesli/.env")` (hard-coded main-checkout path) and tests call `survey()`, loading the real `.env` (production database settings) into the test process. Phase 2 added an autouse conftest fixture that restores database env vars after each test; the script should not load a hard-coded `.env` at all.
- [ ] **SCOPE-ALIAS-COLLISION-001 (P1, release blocker for the phase-2 branch):** `/photos`, `/api/photos/more` and the timeline still admit a photo through the reverse filename-hash alias when the same file is registered in two archives under different IDs (AUDIT_PHASE2 section 3). Authorize each photo-cache entry through all registry rows that map to it; collision test on all four surfaces.
- [ ] **PHOTOS-LAZY-LEAK-PROD-001 (P0 for production):** on `origin/main`, the root/Rhodes photo grid lazy-loads from bare `/api/photos/more`, which runs unscoped and serves the other archive's photos from page 14 on (local probe). Fixed on `research/photo-intel-2026-12-08` (resolver); ship after review.
- [ ] **PHOTO-DETAIL-SCOPE-PROD-001 (P0 for production):** on `origin/main` the photo page, modal and download (`/photo/{id}`, `/partial`, `/download`) and event detail (`/events/{id}`) have no archive check, so any archive's photo or event opens under any prefix (read from code). Fixed on the review branch (photo-intel phase 3, fail closed); a root-URL share link to a non-default archive's photo now returns 404, so check existing shared links before release.
- [ ] **PHOTO-API-SCOPE-001 (release blocker):** read-only GET `/api/photo/{id}/*` endpoints (photo JSON, metadata, media group, back image, back transcription, AI sections, face alignment GET) sit on bare `/api/` paths the middleware cannot scope; move their callers to `/c/{slug}/api/...` and apply `photo_visibility_predicate`.
- [ ] **ASSET-ACCESS-POLICY-001:** original images are served from public storage URLs (R2) or local files without an archive check. Decide and document whether image URLs are public-by-link; if not, sign or proxy them.
- [ ] **IDENTITY-SCOPE-COLLISION-001 (release blocker):** `_get_community_identity_ids` derives identity membership from alias-expanded photo IDs, so an identity seen only in an ambiguously registered duplicate counts in both archives (affects event and person scoping). Use the collision-safe photo rule.
- [ ] **PERSON-SCOPE-001 (release blocker, found 2026-12-10):** `/person/{person_id}` (`app/person_routes.py:1887`) uses the archive slug only for link prefixes and has no membership check, so another archive's person page renders under any archive; its gallery and photos routes likewise. Covered by rows I2/I3 of `docs/experiments/photo-intel-2026-12-08/phase4/architecture/CONTRACT.md`.
- [ ] **ARCHIVE-CONTRACT-001:** replace route-by-route scope patches with the single fail-closed contract in `docs/experiments/photo-intel-2026-12-08/phase4/architecture/CONTRACT.md` (one `ArchiveScope`, central by-ID gate, route policy table with a structural test, generation check). Acceptance: the Codex matrix in `ACCEPTANCE_MATRIX_CODEX.md` plus frozen tests written by someone other than the implementer. Two scope decisions for the owner first: whether direct media URLs are public-by-link (ASSET-ACCESS-POLICY-001) and whether mutations are in the contract.
- [ ] **VOLUME-GROWTH-001 (reliability, urgent):** production web volume reported at 495.7/500 MB (Dec 9) with a Dec 4 compare-upload `ENOSPC`. Code check: uploads are copied into `raw_photos/` on the volume (`core/ingest_inbox.py`) and startup cleanup never touches `raw_photos/`. Measure per-directory usage read-only before any cleanup; see `phase4/reliability/`.
- [ ] **DATE-META-POSTGRES-001:** the Postgres photo loader and shadow writer carry no `date_taken`, `date_taken_source` or EXIF fields, so documented dates and the EXIF tag do not round-trip in Postgres mode. Needs a schema decision (owner-gated migration).
- [ ] **ROLE-GATE-VALIDATOR-ECHO-001 (upstream fox-ai):** the vendored receipt validator prints the JSON parser's message, which can quote part of a malformed receipt; redact upstream, then re-vendor.
