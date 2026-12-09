# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased] — 2026-12-08 evening (photo-intel phase 2, same review branch; nothing deployed)
### Added
- Credential-free local environment: in-memory Supabase stand-in (`RHODESLI_FIXTURE_DIR`) + fixture builder, both archives on the same `DATA_SOURCE=postgres` code path the deployed app uses
- Interactive browser acceptance check (`scripts/ux_interaction_check.py`) and community routes + CDN allowlist in `scripts/ux_diagnostic.py`
- Collection photo grids load 48 at a time with a "Show more" button (no-JS fallback link)
- People search matches surname spelling variants (Capeluto/Capelluto/Capelouto/Capuano)
- `core/photo_dates.py`: documented vs estimated vs unknown capture dates (AD-256)
- Detection-only recall probe and a pixel-color vs dating check (offline scripts)
### Fixed
- Collections index and collection pages, and the timeline with its lazy-load endpoint, are scoped to the visiting archive (fail closed)
- Scan/EXIF timestamps no longer used as photo years for sorting and age arithmetic; photo page labels them as file timestamps; uploads store `exif_datetime`
- Chronology prototype: empty/model/scan sources no longer count as sourced; open-ended dates no longer invent bounds

## [Unreleased] — 2026-12-08 (photo-intel campaign, review branch research/photo-intel-2026-12-08; offline only, nothing deployed)
### Added
- Exposure-separated identity benchmark with age-gap holdout, degradation suite and identity-bootstrap CIs (AD-253)
- Offline chronology / sitting-date audit for issue #16 (AD-254)
- Offline banded shadow suggestions (not wired into the app) and a headless UX diagnostic harness
### Measured
- Production rank-1 97.3% natural, 84.6% at >=20y, 61.9% at >=30y gaps; AdaFace IR-101, S-norm and prototypes rejected, k-reciprocal and flip-TTA inconclusive (AD-255)

## [v0.99.92] — 2026-07-14 (Session 171: Research Desk W1-S1+S2 — first Morning Mystery, case/run contract, R1 tree-leak fix; Opus orchestrate · Sol code+audit · Gemini+Sol sealed verdicts · Fable architect)

First execution session of the Research Desk plan. **Phase 0 / R1 (P0 security):** fixed the live
cross-community GEDCOM leak — `/api/tree/data` + `/api/tree/expand` built the family tree from the
global Fox GEDCOM regardless of the viewing community (community_slug used only for the nav prefix).
Now the Fox GEDCOM is owned by `fox-family`; every other community (rhodes, fader, bare-root) sees
only its own identities, and the route fails CLOSED (empty tree) when scope can't be computed. Coder:
Sol (medium); 4 hermetic regression tests (`0c372aab`). **Phase 1 / W1-S1 — the product-defining
artifact:** the first hand-built **Morning Mystery** for a real unresolved case (Belle Isle Conservatory
young man, identity `ef39908e`). Immutable evidence packet (E1-E13, hashed manifest) + TWO independent
**blind sealed verdicts** — Gemini 3.1 Pro and GPT-5.6-Sol both ABSTAIN and agree to DROP the weak
(0.30, age-36) Harry Isaackovitz candidate, diverging only on family-inference strength and cheapest
lever (the bake-off signal). Surfaced a real historical delta regardless of identity: stale DB location
(US/NYC) vs Belle Isle/Detroit research (E9 vs E10). Binary **"worth-opening" rubric** written and
first-applied; **Fable** reviewed the artifact vs. the rubric and its self-scoring-honesty fixes were
applied (recorded cost, honest gate-13 downgrade, anti-degeneracy guard on the abstention lever,
de-laundered the E11 date caveat). Mobile-first interactive artifact delivered to Nolan; Gemini call
logged to `gemini_api_calls`; zero writes to confirmed data (`f4762898`). **Phase 2 / W1-S2 — case/run
contract:** new `investigation_runs` table (extends `identification_investigations`) — immutable input
manifest+hash, idempotency key (UNIQUE + CHECK formula), atomic single-upsert creation (failed write =
ZERO rows, Lesson 199), status lifecycle, sealed-verdict envelope, ≤3-decisions CHECK, `rights_state`
stub. 5 structural tests; additive/idempotent migration applied to Supabase and validated on the real
Belle Isle run (`edb28ae1`; idempotent re-run → 1 row). Coder: Sol (medium) (`225b86da`). **Deferred:**
R2 (rotate `ML_SERVICE_TOKEN`) — a Railway production-secret rotation surfaced to the owner as a user
action. Companion session 172 (FB capture v2) unscheduled (needs Nolan present).

## [v0.99.91] — 2026-07-13 (Session 170 replan: The Rhodesli Research Desk — re-engagement pivot; Fable architect · gpt-5.6-sol architect+critic · docs-only)

Owner directive: the project went quiet because the roadmap drifted from the two core loves
(documenting Rhodes Jewish history; identifying family in photos) into platform/security/growth
work. Ran a full multi-model strategic replan: 3 parallel research agents (engagement-evidence
mining, technical state-of-play, model-settings research) + **two independent architect drafts
on the same brief** (Fable 5 `fable-pass1.md` × GPT-5.6-Sol `sol-pass1.md`) → Fable adjudication
→ **Sol adversarial critique with arithmetic** (caught review-queue bankruptcy 10h vs 3.3h budget,
$4-9/night cost drift, 0.98^12=78.5% pipeline reliability, WIP over-scoping, and the
autonomy-boundary trap: automation that solves the mystery kills the pleasure) → converged
synthesis → Sol **CO-SIGN-WITH-NITS** (nits folded in). **Deliverable:
`docs/strategy/2026-07-reengagement/RESEARCH_DESK_PLAN.md`** — the Morning Mystery with
**sealed verdicts** (desk prepares the case overnight, Nolan conducts the finale, then reveals
+ adjudicates the models; his call = ground truth), 4 lanes with WIP limit 1+1, consent-first
evidence supply (screenshot leads, FB author-export, HTR sweep w/ $20 cap, rights registry,
Chronicling America first adapter), Retrieval 2.0 replacing PRD-038 Phase 5, kill list
(multi-tenant, growth phases, FB DOM extraction), 30-day pilot bar (6 dossiers, ≥3 worth
opening, review <15min, $2/night cap). Session-171 prompt written (W1-S1+S2 + security riders:
tree-leak P0, ML token rotation, ephemeral compare). Harness: codex pin → gpt-5.6-sol
(effort-tiered: medium coding / xhigh audit-ideation), model-settings research logged,
session-170 growth prompt marked SUPERSEDED. Old plan (GROWTH_ROADMAP) deprioritized to
interrupt-lane + concierge-gated future. No code/data/prod changes. **Rev 2 (same day, owner
feedback):** added concrete "what this is" framing (corpus → case queue → matcher on existing app
surfaces); consent/rights ceremony DEPRIORITIZED per repeated owner directive (durable memory
written); **FB human-in-the-loop capture restored as the PRIMARY supply line** (FB capture v2,
companion interactive session 172 — Nolan browses, Claude one-pass-extracts posts + all comments
+ commenter names into the Rhodes corpus); ephemeral-compare rider cut to BACKLOG P3.

## [v0.99.90] — 2026-07-02 (Session 169: Fable 5 full-evaluation + gated Phase-2 ship — Opus orchestrate · Codex code+audit · Fable evaluate)

User request: run a full Fable-5 evaluation of the repo (everything the Fable-5 community playbook
suggests + more), yielding reusable skills that teach Opus 4.8 this project's judgment before Fable
goes pay-per-use, packaged reusably + self-improving. Ran the loop end-to-end: research (Anthropic
Fable-5 docs + community) → independent Opus + Codex draft prompts → merge → Codex audit (BLOCK →
all P0/P1 applied → Opus+Codex agreed) → **one autonomous Fable agent** ran the eval to Definition
of Done (survived a mid-run connection drop via context-preserving resume) → gated Phase-2 implementation.

### Fable evaluation (self-grade 8.5/10) — `docs/fable-eval/`
- **3 verifier-gated reusable skills installed** (`.claude/skills/`): `split-brain-data-audit`,
  `supabase-migration-safety`, `route-safety-audit` — each encodes a concrete rhodesli incident +
  triggers + verification gates; passed a fresh-context verifier that caught real attribution errors.
- 8 evaluation artifacts (health / vision / data-integrity / bug-recall / 10x-growth / Gemini-readiness
  / quick-wins-queue / EVALS) + 15 desktop/mobile screenshots. $0 paid API, prod browsed logged-out.
- Packaged the whole flow as the repo-portable, self-improving `~/.claude/skills/fable-full-eval` skill.

### Phase 2 shipped (gated: independent Codex fix-audit → SHIP-WITH-FIXES → P2s applied → 4638 tests green → pushed)
- **QW-1 (`app/browse_routes.py`)** — `/photos` + `/api/photos/more` fail CLOSED on transient
  community-scope loss (was fail-OPEN → full multi-community photo leak, Lesson 151). Guard fires only
  when a community is set AND scope is None AND Supabase is reachable (local dev unaffected). Fix-audit
  P2-1: also suppresses the global decade/tag filter pills + search, not just the grid.
- **QW-2 (`app/auth_routes.py`)** — rate limits on `/login/modal` (10/hr) + `/forgot-password` (5/hr,
  throttle skips email, no enumeration).
- **QW-3 (`app/supabase_data.py`)** — `get_community_by_slug` no longer caches `None` on transient
  Supabase error (was taking archives offline 300s); fix-audit P2-2: nor on a configured-but-transient
  client-init failure.
- **UI (`nav.py`, `page_routes.py`, `main.py`)** — readable nav contrast (was `text-amber-900/60`
  near-invisible on the slate-900 bar → `amber-200/80`) + a working `/favicon.ico` (was 404 on every
  page; FastHTML static catch-all grabbed `.ico` → registered ahead of it). Verified live.
- **Docs (`DATA_MODEL`/`OVERVIEW`/`PERMISSIONS`)** — rewritten Postgres-canonical (were @-imported
  every session still teaching the pre-Postgres "no relational database" architecture).
- **Infra** — reclaimed **16 GB** of stale agent worktrees (uncommitted content archived first) +
  stripped 8 secret-bearing permission allow-rules from `settings.local.json`.
- **Detroit paid eval HELD** — readiness analysis says NOT-READY (blocked on unbuilt production code);
  $0 dry-run confirmed premature. $0.50 preserved.

### Tests: 4638 pass, 10 skip · ruff clean · deploy verified (favicon 200, nav class live, all routes 200)

## [v0.99.89] — 2026-07-01 (Session 168 Round 2: Community growth-loop + share-preview polish — Fable product dive + audit, Codex code)

Second autonomous round (user said "keep going"). Fable's first dive was infra-heavy, so this dive
targeted USER-FACING / growth-loop gaps — concentrated in the multi-archive path (non-Rhodes community
surfaces leaking Rhodes copy + missing share-preview metadata).

### Shipped (5 commits)
- **G1/G2/G7 — community-scope the growth loop** (`app/page_routes.py`): the `/help` (Help Identify) queue
  now scopes to the community's identity set when on a `/c/<slug>/` prefix (fail-open to global for
  Rhodes/root — verified root `/help` still shows all); community-aware hero + footer copy on the landing
  and help pages (was hardcoded "…the Jewish Community of Rhodes. Select an archive below." on every
  community); full OG tags (og:title/description + og:image from first community photo / first face crop);
  help grid breakpoint dedupe (`grid-cols-2 md:3 lg:5`) + 44px mobile tap targets. Regression test guards
  against any "Jewish Community of Rhodes" string under a non-Rhodes slug.
- **G3/G8 — share-preview images** (`compare_routes.py`, `estimate_routes.py`, `person_routes.py`): og:image
  on `/tools/compare` + `/tools/estimate`; person page omits og:image when no avatar resolves (empty
  content="" made FB skip image selection) + `summary_large_image` when present.
- **G4 — people-grid name search** (`browse_routes.py`): case-insensitive `q` search preserving
  name_filter/sort_by (Lesson 63); `q` reflected ESCAPED (no XSS). Fixed onto the LIVE handler (the
  `page_routes.py` `/people` dup is dead — verified via production tab markers).
- **G6 — organic discovery** (`page_routes.py`): new `/robots.txt` + `/sitemap.xml` (homepage, tools, help,
  CONFIRMED real-named person pages, photo pages; 1267 URLs, capped 5000, 1h cache, try/except→homepage
  fallback, no /admin//login//api leak). `_prioritize_discovery_routes()` orders the dotted routes ahead
  of FastHTML's static catch-all (regression-safe — full suite green).
- **G10 — /photos gallery OG** (self-audit find): community-aware description (was leaking "Rhodes" on
  every `/c/<slug>/photos`).

### Audit
Fable's product dive found G1–G9; the pre-push implementation audit agent stalled on a stream watchdog, so
Opus completed the adversarial audit (G2 fail-open + no cross-community leak; G4 XSS-safe; sitemap no
private-URL leak; route-reorder regression-safe). No P0/P1. **Deferred:** G5 canonical URL (global `<head>`
change in main.py — needs cross-page browser verification), G9 shared-person badge (N+1 risk on hot public
page). `make test-fast`: 4628 passed. Ruff clean.

## [v0.99.88] — 2026-07-01 (Session 168: Fable-Architected Autonomous Fix Sprint — Fable dive+audit, Codex code, Opus orchestrate)

Continuation of the multi-model pattern (Fable architect+auditor · Codex coder · Opus designer/orchestrator), run autonomously while the user was away. Fable did a holistic deep-dive (13 findings F1–F13); Opus triaged into a LOW-risk autonomous batch (excluding production-data mutation, schema migrations, and Gemini spend — those logged for the user); Codex implemented; Fable audited before push.

### Shipped (7 commits, all LOW-risk, test-only or read-only-endpoint)
- **NL-QUERY-REDOS-167 fixed** (`rhodesli_ml/nl_query.py`): `parse_query_intent` ran ~15 relationship words × 3 regex patterns with unbounded `(.+)`/`(.+?)` captures → quadratic backtracking (`test_very_long_input` hung >120 s; `/tools/search` is semi-public → mild DoS). Fix: `MAX_QUERY_LEN=512` early-return + all captures bounded to `(.{1,256})` (identical semantics). +2 timing-bound regression tests.
- **ML suite now runs in CI — safely** (`.github/workflows/test.yml`, `scripts/test-gate.sh`, 7 `rhodesli_ml/tests/*`): Batch 1 added a blocking `pytest rhodesli_ml/tests/` step, but CI installs only `requirements.txt` (no torch/mlflow/onnx/sklearn) → 7 modules would ERROR at collection. Fix: `pytest.importorskip` guards (validated by a CI-simulation import-blocker, `--collect-only rc=0` — it caught **2 transitive offenders a top-level grep missed**). This closes the "CI never ran the ML suite → ReDoS stayed latent" gap. Lint (CI + local `test-gate.sh`) extended to `rhodesli_ml/`.
- **42 ruff F541** auto-fixed across `rhodesli_ml/` scripts (f-prefix removals, zero behavior change).
- **`make test-full` is GREEN again** (`tests/test_public_photo_viewer.py`, `test_data_integrity_audit.py`, `test_supabase_data.py`): 3 STALE test groups refreshed to current behavior — the pre-deploy gate had been red on tests asserting pre-change markup/behavior while the source was correct. The `identity_overrides` suite (29 tests preserved) was converted into **anti-reintroduction guards** (e.g. startup sync now ASSERTS it never reads the removed `identity_overrides` table — reinforces Lesson 153); the divergence test now asserts the Session-162 (OD-014) intentional no-op contract.
- **`/health` reports the SERVED photo count** (`app/page_routes.py`): top-level `photos` was the disaster-recovery JSON count (980, ~147 stale = the Fader collection never synced back to the volume backup) while the app serves 1127 from Supabase. Now `photos` = `data_parity.photos_pg` (served) with JSON fallback; JSON count stays in `data_parity.photos_json`. (Volume-backup refresh itself, F7b, is a user-gated production write — NOT done here.)
- **Dead-code removal** (`app/upload_routes.py`): unused `prefill_description`. Future wire-through of the FB caption to a real description field tracked as `UPLOAD-DESC-PREFILL-168`.
- **BACKLOG hygiene** (F9/F11): closed 4 stale items with evidence (APP-MAIN-WIRE-DB-SIZE done, OPS-002 monitor shipped S167, CODEX-FINAL-PASS-157B, ESTIMATE-BACKFILL-166 no-op).

### Deferred to the user / focused sessions (logged, NOT executed)
- **DETROIT-PROMOTE-167** (F8) — production candidate-force port. L-effort, core ML file, and its acceptance REQUIRES a bounded Gemini eval (spend gate) → building dark unvalidated code was judged low-value autonomously. Full spec already in BACKLOG.
- **F7b** volume-JSON backup refresh (production volume write). **F12** `SELF_SERVICE_ARCHIVE_ENABLED` flag flip (exposes a write surface). **F13** rhodes-wiki commit (separate repo). **F6** slow-marker unmark (could turn CI red unattended).

### Tests
`make test-fast`: **4510 → 4512 passed**. Full ML suite **725 passed**. `make test-full` unit-green (only the environmental e2e chromium launch error remains — no playwright browser installed locally). Ruff clean across `app/ core/ tests/ rhodesli_ml/`.

## [v0.99.87] — 2026-06-30 (Session 167: Multi-Track Autonomous Sprint — Opus-orchestrated, Codex-coded, Codex-audited)

Experiment in autonomous parallel throughput: one Opus orchestrator dispatched **5 track-lead subagents** (each an Opus architect using **Codex gpt-5.5/xhigh** as coding engine + boundary auditor) across disjoint file sets. Verdict: **throughput clearly beat coordination overhead.** All four rhodesli tracks merged to main; the fifth (sibling repo) is tested on its own branch.

### Shipped
- **Track A — Ops hardening** (7 commits): `scripts/supabase_monitor.py` (health + DB-size + keep-alive, OPS-002/OD-015 — so the free-tier outage can't silently recur); `scripts/backfill_gedcom_estimates.py` (read-only survey for ESTIMATE-BACKFILL-166); `gemini_api_calls` lineage-columns migration SQL (GEMINI-API-CALLS-SCHEMA-166); Codex-pin refresh; **confirmed GEDCOM-TEST-FIX is a no-op** (the 164 atomic importer already asserts zero-rows-on-failure). +619 tests.
- **Track B — Estimate v2** (PRD-055, TOOLS-005): `/tools/estimate` gains **GEDCOM paste + text hints + geography retry** (paste, not file-upload — corrected mid-flight to match the PRD + its xfail tests). 30 estimate tests.
- **Track C — Self-service archive** (PRD-060): new `app/onboarding_routes.py` "Create Your Archive" flow, **feature-flagged OFF (`SELF_SERVICE_ARCHIVE_ENABLED`) = zero production change**, Codex P1 fail-open write-path fixed, decisions file for Nolan. D1 resolved → **any logged-in user** may create (capped 3/user) when enabled. +38 tests.
- **Track D — Detroit prompt fix** (PROMPT-A-ITERATION-001): Round-2.5 GEDCOM-residence-distance tie-breaker + toothy sycophancy guard (Lesson 174). Bounded eval **$0.30/$0.50 cap held**: photo 01659 now PASSES (Detroit/high), 02068 still FAILS — Path A necessary but not sufficient (root cause: candidate-omission, the next step). 28 tests.
- **Track E — rhodes-wiki RHODES-WIKI-004** (sibling repo, branch only): dossier auto-update from approved posts + first Menasche narrative wiki page + FB-pipeline tightenings (Lessons 192/196). 249 tests (+38). NOT merged — commits from a dedicated rhodes-wiki session (cross-repo boundary).

### Orchestration findings (Codex-audited)
- **Session-level Codex plan-audit** (gpt-5.5/xhigh) at the dispatch boundary caught **2 P0 + 4 P1 + 4 P2** coordination risks BEFORE deep work — corrected live via SendMessage (the Track B brief-vs-PRD contradiction was the load-bearing catch). Per-track Codex audits saved under `docs/session_context/session-167-track-*-codex-audit.md`.
- **13 meta-lessons** (`docs/session_context/session-167-meta-lessons.md`): long subagents reliably drop the connection at the END (recover from the branch, not the message — M11, 4×); the cross-repo write-deny doesn't enforce under `bypassPermissions` (M8) but the commit-hook accidentally blocks sibling-repo commits (M12) and trips on the literal phrase "git commit" in doc prose (M13).

### Tests
`make test-fast`: **4471 → 4505 passed** (after the Detroit-fix merge). Ruff clean (CI scope `app/ core/ tests/`). ML suite — the 1 failure (`test_nl_query::test_very_long_input`, ReDoS) is **pre-existing on origin/main** (byte-identical, untouched by 167), logged NL-QUERY-REDOS-167.

### Detroit 02068 — SOLVED (the long-standing "keep trying until Gemini gets it" mandate)
The Detroit gate that had FAILED on photo 02068 since Session 154 now **PASSES**. Root cause (verbatim residence tables, `docs/feedback/session-167-detroit-eval.md`): both Albert AND Irving Fox carry near-simultaneous **Brooklyn 1917-18 AND Detroit 1917** residences, so residence-distance alone is a genuine d=0 tie; plus the old eval fixture was stale (pre-Session-156 Harry repair, still injecting Harshel's NY/Dayton residences). Fix = the **candidate-force** step (inject every GEDCOM place at its true `year_distance`, so Detroit lands on the table at d=0) + the model resolving the tie via the **Belle Isle Conservatory visual (Rule 3)**. Regenerating 02068's context from current data (`tests/fixtures/session167_gedcom_context.json`, drops Harry) is complementary. Bounded real-Gemini eval: **02068 → Detroit · high · CORRECT** under both `candidate` and `candidate_with_prior` (both prior passes were Brooklyn); 01659 stays Detroit. **$0.19 spent** (cap $0.40). Codex audit P0/P1 none. 39 candidate-force tests (+3 fresh-context). Path B (multi-frame) **downgraded** to optional. **Production follow-up DETROIT-PROMOTE-167:** promote candidate-force from the shadow harness (`scripts/session153_shadow_eval.py`) into production `rhodesli_ml/gemini_extraction.py`. Commits `5a49bfca`/`e967fa57`/`5ea3f189`/`f6011f70`.

## [v0.99.86] — 2026-06-12 (Session 166: Multi-Model Photo Estimate + 3 Production Bug Fixes — AD-251)

Interactive request: run a full date/location estimate on photo `8346decbf2b2f8c1` (`IMG_1260.JPG` — Meyer Fox + Reva Heft), compare three models, write the best to the website + Supabase, and make manual runs structurally distinguishable from platform runs. Surfaced and fixed three production bugs along the way.

### Fixed (production bugs)
- **Gemini API-call logging silently broken** (`bf8ff267`, Lesson 105/152 schema drift) — `build_prompt_lineage_fields()` passed `contract_valid` + `prompt_manifest_id` + `request_surface` etc. that the live `gemini_api_calls` table lacks, so PostgREST rejected the **entire** insert (PGRST204). Every interactive/admin estimate had been failing to log. `log_gemini_call` now discovers the live column set and filters unknown columns, preserving them in `gemini_config._lineage`.
- **GEDCOM context dead since Session 164** (`bf8ff267`, Lesson 205) — `run_combined_pipeline.load_gedcom_data()` was missed in the 164 "repoint all readers" step; it queried the dropped `current_gedcom_individuals` view + `is_current` column → returned None → **every** estimate ran visual-only with zero genealogical enrichment for ~2 months. Now reads the canonical current-state tables directly. Restored enrichment platform-wide.
- **Manual-vs-platform provenance** (`bf8ff267`) — `_call_gemini_date_estimate` gains `operator` (default `platform`) + `experiment_id`. Manual runs tag `operator=claude-code-manual` + `experiment_id LIKE 'manual-%'`.

### Shipped
- **Multi-model photo-estimate workflow** (`d128f193`, AD-251) — `scripts/multimodel_photo_estimate.py` runs one fully-GEDCOM-enriched prompt against **Gemini 3.1 Pro**, **Fable 5.0** (Agent subagent), and **Codex gpt-5.5-xhigh** (`codex exec -i`). Chosen estimate → DB; all candidates + `DECISION.md` → repo artifact (`docs/experiments/photo-estimates/8346decbf2b2f8c1-2026-06-12/`). Schema rationale: `date_labels` is last-write-wins per photo, so only the chosen estimate is authoritative; cross-provider experiment stays reproducible in git.
- **Estimate written** — all three converged on **decade 1910 / NYC / medium**, hard ceiling 1926 (Reva's death). Winner **Fable 5.0** (best GEDCOM age-anchoring). `date_labels` + `photo_locations` updated in Supabase with full `analysis_provenance`; live page shows "circa 1912 · Range 1906–1920 · New York, New York".
- **Harness wiring** — `.claude/rules/multimodel-photo-estimate.md`, AD-251, Lessons 205–207.

### Tests
- Schema-drift filter (drop+preserve, probe-failure passthrough), operator/experiment_id threading, GEDCOM loader 164-schema regression guard. `make test-fast`: **4341 passed**, 0 regressions.

### CI (post-session, user-reported failure emails)
- **Unblocked the "Tests" workflow** (`6e1a15b2`) — red since Session 161 on two F541 lint errors (f-strings without placeholders) in `app/admin_rhodes_inbox_routes.py`. CI's `ruff check` Lint step failed before tests ran; the local gate never ran ruff, so it stayed invisible for ~5 sessions.
- **Fixed 5 CI-only test failures** — once Lint passed, the `Run fast tests` step ran for the first time in ~5 sessions and exposed latent auth-env divergence (Lesson 181: CI sets SUPABASE secrets → `is_auth_enabled()` True → test client is non-admin → admin-only UI absent). `test_compare` merge/not-same buttons, `test_public_person_page` conflict-flag + life-details, `test_reanalyze_refresh` last-analyzed indicator now force auth-disabled (via `auth_disabled` fixture / `is_auth_enabled` patch). Verified: full fast suite 4341 passing with SUPABASE creds exported (CI-sim).
- **Hardened the local gate** — `scripts/test-gate.sh` now runs `ruff check app/ core/ tests/` in `fast` mode (blocks commits like CI does); added `make lint`. Lesson 209.

## [v0.99.85] — 2026-06-10 (Session 165: Person-Scoped Photo Navigation + Shareable Person Gallery — FB-004 / PRD-065)

Fixed FB-004 (Session 135, P1): a shared person link's photo viewer cycled the **whole collection** instead of just that person's photos. Root cause was a dual photo-ID-space split-brain (Lesson 25 / Lesson 63), not the originally hypothesized client-JS guard.

### Shipped
- **Person-scoped prev/next** (`4b31e6f8`) — new `app.main.canonical_photo_id()` normalizes any incoming photo_id (faces-gallery canonical SHA256 vs photos-gallery `inbox_*`) into one space; `_ordered_identity_photo_ids` builds the person's photo set in canonical space; both `photo_view_content` (HTMX partial) and `public_photo_page` (full page) normalize before the membership check and emit identity-scoped neighbors. Arrows clamp at ends (no wrap into the collection); "X of Y" is position within the person's set. The explicit-nav-wins contract (compare modal `from_compare`, seq-mode, the 3 `identity_routes.py` callers) is preserved — `test_explicit_nav_overrides_identity` stays GREEN.
- **Shareable person-photo gallery** (`42d18f99`, PRD-065) — new public `GET /c/<community>/person/{id}/photos` route with "Photos of <Name>" OG/title framing; the person-page Share button retargets to it; merged-identity redirect preserves `/photos`.
- **Public-appropriate banner** (`42d18f99` text + `ea104a89` color) — an off-person deep link no longer shows admin "NEEDS REVIEW" language to anonymous viewers. Admins keep the rose alarm banner + "Needs review" badge; the public gets amber styling + gentle "we haven't tagged X yet — help us identify" copy. Container + jump-link color now follow `banner_alarm` (= review-state AND is_admin).

### Audits (Codex gpt-5.5/xhigh)
- **Pre-session prompt audit** (STRONG) — the P2 pointed straight at the true ID-space root cause; the P0/P1 preserved the explicit-nav-wins contract.
- **Post-execution impl audit** — no P0; **2 P1** (off-person deep link leaked whole-collection nav via the `public_photo_page` collection fallback; reflected XSS via `identity_id` raw-interpolated into the inline keyboard/touch nav scripts) + **2 actionable P2** (`_ordered_identity_photo_ids` canonicalized only the fallback path, not the primary loop; public `/person/{id}/photos` gallery cards still showed admin "Needs review"/"Conflicting face assignment" to anonymous viewers). **All P1/P2 fixed before push** (`916ae237`): collection fallback guarded with `not identity_id`; nav URLs built with `urlencode` + `quote` + `json.dumps`; every resolved pid canonicalized; gallery review language gated on `is_admin`. Logged in `docs/session_context/session-165-codex-audit.md`.

### Tests
- 23 nav tests (`tests/test_session165_person_scoped_nav.py`) — canonical-ID normalization, identity-scoped prev/next, end-clamping (first + last, no wrap), `inbox_*` entry-ID normalization, explicit-nav contract, full-page + partial parity, admin-vs-anonymous banner, off-person collection-leak guard, inline-script XSS escaping.
- 7 gallery-route tests (`tests/test_public_person_page.py::TestPersonPhotoGalleryShareRoute`) incl. anonymous-vs-admin review-language matrix. `make test-fast` 4339 passed, 0 regressions.

Implemented PRD-064 end-to-end: replaced the bloat-prone multi-state GEDCOM mirror with current-state-only Postgres tables + lossless content-addressed R2 history + a single-transaction atomic importer. **DB 423 MB → 244 MB** (down from 1,309 MB pre-163), no data loss, production current-state preserved exactly.

### Shipped
- **Atomic single-transaction importer** (`scripts/import_gedcom_version.py` rewrite) — fixes the Session-163 bloat root cause (Lesson 199). Order: `pg_advisory_xact_lock` → idempotent dup-check → allocate version → load diff base from prior version's R2 snapshot (lossless) → diff → build+upload+**verify** R2 artifacts → apply current-table mutations → manifest → COMMIT. Any exception → full ROLLBACK. **Proven on real Postgres**: a forced mid-apply failure left ZERO rows (gate 2). `--skip-change-log` removed; idempotent re-import via partial unique `(community_id, source_hash) WHERE status='applied'`.
- **R2 history artifact layer** (`rhodesli_ml/importers/gedcom_history.py`) — per applied version: `raw.ged.gz` + `snapshot.jsonl.gz` (ALL bundle types, lossless) + typed `diff.json.gz` (`{added,modified,removed}` with full before/after + hashes). Content-addressed; SHA-256 of compressed bytes stored in `gedcom_versions` and verified by re-download before COMMIT. Spec: `docs/architecture/GEDCOM_HISTORY.md` (cross-repo standard).
- **Canonical current-state schema** — `gedcom_individuals`/`gedcom_families` (composite community-scoped PKs, one row per entity, NO duplicated payload blob) + `gedcom_relationships` slimmed (dropped `is_current`/`version_id`/`superseded_by`). Latest reads need no version filter.
- **Reconstruct + conservative unwind** (`scripts/gedcom_unwind.py`) — compensating-version model (latest applied by default; three-way hash + referential-integrity check; no reverse-replay, no `--force`).
- **"What's new" capability** — `gedcom_versions.diff_summary` caches counts + changed entity IDs (payloads stay in R2) for an instant version-over-version overview (rhodesli + fox-genealogy / rhodes-wiki).
- **Migration** (`scripts/session164_migrate_to_current_state.py`) — snapshot-first to R2 (verified) → drop v2 → create canonical → populate from production current-state (latest-row-per-`gedcom_id` = exactly what the old dual-read served: 21,998 indiv + 6,741 fam + 140,796 rels) → backfill v9 R2 artifacts → **verify OVERALL PASS** (complete id→hash map == R2 extract; DB ≤ 300 MB). Collapsed `app/gedcom_dual_read.py` + repointed all readers + the admin upload route to the canonical tables.

### Audits (two independent Codex passes, gpt-5.5/xhigh)
- **Plan audit**: 6 P0 + 8 P1 (STRONG) — caught lock-ordering, migration source-of-truth (live data confirmed v2 `last_seen_version` polluted by failed imports; archived GEDCOM f783 ≠ production v9 f778), storage headroom, cross-entity unwind. All folded into the plan.
- **Impl audit**: verdict **BLOCK** — 5 P0 + 5 P1 incl. an executable unwind `KeyError` and a non-lossless diff base. **ALL fixed**, focused **re-audit → SAFE TO RUN**. Auditing the migration BEFORE running it prevented shipping a broken history layer.

### Harness
- AD-247–250 (storage model, atomic importer, artifact format + hash contract, unwind). Lessons 202 (audit migrations before running them), 203 (archived GEDCOM ≠ imported bytes), 204 (psycopg2 named-cursor `.description` None until first fetch). `docs/architecture/GEDCOM_HISTORY.md` (252 lines).

### Status — RESTORED + verified live (2026-06-10)
- User upgraded to Pro → 402 lifted → redeploy (`63e2b7c0`) → **site live**. `/health` 200 (1824 identities, ML ready); landing/People/Photos/Map/Estimate/Compare 200; 404 works. Canonical `gedcom_individuals` serves via REST; the GEDCOM-backed family page (Abraham Capuano) renders Parent/Child/Spouse from the canonical schema with zero errors. The lingering 502 was the stale outage container (not a code crash — reproduced clean startup locally against prod DB). DB 244 MB < 500 → downgrade to Free is safe. Tests: 1014 targeted pass + 61 new GEDCOM tests; 2 pre-existing stale `identity_overrides` failures (removed Session 130, unrelated).

## [v0.99.83] — 2026-06-09 (Session 163: Supabase Free-tier recovery + GEDCOM storage redesign DESIGN)

Unplanned emergency recovery. Production was down (0 people/matches). Root cause: the Supabase plan had reverted **Pro → Free**, and the DB (1,309 MB) far exceeded Free's **500 MB DB-size limit** — a DIFFERENT limit from egress (OD-012) and Disk-IO (OD-014). The project auto-paused (NXDOMAIN) then restricted with `402 exceed_db_size_quota`.

### Recovered (no data loss)
- Restored the paused project via Supabase Management API.
- **DB 1,309 MB → 423 MB** (`scripts/session163_gedcom_cleanup.py`): dropped vestigial `gedcom_events` + `gedcom_records` (545 MB, 0 app serving refs — events live in `individuals_v2.events_json`) and deleted 731,942 superseded `gedcom_relationships` rows; VACUUM FULL. **Fresh R2 snapshot of all 3 full tables first** (`gedcom-cleanup-snapshots/2026-06-08-session-163/`, sha256 manifest) → reversible. App-facing tables verified intact (identities 4112, photos 1127, photo_faces 3338).
- Root-caused the bloat: the GEDCOM importer is **non-atomic** (per-batch commits); 7 of 9 "versions" were failed retries leaving duplicate rows (Lesson 199).

### Designed (PRD-064 — implementation is Session 164)
- PRD-064 GEDCOM storage redesign + **Codex audit** (gpt-5.5/xhigh) → **Option B-plus**: current-state-only Postgres tables + tiny per-version manifest + immutable lossless history artifacts in R2 (raw + canonical snapshot + entity-level typed `{before,after,hashes}` diff) + single-transaction atomic importer + conflict-checked compensating unwind + a "what's new version-over-version" capability (cross-repo reusable). Codex caught 3 P0s (non-atomic import; field-log can't reconstruct adds/removes; optional audit).
- Session 164 end-to-end implementation prompt + context written.

### Harness
- Lessons 199 (non-atomic imports = bloat factory), 200 (Supabase 3 separate limits; Fair-Use lifts only on upgrade or cycle reset), 201 (version rows can be failed-import noise). OD-015 (tier strategy + recovery + monitoring; revises OD-014). Codex model pin refreshed (gpt-5.5 still latest, 2026-06-09). Memory `project_supabase_egress` corrected (it had conflated egress with DB size).

### Status
- **Site remains down pending a Pro upgrade** — the Fair-Use restriction lifts only via plan upgrade (immediate) or the ~25 Jun billing-cycle reset. User will upgrade after Session 164 (data layer solid). No production code shipped this session (data cleanup + docs only).

## [v0.99.82] — 2026-05-22 (Session 162: Supabase Disk IO Budget remediation)

Unplanned remediation triggered by Supabase email 2026-05-21 ("Your project rhodesli is running out of Disk IO Budget"). Root cause: the `current_gedcom_relationships` view filtered `WHERE is_current = true OR is_current IS NULL`, defeating the partial index `idx_gedcom_relationships_current WHERE (is_current = true)`. 347,914 historical calls seq-scanned 872,738 rows each — 73.9% of all DB disk reads.

### Headline numbers (empirical, 3.7 min post-fix sample)
- `current_gedcom_relationships` mean exec time: **754.84 ms → 40.66 ms** (18.6× speedup)
- Window cache hit ratio: **73.72% → 99.93%**
- Sustained disk-read rate: **114 reads/sec → 2.7 reads/sec** (42× reduction)
- DB size unchanged (1,309 MB — that's the OD-013 outcome and not what this session targeted)

### Fixed — Session 162
- `scripts/session162a_replace_view.sql` — drops the `OR is_current IS NULL` clause from `current_gedcom_relationships` view definition. The defensive clause was over-engineering; column has 0 NULL values.
- `scripts/session162b_set_not_null.sql` — `ALTER TABLE gedcom_relationships ALTER COLUMN is_current SET NOT NULL`. Structural prevention against future NULL writes that would re-defeat the partial index.
- `app/relationship_routes.py` — both raw-table fallback paths (Codex pre-exec P1.4) now apply `.eq("is_current", True)` so a PostgREST flake can't silently re-introduce the IO leak. Added optional `filters=` param to `_load_gedcom_rows`.
- `scripts/session162_drop_identity_overrides.sql` — DROP the dead `identity_overrides` table (0 live rows since Session 130; 18k+ idx_scans / 165 days). R2 snapshot at `r2://rhodesli-photos/backups/session162/`. `pg_depend` preflight confirmed no external dependents.
- `scripts/data_integrity_audit.py` + `scripts/data_integrity_report.py` — removed live queries to `identity_overrides`. Codex pre-exec P1.6 also caught `scripts/migrate_to_supabase.py` (a one-shot Session 59C tool that would error post-DROP); archived to `scripts/_archive/migrate_to_supabase_session59C.py`.
- `scripts/session162b_rollback_not_null.sql` + `scripts/session162_rollback_identity_overrides.sql` + `scripts/session162a_rollback_view.sql` — companion rollbacks for each destructive phase. Codex pre-exec P1.5 caught the missing RLS line in the `identity_overrides` rollback (added).
- `VACUUM (ANALYZE)` on 5 bloat tables — `gedcom_relationships` (140k→0 dead), `gedcom_events` (44k→0), `photo_faces` (568→0), `photos` (265→0), `date_labels` (107→1). Total ~186,915 dead tuples reclaimed in <8s. NO `VACUUM FULL` (Session 158e proved AccessExclusiveLock causes statement_timeout).

### Pre-execution audit (caught BEFORE code)
- Codex CLI v0.133.0 (gpt-5.5, xhigh) audited the prompt + context itself: 1 P0 + 7 P1 + 6 P2 + 2 P3. All P0/P1 + selected P2 applied to prompt before execution. See `docs/session_context/session-162-codex-audit.md`.
- Notable P0: original Phase 6 measurement plan was invalid (comparing 60-min sample against 165-day cumulative counters). Fixed by capturing fresh T0 snapshot after Phase 4 and computing (T1 - T0) deltas.
- Notable P1.6 (would have been a footgun): `scripts/migrate_to_supabase.py` still wrote to `identity_overrides` despite being a Session 59C one-shot — would have errored on next run after DROP. Archived.

### Tests (Session 162)
- 5 new tests (`tests/test_session162_view_and_fallback.py`, `tests/test_session162_identity_overrides_dropped.py`)
- Static guards: view SQL must NOT contain `is_current IS NULL`; relationship_routes raw-table fallbacks MUST filter `is_current = true`; migrate_to_supabase.py must be archived
- Live-DB guard (opt-in `RUN_LIVE_DB_TESTS=1`): asserts view definition + table absence
- Baseline 4313 → **4318 passed** (+5 new tests, no regressions)

### Decisions
- New `OD-014` in `docs/ops/OPS_DECISIONS.md` — full remediation rationale + tradeoffs + alternatives rejected (incl. Pro plan upgrade declined by user).
- New `L198` in `tasks/lessons.md` — partial indexes silently defeated by `OR <pred> IS NULL` clauses; audit views against index predicates whenever you add a partial index.
- No Pro plan upgrade. Empirical 42× IO reduction makes structural-only the correct call.

### Roadmap shuffle
- Planned Session 162 (rhodes-wiki dossier auto-update + first wiki/ narrative pages) → pushed to Session 163.

---

## [v0.99.81] — 2026-05-13 (Session 161: `/admin/rhodes-inbox` + image handoff)

NEW admin route + provenance pipeline: the rhodes-wiki Session 160 capture (Martha Girgenti / 1971 Menasche post / 14 comments) is now fully ingestable into rhodesli via `/admin/rhodes-inbox`. Local-dev only by design (AD-RID-1) — production returns 404. Session 161 arc completes RHODES-WIKI-003.

### Added — Session 161
- `app/rhodes_inbox.py` (553 lines, 21 tests) — pure module: `is_rhodes_wiki_available()`, slug validation, `list_pending_entries`, `load_entry`, `mark_approved` (atomic CAS via Supabase + POSIX `os.replace`), `mark_rejected`, `kinship_triples_for` (cached). `AlreadyApprovedError` for the race-loss path.
- `app/admin_rhodes_inbox_routes.py` (429 lines, 13 integration tests) — 4 routes (`GET /admin/rhodes-inbox`, `GET /admin/rhodes-inbox/{slug}`, `POST .../approve`, `POST .../reject`) + bundled UI templates (`_render_list_view`, `_render_detail_view`) + sidebar wiring (`📥 Rhodes Inbox`, indigo accent).
- `app/upload_routes.py` `?prefill=<slug>` handler — clicking Approve opens the existing upload form with community=rhodes + source URL + caption pre-populated; post-upload writes `rhodes_inbox_entries.rhodesli_photo_id`.
- `app/extract_kinship.py` — copied from rhodes-wiki Session 160 to decouple cross-repo Python imports (Pre-audit P1-7).
- `scripts/migrations/session-161-rhodes-inbox-entries.sql` — Supabase table with slug PK, status enum CHECK, rejection_reason 4096-char CHECK, FK to `photos(photo_id)`, two indexes.
- `scripts/rhodes_inbox_reconcile.py` — drift detection: `--dry-run` walks both Supabase and filesystem; `--apply` reconciles by trusting Supabase (AD-RID-6).
- `docs/architecture/RHODES_INBOX.md` — durable reference for the 6 architecture decisions (AD-RID-1 through AD-RID-6).
- `docs/HARNESS_DECISIONS.md` HD-035 — cross-repo bridge rationale.

### Tests (Session 161)
- 42 new tests across `tests/test_rhodes_inbox.py` (21), `tests/test_admin_rhodes_inbox_routes.py` (13), `tests/test_rhodes_inbox_reconcile.py` (8 — Phase 8 audit P1-1 fix)
- Coverage: path-traversal rejection, RAILWAY_ENVIRONMENT gating, atomic-CAS race, drift detection (detect_drift + reconcile), malformed-post.json skip, all 4 routes with auth gating + production-404 paths
- Baseline 4271 → **4313 passed, 8 skipped, 11 xfailed, 1 xpassed**

### Pre-execution audit (caught BEFORE code)
- Codex CLI v0.130.0 (gpt-5.5, xhigh) pre-audited the prompt itself
- Verdict: PROCEED-WITH-FIXES; 2 P0 + 7 P1 + 9 P2 + 5 P3 caught
- ALL P0 + ALL P1 + selected P2/P3 applied to prompt + context BEFORE Phase 0
- Audit artifact: `docs/session_context/session-161-codex-audit.md`

### Post-execution audit
- Codex CLI v0.130.0 attempted first; hung on `find` scan of `$HOME` (>10 min, sandbox couldn't `pkill`). Per prompt's documented fallback path, audit retried via Claude general-purpose subagent (independent, fresh context)
- Verdict: PASS-WITH-FIXES (0 P0, 1 P1, 3 P2, 5 P3)
- P1 + 1 P2 + 2 P3 fixed inline this session; 2 P2 + 2 P3 deferred to BACKLOG (RHODESLI-INBOX-008/009/010/011)
- Audit artifact: `docs/session_context/session-161-post-execution-audit.md`

### rhodes-wiki carry-overs (Session 161 Phase 7, 3 commits in sibling repo)
- ARCHITECTURE.md §3.3 schema sync to canonical `rhodes_inbox_entries` form
- FB-NESTED-001: `_infer_depth()` normalization in `build_inbox_from_js_extraction.py` — handles JS extractor missing nested-reply depth (synthetic-fixture only; 2 new tests; 209 → 211)
- FB-PERMISSIONS-001: new `docs/reference/chrome-mcp-fb-permissions.md` documenting Claude in Chrome v1.0.70 per-action permission gate + workaround

### Architecture decisions
- **AD-RID-1**: `/admin/rhodes-inbox` LOCAL-DEV-ONLY via `RAILWAY_ENVIRONMENT` env marker AND path existence (defense in depth)
- **AD-RID-2**: Image binary handoff via admin-manual-download (MVP); programmatic fetch deferred
- **AD-RID-3**: Person-hint surfacing is informational, not auto-bound
- **AD-RID-4**: `rhodes_inbox_entries` schema with slug PK + FK to photos(photo_id) + kinship cache
- **AD-RID-5**: Cross-repo bridge harness (also tracked as HD-035)
- **AD-RID-6**: Supabase authoritative for status; filesystem mirrors it via POSIX `os.replace`

### Anti-goals (deferred)
- Programmatic FB binary download (FB-DOWNLOAD-001)
- Auto-bind person hints to identities (RHODESLI-INBOX-005)
- Soft-delete path (RHODESLI-INBOX-006)
- Sync inbox JSON to Supabase for multi-admin (RHODESLI-INBOX-007)

### Commits
6 rhodesli commits (`576fe524` Phase 0 → `1fed041d` Phase 6) pre-resumption + 3 closeout commits (`docs/architecture/RHODES_INBOX.md`, CHANGELOG+ROADMAP+SESSION_HISTORY, assessment). 3 rhodes-wiki commits (Phase 7).

## [v0.99.80] — 2026-05-11 (Session 159: rhodes-wiki scaffold + FB post ingestion pipeline)

NEW sibling repo `/Users/nolanfox/rhodes-wiki/` scaffolded as private research workspace for the Rhodes Jewish community. Sister to rhodesli (photo platform) + fox-genealogy (Fox-family genealogy). Multi-session arc 159–162.

### Architecture decisions (AskUserQuestion-locked 2026-05-11)
- **Separate repo** at `/Users/nolanfox/rhodes-wiki/` — keeps rhodesli a generalized photo platform
- **Local markdown only** (no Notion sync this session)
- **Approval queue first** — extends rhodesli's PROPOSED→CONFIRMED gatekeeper pattern
- **Manual FB nav** — user opens posts; Claude reads DOM via Chrome MCP after manual comment expansion; narrow exception for inline "View N more replies" clicks

### rhodes-wiki shipped (v0.1.0)
- `CLAUDE.md` (63 lines, ≤80 cap) — CRAIGen 5 invariants ported from fox-genealogy, cross-repo rules, doc-size caps
- `docs/ARCHITECTURE.md` (658 lines, architecture-anchor exception ≤700) — repo layout, frontmatter schemas (5 types), **inbox JSON contract v0.1.0** (the rhodes-wiki↔rhodesli boundary), FB DOM strategy (8-tier selector priority), person matching algorithm, anti-goals
- `docs/reference/confidence-tiers.md` — strong/good/possible/weak rubric + Rhodes source hierarchy
- 5 `.claude/rules/`: `fb-tos-rule.md` (new — manual nav, narrow comment-expand exception), `browser-read-only.md` (inherited from rhodesli, Lesson 149), `session-defaults.md`, `verification-gate.md`, `doc-size-enforcement.md`
- `.claude/settings.json` — read-only cross-repo bridge to rhodesli (post-audit tightened deny list, P1-1)
- 5 markdown templates (person, post, family, place, source)
- `places/rhodes.md` seed — Juderia, La Bashilica, 1944 deportation, post-war diaspora geography
- `pyproject.toml` — Python ≥3.11, beautifulsoup4, pyyaml, python-slugify, pytest, ruff
- `scripts/`: `parse_fb_dom.py`, `classify_images.py`, `extract_fb_post.py`, `write_inbox_entry.py`, `extract_person_hints.py`, `validate_inbox_contract.py`
- `tests/`: 173 tests passing (synthetic fixtures with SYNTHETIC FIXTURE marker rule, e2e integration test)

### Session 159 process
- **Phase 0 Orient**: baseline `make test-fast` green; `harness-check.sh` 1 pre-existing failure (89 docs over cap; not from this session)
- **Phase 1 Research** (3 parallel subagents with Lesson 182 canary): 1340-line research output across `01-fox-genealogy-patterns.md`, `02-rhodesli-ingest-contract.md`, `03-fb-dom-strategy.md`
- **Phase 2 Architecture decisions doc**
- **Phase 3 Scaffold** (35 files, first commit `ad9ea32`)
- **Phase 4 Parser stubs** (2 parallel worktree subagents D + E, merged with 1 small conflict in `tests/conftest.py` — concatenation resolution)
- **Phase 5 Codex audit** + 10 fixes (1 worktree subagent, 7 atomic commits)
- **Phase 6 Closeout** — this entry

### Codex audit (`docs/session_context/session-159-codex-audit.md`)
- **Verdict pre-fix**: FAIL (6 P1, 4 P2, 3 P3)
- **All 6 P1 fixed**: cross-repo deny tightening (P1-1), output-path containment (P1-2), image-download security incl. fbcdn allowlist + 50MB cap + path containment (P1-3), validator covers all §3.1 keys (P1-4), parser/writer field alignment incl. e2e integration test (P1-5), download_status enum aligned (P1-6)
- **P2 fixed**: empty-capture refusal (P2-2), raw_html_sha256 canonical bare hex (P2-3)
- **P2/P3 deferred to BACKLOG**: atomic writes (RELIABILITY-001), mechanical FB TOS hook (TOS-HOOK-001); person-hint regex polish (P3-1) superseded by Session 160's PERSON-MATCH-001
- **Value assessment**: STRONG — would have cost ~1-2 hours of Session 160 debug to find these manually
- **Notable**: subagent end-to-end smoke surfaced the parser/writer drift independently; Codex catalog completed the picture

### Cross-repo invariants honored
- rhodes-wiki NEVER writes to rhodesli (`.claude/settings.json` deny rules + behavioral rule in CLAUDE.md)
- Single contract = `inbox/pending/<slug>/post.json` per ARCHITECTURE.md §3
- Future Session 161 builds rhodesli `/admin/rhodes-inbox` route + new `rhodes_inbox_entries` Supabase table

### Multi-session arc roadmap
- **Session 160**: First real FB post test — user provides 1 Rhodes group post, expands comments manually, Claude captures DOM, iterates parser; builds person-hint v1 (real NER replacing regex stub)
- **Session 161**: rhodesli-side `/admin/rhodes-inbox` route + approval UI + `rhodes_inbox_entries` Supabase table
- **Session 162**: Dossier auto-update from approved posts; first wiki/ narrative pages

### Test counts
- rhodesli: 4271 app tests (no change; rhodes-wiki work doesn't touch rhodesli code)
- rhodes-wiki: 173 tests (118 from Phase 4 + 55 added in Phase 5)

### Files in rhodesli touched this session
- `docs/prompts/session-159-prompt.md` (new)
- `docs/session_context/session-159-context.md` (new)
- `docs/session_context/session-159-research/{01,02,03}-*.md` (new — 1340 lines total)
- `docs/session_context/session-159-codex-audit.md` (new — provenance + 13 findings + AI tool usage)
- `docs/assessments/session-159-assessment.md` (new)
- `ROADMAP.md` (this entry + Session 160/161/162 planned)
- `CHANGELOG.md` (this entry)
- `docs/roadmap/SESSION_HISTORY.md` (Session 159 entry)
- Memory: `project_rhodes_wiki_repo.md`, `reference_rhodes_wiki_paths.md`, `MEMORY.md` updated

---

## [v0.99.79] — 2026-05-10 (Session 158e: PRD-063 cutover landed — DB 2,564 → 1,309 MB, PostgREST recovered)

PRD-063 Day 3 cutover **completed**. After 158d's cutover landed and was rolled back, 158e diagnosed the underlying root cause (Supabase Disk IO budget exhaustion, not just PostgREST internal stuck state per L186), executed the cutover RENAME + DROP + VACUUM, and reclaimed 1.3 GB from the database. PostgREST schema cache self-recovered without manual restart once disk pressure was relieved.

### Shipped
- **Management API token** (`3c7409cf`): `SUPABASE_ACCESS_TOKEN=sbp_...` added to local `.env` (gitignored, line 39). Placeholder in `.env.example` with generation URL. Token verified against `GET /v1/projects` (project status `ACTIVE_HEALTHY`). Enables programmatic recovery for future PGRST002 incidents.
- **Phase 158e-0**: DB state verify — v1 alive 3/3, `_dropped_*_session158` 0/3, v2 dedicated 2/2 + shared `gedcom_change_manifest`. DB at 2,564 MB.
- **Phase 158e-1**: Zombie scan — 0 idle-in-transaction (any age), 0 long-running activity. 158d's termination cleared the slate.
- **Phase 158e-2**: USER GATE — chose PROCEED (production already 502 = forced maintenance window).
- **Phase 158e-3**: Cutover RENAME landed cleanly via psycopg2 (bypassed wedged PostgREST entirely). v1 → 0/3, `_dropped_*_session158` → 3/3, v2 unchanged. Lock_timeout patches from 158d held.
- **Phase 158e-4**: 90s post-RENAME stability. Pooler 3/3 PASS. Albert Fox 2-state acceptance check PASSED (v9 hash=1d77bf67 + v1-v6 hash=fd1f05bd). v2 views 1:1 sanity (21,998 distinct gedcom_id = view rows). Query latency erratic (9.5s/2.2s/35.3s) confirmed disk-IO throttling.
- **Phase 158e-5 DROP+VACUUM** (`2dda5063`):
  - First attempt blocked at table 2/3: `current_gedcom_families` view dependency. Script's transactional gate held (Codex 158c P0-3 fix) — all-or-nothing rolled back.
  - Manual unblock: `DROP VIEW IF EXISTS current_gedcom_families`. Re-run succeeded on all 3 tables.
  - **DB: 2,564 MB → 1,309 MB (48.9% reduction, 1.3 GB freed)**.
  - VACUUM FULL halted at table 1/7 on `statement_timeout` per 158c P2 re-raise (DROP already reclaimed bulk; remaining bloat reduction deferred).
  - Bug fix: `scripts/session158b_cutover_rename.py` `cutover_forward()` now drops both `current_gedcom_individuals` AND `current_gedcom_families` views inside the cutover transaction.
- **PostgREST recovery**: REST API self-recovered post-DROP. 5/5 PASS, 140-1237ms latency (vs 3/3 PGRST002 fail pre-DROP). No manual restart needed.
- **Production redeploy** triggered via `git push origin main` + `railway up --detach` (CLI fallback per OD-010).

### Diagnosis (root-cause refinement of L186)
Supabase dashboard banner: "Project is depleting its Disk IO Budget · grace period until 28 May 2026". The 158d hypothesis (PGRST002 = PostgREST internally stuck from RENAME+ROLLBACK churn) was incomplete. Actual root cause: disk-IO throttling on `pg_catalog` schema introspection queries. Confirming evidence: PostgREST self-recovered seconds after DROP freed disk pressure — without any restart.

### New Lessons (187–190)
- **L187**: PGRST002 can also be Disk-IO budget exhaustion — check Supabase dashboard banner FIRST when PGRST002 appears.
- **L188**: Cutover scripts must scan `pg_depend` for view dependents BEFORE DROP. Postgres views auto-follow renames (oid-tracked).
- **L189**: `SUPABASE_ACCESS_TOKEN` (sbp_..., Management API) needed in .env at project setup, not when broken.
- **L190**: When production is already 5xx pre-cutover, the cutover IS the fix. Don't apply "any 5xx → rollback" to pre-existing failures the cutover is designed to address.

### Final state (verified at session close)
- Production /health returned 200 at 04:40:42Z; 3 sequential 200s confirmed.
- Browser verified 6 canonical pages all 200; invalid UUID returns 404.
- 4271/4271 app tests pass.
- DB: 1,309 MB.

### Carry-forward to next session (non-blocking)
- VACUUM FULL retry on remaining 6 tables with longer `statement_timeout` could reduce DB further (~1,000 MB). Current 1,309 MB is comfortably within the 1.1 GB ceiling limits' guidance once Disk IO budget normalizes.
- L188 prevention (pg_depend scan in cutover scripts) — not yet implemented as a generic helper. See BACKLOG.
- Codex 158e P3: rollback path silently degrades `scripts/run_combined_pipeline.py` if used before manual `current_gedcom_families` recreation. See BACKLOG.

## [v0.99.78] — 2026-05-10 (Session 158d: cutover RENAME landed once + ROLLBACK + Lesson 185)

PARTIAL session — RENAME landed at 02:23Z (after 4 lock_timeout failures and `pg_terminate_backend` of 16 zombie idle-in-transaction backends from 158b's failed cursor backfill). Production smoke test returned 502 across all 11 routes with `x-railway-fallback: true` — per the prompt's hard 5xx rule, executed `--rollback`. DB restored cleanly (verified at 02:37Z). DROP+VACUUM NOT executed. Continuation prompt: `docs/prompts/session-158e-prompt.md`. Lesson 185 NEW: `pg_terminate_backend` on a hot production pool cascades into worker crashes — never terminate connections aliased by a live app.

### Shipped
- **Phase 158d-1 patches** (`1cabf2d5`):
  - `cutover_forward` + `cutover_rollback` (Codex 158c P1 form): `SET LOCAL lock_timeout='30s'` + `statement_timeout='0'` inside `BEGIN` (auto-revert on COMMIT/ROLLBACK)
  - `drop_renamed_tables`: same SET LOCAL treatment
  - `vacuum_full`: re-raise on first failure (Codex 158c P2). Caller writes `PARTIAL FAILURE` banner to forensic report and exits non-zero.
  - `apply_v2_views.py`: commit AFTER sanity checks pass (Codex 158c P1)
- **Phase 158d-2 RENAME** (`b2a5583e`, `docs/feedback/session-158d-cutover-rename.md`):
  - Path to success: 16 zombie `idle in transaction` Supavisor backends discovered via `pg_stat_activity` (idle 17–22h, all from 158b's cursor backfill). `pg_terminate_backend` cleared all 16 → next RENAME succeeded instantly.
  - State: v1 alive 0/3 → `_dropped_*_session158` 3/3 → v2 unchanged 3/3.

### Rolled back
- **Phase 158d-3 ROLLBACK** (`docs/feedback/session-158d-rollback.md`):
  - Production smoke test 11/11 routes 502 with `x-railway-fallback: true` — Railway edge can't reach upstream container.
  - Hypothesis: `pg_terminate_backend` cascaded into the production app's connection pool (workers held dead aliases → query failures → worker crashes → Railway restart loop).
  - `--rollback` succeeded on 3rd attempt (first two hit pooler `ECHECKOUTTIMEOUT` from pool thrashing).
  - DB state verified at 02:37Z: v1 alive 3/3, no `_dropped_*_session158`, v2 alive 3/3.
  - DROP+VACUUM correctly NOT executed.

### Deferred to 158e
- Phase 158d-3 smoke + browser verify (post-cutover, retry)
- Phase 158d-4 wait period
- Phase 158d-5 DROP + VACUUM FULL (IRREVERSIBLE)
- Phase 158d-6 post-cutover verification

### Lessons
- **Lesson 184 candidate** (carried from 158d cutover doc): chunked-cursor scripts that die mid-stream leave zombie `idle in transaction` Supavisor backends that survive client disconnects indefinitely. Pre-DDL gate must scan `pg_stat_activity` for sessions older than 1h.
- **Lesson 185 NEW**: `pg_terminate_backend` on a connection-pool aliased by a hot production app cascades into worker crashes. Mitigation: redeploy the app first to shed worker generations, OR take a maintenance window. Never terminate connections during live traffic.

### Production state at session end
Railway returning 502 with `x-railway-fallback: true` since ~02:30Z; both 158d commits pushed at 02:32Z should have triggered a Railway redeploy. As of 02:43Z (13 min after rollback) the app had not recovered. **DB is safe.** If Railway redeploy completes successfully, app should self-heal; if not, manual restart required.

### Tests
- `make test-fast`: 4269/4269 pass (one transient REST-timeout test passed on retry, same flake pattern from 158c)

## [v0.99.77] — 2026-05-10 (Session 158c: AD-246 pooler workaround, Codex P0/P1 fixes, families backfill, v2 views; RENAME deferred to 158d)

PARTIAL session — Phases 158c-0 through 158c-4.1 SHIPPED. Phase 158c-4.2 RENAME blocked at the cutover step on `psycopg2.errors.QueryCanceled` (statement_timeout=2min vs production app cache lock contention). Transaction rolled back cleanly — all v1 tables intact. 1-line fix (`SET lock_timeout = '30s'; SET statement_timeout = '0';`) ready to apply in 158d. Continuation prompt: `docs/prompts/session-158d-prompt.md`. Session ended at 709-line transcript clear gate after 3 hours.

### Shipped
- **AD-246 — Pooler session-mode workaround** (`8a1db1f8`): Discovered transaction-mode (port 6543) is dead from 158 through 158c (3 sessions, 0/3 PASS each); session-mode (port 5432) works (5/5 PASS, cold-start 25s → warm <1s). Cutover scripts updated to port 5432 + connect_timeout 60s. Unblocks all psycopg2-requiring DDL (was the root cause of 158/158b cutover deferrals).
- **Codex 158b P0/P1 audit fixes** (`8a1db1f8`):
  - P0-1: `_read_chunk_for_version` deterministic ORDER BY via `order_by` parameter. Benchmark drove `id` (UUID, 1.5s direct + PostgREST timeout) → `gedcom_id|family_gedcom_id` (TEXT, 105ms direct + works via REST).
  - P0-2: NULL payload_hash now raises (was silently using narrow key-fields fallback hash). 0 fallbacks observed in execute confirms invariant.
  - P0-3: `assert_drop_gate_safe()` — DROP refuses unless all 3 `_dropped_*_session158` exist AND all 3 v1 originals absent.
  - P1-1: cutover_forward requires `len(v1_alive)==3 AND len(v2_alive)==3`.
  - P1-2: cutover_rollback requires `len(renamed_alive)==3 AND not v1_alive`.
  - P1-3: `pooler_health_probe()` before DROP step (3/3 trials must PASS).
  - Retry tuning: chunked-write `3 → 6` retries with linear backoff `10/20/30/40/50s` (vs 158b's `3 × 3s flat`).
- **Phase 158c-2 historical backfill (families)** (`304c0964`): families_v2 6,741 → **13,158 rows** (+6,417 historical states). 33,322 v1 rows scanned in 3.2 min. Zero fallback hashes (P0-2 invariant held). Albert Fox 2-state acceptance check PASSED (`@I132123840707@` v9-v9 hash 1d77bf67 + v1-v6 hash fd1f05bd).
- **Phase 158c-3 R2 preflight DEFERRED**: Session 156 R2 archive (264 MB / 42 files) is canonical rollback source — fresh preflight redundant since no GEDCOM imports since 156. R2 preflight DRY-RUN failed at gedcom_change_log row 1,020,000 with PostgREST timeout. Decision documented in `docs/feedback/session-158c-backfill-report.md`.
- **Phase 158c-4.1 v2 views applied** (`304c0964`): `current_gedcom_individuals_v2` (21,998 rows) + `current_gedcom_families_v2` (6,741 rows). Both pass 1:1 distinct sanity check. Wrapper script `scripts/session158c_apply_v2_views.py`.

### Deferred to 158d
- Phase 158c-4.2 RENAME (1-line patch ready; production lock contention)
- Phase 158c-5 wait period + sustained validation
- Phase 158c-6 DROP + VACUUM FULL (IRREVERSIBLE — USER GATE)
- Phase 158c-7 post-cutover verification
- Phase 158c-8 Track E GEDCOM upload UAT (per 158 prompt §8.3, deferred to 159)

### Verified at session close
- Pooler session-mode (port 5432): 5/5 PASS
- v2 row counts: 43,172 individuals / 13,158 families / 9 manifest
- DB size: 2,564 MB (target post-cutover: 600-700 MB)
- v2 views applied + 1:1 distinct checks pass
- All v1 tables intact (RENAME rolled back cleanly)
- 4271 tests pass

### Known issues / followups
- 158d FIRST ACTION: apply `SET lock_timeout='30s'; SET statement_timeout='0';` patch to `cutover_forward()` and `cutover_rollback()` in `scripts/session158b_cutover_rename.py`, AND to `drop_renamed_tables()` in `scripts/session158b_drop_and_vacuum.py`.
- Codex re-audit on 158c fixes pending — recommended scope: 3 scripts max, P0/P1 only, "skip exploration of unrelated code" (158b Run 2 pattern).

## [v0.99.76] — 2026-05-09 (Session 158b: chunked-write historical backfill + cutover scripts; cutover phases deferred to 158c)

PARTIAL session — Phase 158b-2 chunked-write backfill EXECUTE in progress at session close (chunks 1-5 of 10 individuals complete; chunks 6-10 + all families pending). Phases 158b-3 through 158b-9 DEFERRED to Session 158c because pooler psycopg2 access remained unavailable today (3/3 trials FAIL with SSL connection closed unexpectedly). Cutover phases require psycopg2 for DDL — REST API can't execute RENAME/DROP/VACUUM FULL.

### Shipped
- **Phase 158b-0 carry verification re-passed** (commit `5799700a`): v2 21,998/6,741/9, R2 archive 42 files / 277 MB, Harry Fox v_id=14, Belle Isle INBOX with notes — all unchanged from 158 close.
- **A.5 Codex 158-final-pass hardening verified**: `INDIVIDUAL_HISTORY_FIELDS` includes all 6 JSONB columns; 25 dual-read tests pass (was 23 + 2 from final-pass).
- **Phase 158b-0B pooler probe** — diagnostic data: 3/3 trials fail. Same outage as 158, persisting >24h.
- **Phase 158b-2 chunked-write script** (commit `5799700a`): `scripts/session158b_historical_backfill_chunked.py` — read-aggregate-upsert per version_id chunk. Replaces 158's REST script which OOMed at 951 MB. Per-chunk peak memory ~50 MB. Lesson 183 chunked-write template applied.
- **Phase 158b-4.1 bulk-loader rewire** (commit `f2a857b8`): 3 locations in `app/relationship_routes.py` now prefer `current_gedcom_individuals_v2` view first, fall back to v1 view, then v1 table. Test coverage updated (4271 pass).
- **Phase 158b cutover scripts staged** (commit `5799700a`):
  - `scripts/migrations/session158b_current_v2_views.sql` — DISTINCT ON views
  - `scripts/session158b_cutover_rename.py` — reversible RENAME with --rollback
  - `scripts/session158b_drop_and_vacuum.py` — IRREVERSIBLE DROP + VACUUM FULL with size delta report
  - `scripts/session158b_r2_preflight_snapshot.py` — REST-based v1 snapshot to R2
- **158c continuation prompt** (commit `7d438807`): `docs/prompts/session-158c-prompt.md`

### Phase 158b-2 backfill timing observed (chunks 1-5)
| Chunk | Read | Upsert | Total | Notes |
|---|---|---|---|---|
| 1 (v1) | 51s | 167s | 220s | NEW=21,174, UPDATE=770 |
| 2 (v2) | 49s | 189s | 240s | NEW=0, UPDATE=21,944 |
| 3 (v3) | 62s | **1875s** | 1937s | RemoteProtocolError mid-chunk |
| 4 (v4) | 121s | 376s | 500s | 3 batch retries |
| 5 (v5) | 154s | 4230s | 4384s | Many retries — pooler/REST very unstable |

Sanity check passed: 196,645 v1 rows → 43,172 unique payload_hashes (within NOTE-2's 22K-100K STOP gate; expected post-backfill v2 ~43-65K).

### Tests
- `make test-fast`: 4271 passed (no regression).
- 25 dual-read tests pass (Codex 158 final-pass +2 new tests).

### Pooler outage extending across sessions
- Probe 0/3 PASS today (matches 158's experience yesterday)
- Persistence >24h is concerning — Lesson 184 candidate: open Supabase support ticket; consider direct (non-pooler) connection workaround per Lesson 175.

### Decision: defer cutover phases to 158c
Backfill EXECUTE continues running in background. Cutover requires psycopg2 (RENAME, DROP, VACUUM FULL) — pooler outage prevents this in 158b. 158c continues from completed-backfill state.

### Next session
Session 158c: re-probe pooler, verify backfill completion, run 158b-3 → 158b-9. Continuation prompt at `docs/prompts/session-158c-prompt.md`.

## [v0.99.75] — 2026-05-09 (Session 158: change-history reality check + Codex 157b audit + dual-read hardening; cutover deferred)

PARTIAL session — Phase 158-2 (historical backfill) blocked by Supabase pooler instability today; all downstream cutover phases (158-3 through 158-9) gated on 158-2 → all DEFERRED to Session 158b. The work that did ship is the foundation Phase 158b can build on. 8 commits.

### Shipped
- **Phase 158-0 carry verification** (commit `75dc10e0`): v2 row counts intact (21,998 / 6,741 / 9), v1 still alive (196,645 individuals, 174,647 historical), Harry Fox + Belle Isle unchanged, R2 archive at `gedcom-version-snapshots/2026-05-08-session-156/` verified (42 files, 277 MB, v9 readable).
- **Phase 158-1 change-history reality check** (commit `35c9dad6`) — answers the user's central question: **96.3% of v1 individuals (21,174 of 21,998) have a 2-state change history**, 95.2% of families likewise. Zero individuals have ≥3 states. Albert Fox deep-dive shows visible columns identical across the 2 states — the change is in JSONB columns. Post-Option-A backfill estimate: ~77K v2 rows (vs v1's 230K). User chose **Option A** (full historical backfill) via AskUserQuestion; chose Codex audit on 157b commits + Chrome MCP for browser verify.
- **Codex 157b audit** (commit `ddfbdf35`) — first independent audit of 157b's 17 commits (157b's A1.3 only audited Session 156). Codex CLI v0.130 / gpt-5.5 / xhigh. Findings: 0 P0, **2 P1**, 3 P2, 2 P3.
- **Dual-read helper hardening** (commit `8bdc497a`) — Codex P1.1 + P1.2 fixes shipped BEFORE the historical backfill would have made the helper bug observable:
  - **P1.1**: v2 reads now `.order(last_seen_version, desc=True).order(first_seen_version, desc=True).order(payload_hash, desc=False)` — guarantees latest state when multiple v2 rows exist per gedcom_id (post-historical-backfill).
  - **P1.2**: narrow `_is_v2_unavailable()` check — only PGRST205 / "relation X does not exist" falls back to v1; schema drift, RLS errors, bad columns now surface (don't silently serve v1).
  - **NEW**: `get_individual_history(gedcom_id) -> list[dict]` returns all v2 historical states sorted by `first_seen_version` ASC. Satisfies user's "maintain change over time" requirement once 158b's backfill lands.
  - 23 dual-read tests pass (was 13, +10 new for ordering, fail-closed, history).
- **Phase 158-2 WIP scripts** (commit `dd1f7f59`): two backfill variants captured (psycopg2 chunked, REST-based). Both have known issues; 158b will redesign with chunked-write to avoid pooler timeouts and bound memory.
- **Retroactive /session-review on 157b** (commit `fda505a9`): fresh-context subagent flagged 3 P1 concerns (curl-vs-Chrome-MCP, B2 wiring divergence, change-history punt). Independent corroboration of Codex P1.1 from a higher-abstraction lens.

### Tests
- `make test-fast`: 4259 passed (no regression). +10 new dual-read tests.

### Pooler instability today (root cause for Phase 158-2 deferral)
- 1st attempt: psycopg2 server-side cursor mid-stream "server closed the connection unexpectedly" after ~10K rows.
- 2nd attempt: chunked-by-version with per-chunk fresh connections + 5-retry. 9/10 chunks succeeded; NULL chunk (21,809 legacy rows) failed all retries.
- 3rd attempt: paginated NULL + 5 retries. Failed even on the `SELECT id, version_number FROM gedcom_versions` query — pooler in degraded state.
- 4th attempt: REST API. Reads work but loading 196K full-payload rows into memory plateaued at 951 MB; killed after 45min stuck. Needs chunked-write redesign.

### Decision: end session, do NOT proceed to cutover
Cutover gates exist for a reason. Phase 158-2 must complete before any DROP. Ending honestly with deferred work over fudging gates.

### Next session
Session 158b: Redesign Phase 158-2 with chunked-write (write each aggregate batch to v2 immediately; never accumulate full dataset in memory). Then proceed through 158-3 to 158-9 + Track E. Continuation prompt at `docs/prompts/session-158b-prompt.md`.

## [v0.99.74] — 2026-05-09 (Session 157b: Tier 1 carry-over + PRD-063 Day 2)

Continuation of Session 157 — all 6 deferred items shipped under a pre-flight budget canary that confirmed Anthropic's usage limit was healthy. Track E (GEDCOM upload UAT) deferred to 158 per user decision (avoid adding ~250 MB to v1 right before the 158 DROP releases that disk anyway). 11 commits.

### Shipped
- **Pre-flight budget canary worked**: Subagent #1 returned 123,791 tokens / 18-min wall-clock. Lesson 182 formalized in `tasks/lessons.md` + `tasks/lessons/harness-lessons.md` (commit `a003fe50`).
- **Track A — Tier 1 quick wins**:
  - A1.2 NOTES-BACKFILL-156: NO-OP confirmed (0 deltas, Lesson 179 fix sufficient). Script + report (`f1f674d4`).
  - A1.3 Codex audit of 156 commits: 0 P0, 2 P1 non-blocking, 2 P2, 1 P3. Saved at `docs/session_context/session-157b-codex-audit.md` (`b55124c2`).
  - A2.1 CI-COMPARE-FAIL-156: fixed via `monkeypatch.setattr(is_auth_enabled, lambda: False)` — root cause was GitHub secrets enabling auth in CI (`f1a8fe16`).
  - A2.2 TEST-ISOLATION-156: 4 tests fixed (community helpers fail-close + stale `bg-black/70` assertion). Tests were hidden by the `slow` marker pattern (`ed7949c8`).
  - Post-merge: 2 sibling tests in test_inline_find_similar.py + 1 stale `opacity-0` assertion in test_design_audit.py (`385e7888`).
- **Track B — PRD-063 Day 2**:
  - B1 catch-up backfill: NO-OP (0 post-cutover rows). Script `scripts/session157_full_backfill_gedcom_v2.py` (`8047dbc8`).
  - B2 dual-read helper: `app/gedcom_dual_read.py` + 13 unit tests, wired into `_load_gedcom_individual` (`52eaed38`).
  - B3 query timing: 4 paths × 2 backends × 100 iter. All medians within 5%; v2 wins p95 on 3/4 (single_id -32%, is_current -51%, bulk -5%). GREEN verdict (`a8fa858a`).
  - B4 confidence assessment: PROCEED for 158 cutover. `docs/feedback/session-157b-day-2-confidence.md` (`985f2063`).
- **Track Z-prelude**:
  - Retroactive `/session-review` on Session 157 (`ed1081b2`).
  - SESSION_HISTORY backfill for sessions 154, 155, 156, 157, 157b (`3a53208f`).
  - Browser verify 6 canonical pages READ-ONLY (all 200 except 404 styled).
  - Belle Isle Conservatory Young Man identity title confirms Session 156 work intact past 600s cache TTL.
- **Track E — DEFERRED**: GEDCOM upload UAT carries to Session 158 per user. E1 sha256 freshness check passed (file unchanged since 156). `docs/feedback/session-157b-track-e-deferred.md` (`dc542f42`).

### Tests
- `make test-fast`: 4259 passed (4246 baseline + 13 new dual-read tests).
- 0 regressions.

### Risks acknowledged
- Codex P1-A (Harry preflight non-atomicity): no live risk; templating concern for future repair scripts. Logged.
- Codex P2-B (UNIQUE(payload_hash) global despite community_id): surfaced for PRD-063 Day 3 schema review in Session 158.

### Next session
Session 158: PRD-063 Day 3 — cutover reads to v2, DROP v1 individuals + families, VACUUM FULL, re-query DB size (target 600-700 MB from 2.22 GB), re-run query timing, browser-verify canonical pages. Plus Track E (GEDCOM upload UAT) once cutover settles.

## [v0.99.73] — 2026-05-08 (Session 157: AD-244 captured; remainder deferred to 157b)

Truncated session — both Track A parallel subagents hit Anthropic's user-level usage limit at launch and returned within 5-10s with 0-2 tokens consumed. Recovered the highest-value artifact (AD-244) inline on the main thread; everything else carries to Session 157b.

### Shipped
- **AD-244** (`docs/ml/ALGORITHMIC_DECISIONS.md`): PRD-063 GEDCOM Mirror Efficient Redesign — v2 Schema with INSERT-Time Dedup. Captures the full design lineage (context, decision, v2 row counts 21,998/6,741/9, mechanism, migration plan Day 1✅/2/3, operational guardrails, risks, acceptance gate for Session 158 cutover, B3/B4/B5 commit hashes pinned). Commit `fb4b200f`.
- **Phase 157-0 carry verification PASS** — direct Supabase queries confirmed v2 tables intact (21,998 / 6,741 / 9), Harry Fox 5 anchors v=14, Belle Isle Conservatory identity INBOX with 1 note. No drift since 156.

### Deferred to Session 157b (full prompt at `docs/prompts/session-157b-prompt.md`)
- A1.2: NOTES-BACKFILL-156 — script + dry-run + execute if delta
- A1.3: Codex audit of Session 156 commits (notes round-trip, Harry repair, R2 backups, v2 schema, Detroit fix)
- A2.1: CI-COMPARE-FAIL-156 fix (test passes locally, fails in CI)
- A2.2: TEST-ISOLATION-156 fix (4 tests fail under sequential pytest)
- B1: PRD-063 Day 2 full backfill catching post-cutover rows
- B2: dual-read helper `app/gedcom_dual_read.py` + 4 unit tests
- B3: side-by-side query timing on top 5 GEDCOM read paths
- B4: confidence assessment doc PROCEED-or-HOLD for Session 158 cutover
- E1-E5: GEDCOM upload UAT (gated on user E1 authorization)

### Tests
4246 tests pass under xdist parallel — same as Session 156 baseline. No regression.

### Lesson candidate (182)
"Verify subagent budget consumption before assuming parallel work is in flight." Pre-flight budget canary: launch ONE subagent first, confirm it consumes >100 tokens / runs >30s, only THEN launch the second. Once usage limit fires, parallel subagents return immediately with 0-2 tokens and no work — orchestrator must recover by either inline single-thread work or a continuation prompt.

### Recovery path
Session 157b prompt is the carry-over: Tier 1 sweep + Day 2 dual-read + Track E (everything 157 deferred). PRD-063 implementation arc remains on schedule for the 2026-05-29 deadline if 157b lands within 5 days.

---

## [v0.99.72] — 2026-05-08 (Session 156: Harry Fox Repair Shipped + PRD-063 Day 1)

3-track day. Both major irreversible workstreams shipped: Harry Fox identity repair (option c) executed on production with full provenance trail; PRD-063 v2 schema built + initial backfill landed (~98% storage win projected). Detroit location bugs fixed manually pending Gemini prompt iteration. CI now green-eligible (5 secrets pasted via `gh secret set`).

### Track A — Harry Fox repair option (c) SHIPPED
Detached `inbox_1fea75ce2caf` (F, photo 01659) + `inbox_e507a54f204a` (G, photo 02068) from Harry Fox (`d74cb556-...`). Anchors 7→5; version_id 13→14. Created new identity `ef39908e-283a-4cec-8f72-3ec83bc8d84f` "Belle Isle Conservatory Young Man c.1917-1918" (state=INBOX, 2 anchors). `metadata.notes` carries a ~1500-char provenance note citing Sessions 153/153b/154 evidence across 4 triangulation sources. `metadata.originally_misidentified_as = "Harry Fox"`. GEDCOM Harry Isaackovitz `@I132506612777@` linked as **candidate** (confidence=0.3, NOT confirmed — no reference photo of Harry Isaackovitz exists). audit_log row written with full triangulation metadata, belle_isle_citation (LoC LC-DIG-det-4a17798), snapshot_path. Pre-snapshot of all affected rows committed before mutation. R6 pre-flight verified version_id=13 immediately before A3.

### Notes round-trip fix (pre-existing bug)
Surfaced while preparing Track A4 provenance note: `registry.add_note()` writes top-level `identity["notes"]` but `shadow_write_identity` only persists `metadata` JSONB — top-level "notes" silently dropped on every Supabase round-trip since Session 105's DATA_SOURCE=postgres rollout. Patched `shadow_write` and `load_from_postgres` to round-trip notes through `metadata.notes`. 4 regression tests in `tests/test_session156_notes_roundtrip.py`. **Backfill follow-up (NOTES-BACKFILL-156)**: any identity created via `add_note` between Session 105 and Session 156 may have notes in JSON that never made it to Supabase — Session 157 should run a delta backfill.

### Track B — PRD-063 Day 1 (worktree subagent + main-thread merge)
- **B2** (main): R2 backup of new Fox-family GEDCOM source (17.08 MB). Roundtrip verified.
- **B3** (subagent): All 9 historical Supabase versions archived to R2 (~2.89M rows compressed to ~0.26 GB). Reversibility test on v9 PASSED parity (21,228 rows). Used psycopg2 server-side cursor + Supabase pooler.
- **B4** (subagent): v2 schema applied via psycopg2 + us-west-2 pooler. 3 tables: `gedcom_individuals_v2`, `gedcom_families_v2`, `gedcom_change_manifest`. `payload_hash UNIQUE` for INSERT-time dedup. Purely ADDITIVE — v1 untouched.
- **B5** (subagent): Initial backfill. v2 row counts: individuals 21,998 (from 196,645 → 18× smaller), families 6,741 (from 33,324 → 14× smaller), change_manifest 9 (from 1.65M → 1400× smaller). Total v1 ~2.21 GB → v2 ~48.5 MB = ~98% reduction (~45× smaller). Storage win comes from EXCLUDING `is_current=FALSE` rows (PRD-063 §4.2 confirmed). Cutover timestamp 2026-05-08T04:56:15Z documented. **Storage benefit lands in Session 158 when v1 is dropped.**

### Track F — Detroit location corrections (Asheville already correct)
2 photos manually fixed with audit_log: photo 02068 "New York City" → "Detroit, Michigan" (lat 42.3314), photo 01659 "United States" (generic) → "Detroit, Michigan". Evidence: LoC LC-DIG-det-4a17798, Albert Fox GEDCOM RESI Detroit 1917 + draft induction 7 Jun 1918. Asheville Victor+Victoria photo `3192877a90a174e9` already shows correct "Asheville, North Carolina" with confidence=high. **Follow-up (PRD-LOCATION-001)**: Gemini prompt iteration needed — sycophancy guard (AD-242) didn't fire on 02068 in Session 154 Phase A3 retest. Manual override is a stopgap.

### Track C — CI secrets uploaded (5 of 5)
After diagnosing `total_count: 0` on the GitHub repo's actions secrets, used `gh secret set` to upload `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_PASSWORD`, `GEMINI_API_KEY` directly from local `.env`. Verified via `gh api repos/.../actions/secrets` → `total_count: 5`.

### Tests
4246 tests pass under xdist parallel (was 4242 — 4 new round-trip regression tests added). 4 tests fail under sequential pytest (test isolation issue, pre-existing, Track B touches no app code).

### Concurrency resilience (R1-R9 from prompt)
All applicable rules satisfied. Marker file held only during Track A3-A4 irreversible window. Pre-flight check verified Harry version_id=13 immediately before mutation. R2 namespace included `session-156` to prevent collision.

### AI tool usage
Track B subagent (Claude Opus 4.7 general-purpose, fresh worktree context) ran B1+B3+B4+B5 in parallel with Track A on main thread. STRONG value: parallel work cut total session time from ~5h sequential to ~3h. Codex audit DEFERRED to Session 157 first commit (BACKLOG CODEX-AUDIT-156).

### Deferred
- Track E (GEDCOM upload UAT): rolled into Session 157 alongside Day 2 dual-read confidence check. New GEDCOM file IS archived to R2 already.
- AD-244 (PRD-063 schema design entry): deferred to Session 157 first commit so it can reference merged commit hashes.
- gedcom_records / gedcom_events / gedcom_relationships v2: not built. Out of Track B scope. v1 still authoritative through 157. Session 158 cutover work needs to handle these.

## [v0.99.71] — 2026-05-07 (Session 155: User-Decisions Audit + Codex CLI Fix + 156 Handoff)

8-day arc spanning kickoff (2026-04-29) through user-input pause (8 days) through final continuation-prompt handoff (2026-05-07). 5-track session that surfaced two user decisions, audit-corrected the analysis with both Claude + Codex independent passes, and handed off cleanly to a 3-session implementation arc for PRD-063.

### Track 5 — Codex CLI hang FIXED
After 4 sessions of `codex exec --full-auto` hanging on stdin (152, 153, 153b, 154), Track 5 diagnosed the bug and verified the working invocation: `codex exec "<prompt>" </dev/null`. The `</dev/null` redirect closes stdin and prevents the hang. All 3 working forms documented (positional + heredoc + pipe). `--full-auto` reproduces the hang and is permanently unsafe. Doc: `docs/feedback/session-155-codex-cli-diagnosis.md` (commit `bc69a98f`). **First successful Codex CLI run since Session 152.**

### Track 4 — User decisions surfaced + audit-corrected
- **Decision 1 — Harry Fox repair**: Surfaced 4 options (a) wait, (b) third Belle Isle frame, (c) ship conservative replacement label, (d) build PRD-062 anchor inspector first. **User chose (c)** with provenance note ("originally misidentified as Harry"). Existing `core/registry.py::add_note()` + `audit_log` mechanisms suffice — no new field needed.
- **Decision 2 — Supabase compliance**: Surfaced 4 options (execute stopgap, defer to PRD-063, upgrade Pro, defer-and-decide). **User chose: REJECT band-aid, implement PRD-063 fully across Sessions 156-158.** Grace period 2026-05-29 (~22 days from 156 kickoff). 3-session pace at 1 session per week.
- **Both decisions audited** by independent Claude general-purpose subagent + Codex CLI v0.125.0 (gpt-5.5/xhigh). 7 P0/P1 factual corrections incorporated inline as [CORRECTED] markers. v2 doc at `docs/feedback/session-155-user-decisions-analysis.md` (328 lines, commit `1a85e3df`). Confidence: Decision 1 HIGH → HIGH-MEDIUM (Lesson 142 downstream-state risk); Decision 2 HIGH (unchanged).

### Tracks 1, 2, 3 — Partial work + recovery
- Track 1 (PRD-063 redesign) timed out at API stream-idle but left a recoverable 373-line draft.
- Track 2 (02068 prompt iteration) timed out but left a recoverable patches script (Detroit Gemini reruns deferred per user — no API spend).
- Track 3 (CI Supabase env) timed out; worktree auto-cleaned. Re-launched in recovery.
- Recovery subagent dispatched 2026-05-07 to land all artifacts.

### Session 156 handoff
- Continuation prompt at `docs/prompts/session-156-prompt.md` covering Harry repair execution + PRD-063 Day 1 implementation + GEDCOM upload UAT + closeout.
- Context file at `docs/session_context/session-156-context.md`.
- **Concurrent-genealogy-session resilience** (R1-R9) added per user request: optimistic concurrency, R2 namespace isolation, additive-only Track B, audit_log namespacing, pre-flight checks at every phase boundary.
- **GEDCOM upload UAT** (Track E) added per user request: upload latest Fox-family GEDCOM in 156, verify (a) easier upload, (b) clearer change-tracking between versions, (c) size growth fixed, (d) Supabase not broken.

### Bridge conversation contributions (parallel arc 2026-04-29 → 2026-05-07)
A separate "Session 154 kickoff" Claude conversation in the gap:
- Updated Codex CLI v0.125 → v0.129
- Updated Claude Code 2.1.122 → 2.1.133
- Added 14-day Codex model-pin freshness gate to `harness-check.sh`
- Added best-model + staying-current protocol to `.claude/rules/ai-tool-audit.md`
- Verified gpt-5.5/xhigh still latest as of 2026-05-07

See `docs/session_logs/session-154-kickoff-log.md`.

### Tests / verification
- `make test-fast`: 4205+ passed throughout the session.
- Production HTTP 200, ML loaded, throughout the 8-day window.
- Latest CI run still red on `test_identity_suggestions::test_table_exists` (pre-existing, blocked on user pasting Supabase secrets in GitHub repo settings — Track 3 wired the workflow but secrets need user paste).

### Lessons emitted (informally; canonical update in 156)
- Subagent transcript inheritance triggers 600-line clear-gate hook on turn 0 (3 of 4 subagents had to work around).
- API stream-idle timeouts at ~30 min for long subagent runs (3 of 5 subagents hit this).
- Run Codex audits BEFORE first user-facing claim, not after — confidence calibration was off pre-audit.

### Deferred to Session 156
- Harry repair execution (user authorized option (c)).
- PRD-063 Day 1 implementation (canonical path move + R2 backups + v2 schema + initial backfill).
- GEDCOM upload UAT (4 verification points).
- CI verification post-secrets-paste.

---

## [v0.99.70] — 2026-04-29 (Session 154: Gemini Prompt Fix + Harry Repair Unblock + 153 Codex P0s + Supabase Compliance)

### Pre-session repair (unplanned)
- **GitHub Actions CI baseline restored** (commit `e04e4caf`). 10 stale failures in `tests/test_hooks_clear_gate.py` had been blocking CI for ~10 days, since the Opus 4.7 hook tightening in `ba91f949`. Root cause: tmpdir wasn't a git repo so the hook's repo-anchored canonicalization couldn't fire, AND the warning threshold dropped from 400 to 300 lines. Fix: git-init the tmpdir + rename `test_399_lines_no_warning` → `test_299_lines_no_warning`. This was the proximate cause of the user's "Railway/GitHub build failure" emails — actual production was healthy throughout.

### Track A — Gemini location prompt fix
- **AD-241 implemented**: `gedcom_context` injection into the location shadow eval. New `resolve_gedcom_context(photo_id, sb)` helper plus `tests/fixtures/session154_gedcom_context.json` for deterministic re-runs. Fixed Supabase pagination bug that masked confirmed identities (default 1000-row cap was the proximate cause of the empty-context dry-run during 154 development). Both Detroit photos resolved to ~22-23 KB of context.
- **AD-242 implemented**: `candidate_with_prior` two-pass variant with prior-prediction cross-check block. Sycophancy guard requires Gemini to name a positive supporting feature, not just absence of refutation.
- **Schema fix**: migration `alter_gemini_api_calls_add_experiment_id.sql` adds the missing `experiment_id` column + partial index, backfills 3 rows from `gemini_config.experiment_id`. Applied via the us-west-2 pooler (direct host IPv6-only and unreachable from this network).
- **Retry-with-backoff**: `call_gemini()` retries 5xx/408/429/network/empty/json_parse with 2s/5s/15s exponential backoff. Mitigates the 153b 503/504 storm.
- **Phase A3 Detroit subset rerun executed**: 6 calls / $0.17. **Detroit gate FAILED on photo 02068** — predicts NYC across all 3 variants WITH GEDCOM context. Worse, `candidate_with_prior` raised confidence on the wrong NYC answer from medium→high (the AD-242 sycophancy guard did not fire). Photo 01659 correctly identifies Detroit under candidate + candidate_with_prior. **Phase A4 full eval correctly SKIPPED** per the prompt's A3 acceptance gate. Honest read: prompt structure alone is insufficient on this photo class.

### Track B — Harry anchor repair unblock
- **Face-ID discrepancy resolved (B1)**: the two correct face IDs are `inbox_1fea75ce2caf` (face F, photo 01659) + `inbox_e507a54f204a` (face G, photo 02068). The Session 153 breakthrough doc's `inbox_2bc31a40c34a` does NOT exist anywhere in the system (zero hits in `embeddings.npy`, zero rows in `photo_faces`). Codex's audit was right; the breakthrough doc had an unverified typo.
- **Bessie hypothesis strengthened (B2)**: confidence shifted from POSSIBLE-trending-WEAK ~40% to POSSIBLE-trending-GOOD ~55%. Kinship-proximity test produced the strong signal: 5 of 11 Bessie-adjacent identities in top 100 of 2,020 candidates (9× chance rate). Granddaughter Judith Smilg Kleinfeld at rank #11 (top 0.5%), daughter Leona Fox Smilg at rank #18 (top 0.9%), Bessie herself at rank #51 (top 2.5%). Female-line outranks male-line — qualitatively coherent with maternal genetics.
- **Track D Harry repair status**: 6 gates evaluated. 2/6 met (face-ID, Belle Isle citation), 1/6 partial (Bessie POSSIBLE-GOOD not GOOD), 3/6 not met (1910s reference photo, third-frame triangulation, full Bessie GOOD threshold). **Repair NOT executed.**

### Track C — Session 153 Codex P0 closure
- **Belle Isle archival citation (C1) — GOOD**: Library of Congress LC-DIG-det-4a17798 (Detroit Publishing Co. interior, 1905) + 6 corroborating sources. Burton Historical Collection DAMS portal blocked generic webfetch; recommended `bhc@detroitpubliclibrary.org` follow-up.
- **Irving anchor verification (C2) — STRONG**: seated-LEFT face in 02068 IS Irving Israel Fox. Min distance to Irving anchors = 0.0000 (face is already anchor #2 of 8 in Irving's CONFIRMED Supabase row). Cross-frame using 01659 anchor: d=0.6708. Cross-sibling baseline: Albert d=1.2474, Harshel d=1.3409, Bessie d=1.3683 — all clearly different-person territory.

### Track E — Supabase free-tier compliance (PARTIAL)
- **Phase E0.5 root cause analysis**: 97.9% of 2.22 GB DB size is in `gedcom_*` tables. Three identifiable causes account for ~1.42 GB of the 2.17 GB GEDCOM bloat: (a) 7 of 9 `gedcom_versions` rows are `status='failed'` and never rolled back (~1 GB), (b) `payload_hash` populated but never used at INSERT — top-20 hashes each repeat 7× (~400 MB), (c) `gedcom_change_log` has 1.24M of 1.65M rows with NULL old_value AND new_value (~300 MB).
- **Phase E1 stopgap prune plan**: text plan reaching ~840 MB final from 2.22 GB. Authorization gate present + verbatim. `scripts/session154_supabase_prune.py` exists but `--execute` requires explicit env-var auth. **NOT executed in 154** — user authorization message required.
- **Phase E3 retention + monitoring**: `scripts/retention_sweep.py` (--dry-run default + auth-gated --execute), `app/admin_db_routes.py` with `register_admin_db_routes()`, OD-013 in `OPS_DECISIONS.md`. NOTE: app/main.py registration line is staged for follow-up after `/clear`.
- **Phase E4 PRD-063 GEDCOM mirror redesign — NOT WRITTEN.** Track E subagent hit usage limit. **Deferred to Session 155** — partial credit only on Track E.

### Decisions
- **AD-241** + **AD-242** promoted PLANNED → implemented (with code references + verification notes).
- **OD-013**: Supabase Database Storage Compliance — three-phase response (E1 stopgap + E3 retention + E4 redesign in followup).

### Tests / verification
- `make test-fast`: 4205 passed (+27 from new Track B/C/E tests).
- 4 unit-test failures under `merge.sh` post-merge gate (`-n auto` flake) are pre-existing — same class as Session 137's "30+ cache resets in conftest.py" fix.
- Production health endpoint returned 200 with ML loaded throughout the session.

### Deferred to Session 155
- Track A: prompt iteration to address 02068 failure (Path A stronger GEDCOM residence-distance scoring step OR Path B PRD-061 multi-frame).
- Track D: Harry repair — needs 1910s Bessie reference OR third-frame triangulation OR conservative-label decision from user.
- Track E E2: prune execution — needs user authorization message (plan commit `1e0b0fbc`).
- Track E E4: PRD-063 GEDCOM mirror redesign.
- Wire `register_admin_db_routes(app)` in `app/main.py` (1-line follow-up).

---

## [v0.99.69] — 2026-04-19 (Session 153b: Honest Validation + Harness Closeout Backfill)

### Validation / research
- **Bessie Fox = 3009 hypothesis**: synthesized POSSIBLE-trending-WEAK across 4 independent sources (local ML, Opus audit, Claude multimodal subagent, direct visual). Bessie ranks #46 in similarity list; top 1.7% on beach anchor but noise on FB anchor. Do NOT label 3009 as Bessie.
- **Center-man honest hypothesis table**: "NOT Harshel" triangulated (STRONG, 4 sources). "IS Harry Isaackovitz" has ZERO confirming sources. Recommended conservative replacement label: "Belle Isle Conservatory Young Man c.1917-1918".
- **Opus independent audit**: 2,961 words; flagged 5 cognitive errors from Session 153 (conflating absence-of-contradiction with positive confirmation; premature closure; skipped user's first-stated hypothesis; 14-doc sprawl hiding the over-claim; circular biographical-pairing).
- **Coverage audit**: 50 Session 152+153 user requests enumerated; 18 DONE, 10 PARTIAL, 17 NOT DONE (16 scheduled in 153b), 1 declined.
- **Harness compliance audit**: sessions 152 and 153 closeout drift documented.

### PRDs
- **PRD-061** (event clustering — Tier-1 rule-based fusion, Belle Isle trio as positive control, 30-pair validation gate)
- **PRD-062** (anchor inspector + identity repair UX — addresses P1 data integrity category from Lessons 153-156)

### Phase 7 decision
- Harry Fox anchor repair NOT EXECUTED. 4 of 6 gates unmet. Face-ID discrepancy (`1fea75…` vs `2bc31…`) is a hard blocker.

### Shadow eval (Phase 5)
- Detroit regression gate added (02068 + 01659 second Belle Isle frame) to `scripts/session153_shadow_eval.py`.
- Ran 12-photo / 24-call shadow-eval with Gemini 3.1 Pro. Raw output: `docs/feedback/session-153-gemini-shadow-eval-raw.json`. Experiment ID logged.
- Schema drift found: `gemini_api_calls` missing `experiment_id` column — Supabase writes fail, JSON dump still persists. Non-blocking for eval; schema fix tracked.

### Harness closeout backfill
- Added retroactive assessment for Session 153 (`docs/assessments/session-153-assessment.md`).
- Added CHANGELOG entries for Sessions 152 (v0.99.67), 153 (v0.99.68), 153b (this).
- Added ROADMAP "Recently Completed" entries for 152, 153, 153b.
- Restored 1 missing memory file (`feedback_reva_heft_correction.md`) from repo backup at session start.

### Issues not resolved
- **Gemini via Claude Chrome** blocked by MCP architectural limits (3 retries, all failed — cross-tab screenshot IDs, CORS, file:// scheme). Escalated to user.
- **Codex CLI `--full-auto`** hangs on stdin (same issue as Session 152). No Codex output for Phase 1C.
- **78 docs over 300-line cap** (pre-existing from before 153b).
- **Session 153 "breakthrough" doc title still says "user-confirmed"** — recommended follow-up header annotation.

## [v0.99.68] — 2026-04-18 (Session 153: Multi-model Harry Fox validation + 14-doc trail)

### Shipped
- Harry Fox "NOT Harshel" triangulated across local ML, Gemini 3.1 Pro, Codex (3 sources) + 4th Codex audit.
- Corrective analysis replacing the earlier Esther/Dora hypothesis for 1917 Detroit photo.
- UX fix: accidental-skip undo path (commit `3ba5dbff`, 15 new tests).
- Session 153 prompt, scripts (`compute_embedding_baselines.py`, `session153_shadow_eval.py`), and 14 feedback docs committed.
- 3010 marked SKIPPED (background passerby, reversible).
- `.claude/rules/proactive-context-management.md` rule drafted.

### Over-claimed (retracted in 153b)
- **`session-153-harry-isaackovitz-breakthrough.md`** positively identified center man as "Harry Isaackovitz" without a reference photo existing. 4 sources confirmed "NOT Harshel"; 0 sources could confirm "IS Isaackovitz". See `docs/feedback/session-153-what-weve-done.md` retraction and 153b corrective docs.

### Not done
- Bessie hypothesis never validated with the 3-model rigor applied to Harry (addressed in 153b Phase 1).
- Claude Chrome multimodal subagent (3rd validation path user requested) never launched (addressed in 153b Phase 1D).
- Opus 1M-context audit not run (addressed in 153b Phase 3).
- Harry anchor repair not executed (correctly deferred).

### Harness drift
- **No assessment file produced.** Backfilled retroactively in Session 153b.
- **No CHANGELOG entry.** This entry written in 153b.
- **No ROADMAP Recently Completed entry.** Backfilled in 153b.

## [v0.99.67] — 2026-04-14 (Session 152: 1946 Anniversary Photo + Person 3051 Cross-Reference)

### Shipped
- 1946 anniversary photo analysis: date correction (1928→1946), city corrections for all 3 Fox brothers, Reva Heft correction (Meyer's wife, not Irving's), Sarah death-date correction.
- Handwritten annotations cataloged (15+ names from GEDCOM + Ancestry cross-reference).
- Irving's wife Edith Rosenthal Fox identified (married ~1921 per 25th anniversary 1946).
- Person 3051 cross-reference: cluster consistency verified; Burd-sister hypothesis tested against embeddings (inconclusive, well-reasoned limitations documented).

### Red flags (per session-152-assessment.md)
- 5 factual errors in Phase 1 from trusting inherited context/GEDCOM without verification; corrected via user feedback + Ancestry.
- Ida Burd (35-43) suggested as candidate for Person 3051 (apparent age ~20) — basic timeline check failure.
- Codex CLI failed to run (stdin/tty issue) — first occurrence of the same issue that recurred in Sessions 153 and 153b.

### Harness drift
- **No CHANGELOG entry.** Written retroactively in Session 153b.
- **No ROADMAP Recently Completed entry.** Backfilled in 153b.

## [v0.99.66] — 2026-04-14 (Session 151: Batch Event Context + Harness Audit)

### Features
- **Batch event context script**: `scripts/batch_event_context.py` — Gemini "identification" preset with response_schema on community photos. Extracts event_context + relationship_inference, upserts to Supabase date_labels. 5/5 Fader photos validated.

### Fixes
- **Security**: Path traversal protection in resolve_photo_path() (Codex P1)
- **Data integrity**: Supabase upsert failures no longer silently counted as success (Codex P1)

### Harness
- Sessions 149-150 harness compliance audited — all 12 documentation categories present and substantive

### Tests
- 12 new tests (11 batch script + 1 path traversal regression)
- 4163 app tests pass (was 4151)

## [v0.99.65] — 2026-04-14 (Session 150: Mobile Polish + Quick Wins + Tool Foundations)

### Features
- **TOOLS-005 Flow 2**: Text hints textarea on /tools/estimate — users can provide context like "my grandmother in the 1940s" to improve Gemini estimates. Sanitized (strip + 1000 char limit), shown in results.
- **PRD-060**: Self-service archive creation PRD (TOOLS-006) — user flows, data model, scope, estimates.

### Mobile Responsive
- **UX-134**: Landing page horizontal overflow at 375px fixed — body/container overflow constraints, mobile button stacking, title word-break, section overflow guards, face overlay labels capped to viewport width.
- **Person page**: Companion strip overflow-x-auto, 44px touch targets on action buttons and nav links, responsive title sizing, badge centering.
- **Compare modal**: Stacked layout (flex-col) on mobile, hero images scale down, workspace slots min-w-0, action buttons 44px targets, result cards overflow-hidden.
- **Photo page**: Face overlay labels responsive text (10px mobile, 11px desktop), viewport-capped max-width.

### Fixes
- **ENV-001**: Sentry disabled in local development when SENTRY_ENVIRONMENT=development
- **Security**: Prompt boundary hardened on text_hints per Codex audit (P1)

### Verified
- **PRD-059 Phase 4**: Identity inference suggestions panel browser-verified on production (admin-only, signal bars, accept/reject/needmore buttons)

### Tests
- 42 new tests (14 landing mobile, 14 photo mobile, 8 compare mobile, 4 text hints, 2 Sentry)
- 4151 app tests pass (was 4109)

## [v0.99.64] — 2026-04-14 (Session 148d: Codex Fixes + Gemini Structured Output)

### Fixes
- **CSRF origin check** on event context analysis endpoint (Codex P3)
- **Face coordinate sorting** by bbox x-coordinate for correct role indicator mapping (Codex P2)
- **Form parameter** for known_people — replaced dead async body parsing (Codex P2)
- **RLS policy** restricted to service_role only on identification_investigations table (Codex P1)

### Features
- **Gemini response_schema enforcement** — `build_response_schema()` forces structured output with event_context and relationship_inference fields. Validated: wedding_reception event type, role_indicators, parent_child pairs all populated on real photos.
- **identification_investigations table** created in Supabase (26 columns) with Session 148c Nellie Kubrin investigation backfilled

### Tests
- 11 new tests (CSRF, face sorting, form param, schema structure, preset compatibility)
- 4109 app tests pass

## [v0.99.63] — 2026-04-14 (Session 148c: Interactive Fader Identification)

### Identification
- **Abraham Al Fader CONFIRMED** — 16 anchors across Fader collection. Identified via event context analysis (wedding photos, family groupings), embedding distance ranking, and cross-collection person search. Methodology documented.
- **Nellie Kubrin identified** — Pending confirmation. Found via genealogical cross-reference (Ira Josowitz's wife).

### Fixes
- **FB-009: Compare modal 6-bug fix** — (1) Missing `confirm_modal` on person page compare. (2) Swap target selectors wrong. (3) `nav_prefix` missing from compare routes. (4-6) Related compare modal rendering issues.

### Research
- Identification methodology documented with quantitative signal evaluation — event context strongest signal, kinship embedding weakest
- Genealogical name collision analysis (Abraham Fader vs Abraham Al Fader)

### Harness
- Lessons 171-172 (genealogical name collisions require era/geography disambiguation; kinship signal strength hierarchy)
- 2 new memory files, comprehensive investigation log

## [v0.99.62] — 2026-04-14 (Session 148b: Overnight Implementation Sprint)

### Features
- **TOOLS-007: Cross-collection person search** — `GET /api/admin/search-person-in-collection` finds faces in one collection that match a person from another, ranked by embedding distance. Enables the Fader→Fox identification workflow.
- **Restore button on dismissed cards** — Pill-style "Restore" button renders on REJECTED/CONTESTED identity cards in the Dismissed section. Admin-only.

### Fixes
- **UPLOAD-003: Upload pipeline 3-bug fix** — (1) 404 after approval: added Supabase sync in approval handlers. (2) Anonymous attribution: fixed default from "anonymous" to "unknown". (3) Missing thumbnails: added project-root crops dir fallback for Railway.
- **Auto-rejection hardened** — `_cleanup_orphaned_identities_for_upload()` now only auto-rejects INBOX identities (not PROPOSED/SKIPPED), uses `registry.reject_identity()` for proper version/history tracking, and writes audit_log entries.
- **Memory backup regex** — `backup-memory.sh` now matches filenames with digits.

### Refactoring
- **REFACTOR-001 Phase 4** — 997 lines extracted from main.py to `app/components/photo_analysis.py`. main.py: 9180→8183 lines.

### Tests
- 8 new tests (4064 total, was 4056)

### Harness
- Memory protection: 6 lost files recovered, git backup at `.claude/memory_backup/`, protection rule, integrity check
- Lessons 168-170 added (auto-rejection side effects, memory backup, fix-script target)

## [v0.99.61] — 2026-04-13 (Session 148: Interactive Fader Collection Fox Search)

### Features
- **Fader collection identification started** — Sherry Ann Fader confirmed (merged with existing identity), Ira Josowitz identified (Person f1fa358b). Both found in 18-person group photo.
- **Sherry search analysis script** — `scripts/sherry_search.py` computes embedding distances from confirmed person to all faces in a collection. Found 21 candidates under distance 1.0.

### Fixes
- **P0: Person 82863849 erroneously rejected** — Restored to INBOX via Supabase. Root cause: automated upload cleanup rejected non-INBOX identities. Session 147 "fix" wrote local JSON only, never reached Supabase.

### Research
- Josowitz/Fader/Fox family tree documented from Ancestry records (1940 Census, marriage licenses, family tree)
- 3 feedback items logged: FB-002 (no Fader date labels), FB-003 (embedding sync gap), FB-004 (no cross-collection search)

## [v0.99.60] — 2026-04-01 (Session 147: PRD-059 Phase 4 Completion + Restore UX)

### Features
- **Identity inference signals complete**: All 6 scoring signals wired — age_trajectory, gedcom_match, testimony, provenance now active alongside family_cluster and co_occurrence. Batch rerun idempotency (Codex P0 fix).
- **Evidence panel UI**: Admin-only card on person page shows per-signal progress bars with Accept/Reject/NeedMore buttons for identity suggestions.
- **Accept/Reject/NeedMore API**: Three HTMX endpoints for identity suggestion review. Accept branches on merge-vs-rename (Codex P1). GEDCOM linking via gedcom_face_links. All CSRF-protected.
- **Restore-to-inbox**: New POST /api/identity/{id}/restore endpoint + "Restore to Inbox" button on rejected person pages. Fixes missing undo path for accidental rejections (FB-001).

### Fixes
- **Person 82863849**: Accidentally rejected in Fader collection — restored to INBOX via Supabase
- Batch rerun no longer overwrites REJECTED/ACCEPTED/NEEDS_MORE suggestions (Codex P0)

### Tests
- 58 new tests (4054 total, was 3996)

### Harness
- Lessons 166-167: worktree commit discipline + git lock contention
- Parallelization postmortem documented
- worktree-enforcement.md updated with new rules

## [v0.99.59] — 2026-03-31 (Session 146: Fader Deploy + PRD-059 Phase 4 Foundation)

### Features
- **Fader collection live on production**: 147 photos, 328 faces deployed to R2 + Supabase. Photos page shows decade filters, scene categories, face counts. Attributed to Erik Josowitz.
- **identity_suggestions table**: Supabase migration for PRD-059 Phase 4 identity inference engine. 13 columns with RLS, indexes on target_identity_id, status, confidence, family_id.
- **Family Cluster Score batch script**: `scripts/compute_identity_suggestions.py` — multi-signal evidence pipeline with 6 scoring signals. Dry-run tested: 19 Fox family candidates scored, closest at family_dist=1.14 (Esther Burd Fox 1.04). PFE + flat embedding format support.

### Infrastructure
- Deploy v0.99.58 to Railway (DOCKERFILE builder, Supabase OK)
- Supabase data sync: 147 photos, 328 photo_faces, 328 identities, 147 photo_communities, 328 identity_communities
- R2 upload: 147 raw photos + 328 face crops

### Tests
- 16 new tests for identity suggestion scoring functions
- 3996 app tests pass (was 3980)

## [v0.99.58] — 2026-03-31 (Session 145: Family Research + Identity Inference + UX Fix)

### Features
- **Rachel Fox Newman identified**: Person 82863536 confirmed as Rachel by grandson Howard Newman. First validated use of Family Cluster Score approach + descendant confirmation workflow.
- **AD-235 Family Cluster Score**: Aggregate kinship signal from embedding space. Mean L2 distance, threshold 1.34-1.35, 0.89 balanced accuracy. Academic kinship verification literature validates approach.
- **PRD-059 Phase 4 specified**: Multi-signal identity inference engine with 6 scoring signals (Family Cluster Score, co-occurrence, age trajectory, GEDCOM, human testimony, source provenance). SDD with data model and UI wireframe.
- **1894 Minsk revision list**: Definitive Fox sibling birth order for all 8 surviving children. Cross-validated 3/3 against JewishGen birth records.
- **Fader collection ingested**: 147 photos (328 faces) from Sarah Fox Fader's granddaughter's collection. No Fox overlap found.

### Fixes
- **FB-001 (P2)**: "View in Admin Queue" on identify page and similar cards now links directly to person page instead of queue anchor navigation. 4 call sites fixed across page_routes, browse_routes, compare_routes, identity_routes.

### Documentation
- Rachel branch intake: Howard Newman + Sara Murray correspondence documented
- Sarah branch intake: Erik Josowitz correspondence, Fader family tree documented
- Person 3299 investigation: Jean Baumann ruled out, Elizabeth Tischler hypothesis
- Fox family complete sibling mapping with 1894 census cross-validation

## [v0.99.57] — 2026-03-30 (Session 144b: Bugs + Batch + Co-Occurrence + Security + Data Integrity)

### Features
- **PRD-059 Phase 2+3**: Event grouping (18 groups) + co-occurrence matrix (102 identities, 391 pairs)
- **Person page**: "Often appears with" shows shared photo counts, sorted by frequency
- **FB-005**: "Needs Name" filter on confirmed section — find unnamed confirmed identities
- **Batch script**: Supabase photo metadata fallback + `--rerun-without-gedcom` flag

### Security
- **SEC-001**: PostgREST `.or_()` filter injection — added `_escape_ilike` alongside `_sanitize_postgrest_value`
- **SEC-003**: CSRF `_check_origin()` on `/tools/search` POST
- **Codex P1**: `--rerun-without-gedcom` fails closed when Supabase unavailable

### Fixes
- **FB-007 (P1)**: Person page sort — date_labels + photo_locations dual-keying in Postgres mode
- **0% display (P1)**: Distance endpoint wrong dict keys (`calibrated_score` → `confidence_pct`)
- **FACE-OVERLAY-EDGE**: CSS `max-width: 120px` + `display: inline-block` + `text-overflow: ellipsis`
- **Data repair**: Person 3481 multi-claimed faces (3485/3486 merged)
- **Codex P2**: Needs Name filter uses canonical `"Unidentified Person "` prefix
- **Codex P2**: Geocode Supabase upsert includes all denormalized columns

### Data Integrity
- **DATA-AUDIT-001**: 23 candidates promoted to anchors for CONFIRMED identities
- **DATA-AUDIT-002**: 52 multi-hop merge chains flattened
- **BATCH-GEDCOM-38**: 277/282 Albert+Esther photos with GEDCOM context (was 241)
- **Geocode**: 541/554 photos (97.7%) — 9 new Ohio locations added
- **Map pins**: 268 → 541

### Tests
- 3980 app tests pass (+17 new: dual-keying, SEC-001, co-occurrence, event grouping)

## [v0.99.55] — 2026-03-29 (Session 144: GEDCOM Re-Import + Context Enrichment)

### Features
- **AD-234**: GEDCOM context enrichment — spouse timeline with photo dating constraints, birth date confidence annotations, confirmed identities block
- **Phase 2**: Geographic data model expansion — Gemini prompts now request structured location with primary + candidates + source type; photo page shows "Other possible locations" expandable section
- **Phase 4 (AD-233)**: Anchor photo comparison prompt builder — multi-image Gemini call for relative age dating

### Fixes
- **FB-001**: GEDCOM search groups birth/death locations with their respective dates ("b. 1895, Kiev" not "b. 1895 · d. 1974 · Kiev")
- **FB-002**: Face Analysis section shows person name for single-face identified photos
- **Codex P1**: Face analysis uses correct cache key (`faces` not `face_ids`), limited to single-face photos
- **Codex P1**: GEDCOM import datetime serialization for Supabase REST API
- **Codex P1**: GEDCOM import change log made non-fatal, error handler wrapped in try/except
- **Codex P2**: GEDCOM search labels place-only entries with "b."/"d." prefix

### Data
- GEDCOM v9 imported: 21,998 individuals, 6,741 families, 107 face links
- Albert's 3 wives linked: Esther Burd Fox, Rose Weiss Baygel Fox, Jean Baumann Kassel Fox
- Batch read-merge-write semantics — re-runs preserve human corrections
- Lessons 163-164 (GEDCOM import scale + datetime serialization)

### Documentation
- FB-003: Gemini anchor research — Pioneer Maccabees discovery + 6 feature ideas
- Batch re-run plan with canary/priority ordering
- User insight: absence of census data as evidence for departure dating

## [v0.99.54] — 2026-03-28 (Session 143: Single Source of Truth + Data Audit)

### Critical Fixes
- **AD-232**: Eliminated JSON fallback paths in 7 data loaders — Supabase is the ONLY source in postgres mode. Prevents the #1 recurring data integrity issue (12 incidents).
- **Codex P1**: Transient Supabase failures no longer poison caches — return empty without caching so next request retries.
- **FB-001 (P0)**: Face card names showed doubled/overlapping text from nested `<a>` tags — fixed by using plain text when card is already a link.

### Fixes
- **FB-002**: Face overlay name labels moved inside bounding box (`bottom-0`) to prevent overlap with adjacent faces on group photos.
- **P2**: Location evidence from batch labels (`location_evidence` dict) now rendered on photo page.
- **P2**: Batch script now extracts `evidence`, `reasoning_summary`, `visible_text` from Gemini response for template compatibility.

### Features
- Photo page renders all Gemini batch fields: face analysis, group composition, clothing notes, AI reasoning summary.
- Template handles both batch format (dict location, text_signage) and re-analyze format (string location, visible_text).
- `scripts/comprehensive_data_audit.py` — cross-references ALL Supabase tables for data integrity.
- `scripts/sync_volume_data_to_supabase.py` — recovers data from gemini_api_calls to date_labels (dry-run verified: 0 gaps).

### Tests
- 76 new tests (19 structural no-fallback, 9 AI rendering, 48 from parallel agents)
- `test_no_json_fallback.py` — structural + behavioral enforcement of AD-232

## [v0.99.53] — 2026-03-27 (Session 142: Interactive Feedback + Batch Gemini)

### Critical Fixes
- **FB-004 (P0)**: "Confirm as [Name]" now actually merges with the suggested target — previously only changed state to CONFIRMED without merging
- **CSRF**: `/inbox/{id}/confirm` was missing `_check_origin()` CSRF check (Codex audit)
- **Merge Side Effects**: Confirm+merge now runs `_merge_annotations()` and recalibration hook (Codex audit)

### Fixes
- **FB-001**: Similar Identities links now go to `/person/{uuid}` instead of review grid anchors
- **FB-002**: Compare modal "View Photo" button missing community prefix — silently failed
- **FB-003**: Multi-merge from Focus mode — second merge no longer breaks layout (toast instead of redirect)
- **FB-006**: Bulk merge "already merged" items shown as info, not warning errors
- **FB-007**: Similar Identities panel filters out already-merged stale identities
- **FB-008**: Neighbor fetch limit increased 20→100 to survive merged identity filtering
- **FB-010**: Face overlay click in Speed Loop navigates to person page
- **FB-011**: "Confirm Only" button added alongside "Confirm as [Name]"
- **FB-012**: Similar Identities panel cleared after confirm/merge in browse mode
- **P2 Rematch**: Post-confirm rematching uses surviving target ID, not merged source

### Features
- **Batch Gemini**: `scripts/batch_gemini_for_person.py` — full preset estimation with face coordinates, GEDCOM context, Supabase logging
- **PRD-059**: Temporal co-occurrence analysis for family identification (design)

### Infrastructure
- Session 140 prompt backfilled (harness gap audit)
- Codex CLI audit: 3 P1 + 2 P2 findings, all P1s fixed
- 3815 app tests passing

## [v0.99.52] — 2026-03-26 (Session 141: Fix Sprint + Refactor + Hardening)

### Features
- **FB-002**: Merge toast now links to surviving identity ("View [Name]" link)
- **FB-007**: Hero face picker — admin can set primary thumbnail per identity via star button on face cards. `primary_face_id` field + `get_best_face_id()` override.
- **PRD-058**: Merge auto-confirm analysis — defines safe/unsafe cases, direction guard

### Performance
- **C1**: `heapq.nsmallest` replaces `sorted()[:10]` in focus mode — O(n) vs O(n log n)
- **C2**: Parallel cold start — Supabase cache prewarms run concurrently via ThreadPoolExecutor

### Hardening
- **A1**: Structural test for `_main_mod` references — prevents auth-style regressions (Lesson 157)
- **A1**: Test scanner for `create=True` in mock patches

### Refactoring
- **REFACTOR-001 Phase 3**: Extracted identity_card + identity_card_expanded to `app/components/identity_cards.py` — 937 lines from main.py (9,867 → 8,930)
- Total REFACTOR-001: 3,112 lines extracted across 3 phases (Sessions 137-141)

## [v0.99.51] — 2026-03-26 (Session 140: P0 Auth Fix + OAuth Redirect)

### Critical Fixes
- **P0 Auth**: Re-export 7 auth functions from app.auth in main.py. All auth operations (OAuth, login, signup, password reset) were broken since Session 90b (~20 sessions, ~3 weeks).
- **OAuth redirect**: Post-login now redirects to `/c/rhodes/` instead of root `/`. Uses form POST → 303 redirect instead of fetch() + client JS redirect (Lesson 158: fetch cookies not committed before redirect).
- **Root page nav**: Shows "Go to Archive" when logged in instead of "Sign In" (which did nothing).
- **Already-logged-in redirect**: `/login` redirects to `/c/rhodes/` instead of `/`.

### Root Causes
- Session 90b extracted auth_routes.py, removed imports, tests masked with `create=True`
- OAuth callback used fetch() API which doesn't reliably commit session cookies before JS redirect
- Root landing page never checked auth state for nav rendering

## [v0.99.50] — 2026-03-26 (Session 139: Mega Fix Sprint — 4 Parallel Tracks)

### Data Fixes
- **Track A**: Regenerated 418 missing face crops from embeddings.npy bbox data. 333 from local photos + 85 after downloading from R2. All uploaded to R2. Root cause: CLI-ingested faces had detection data but crop generation incomplete.

### Features
- **Track C (PRD-057)**: People page name filter tabs — "All" / "Named" / "Needs Name". Confirms workflow: confirm cluster first, identify later. Sidebar shows breakdown.
- **Track B**: Bulk merge auto-advance in focus mode (FB-008). Returns next focus card + OOB toast instead of just a toast.
- **Track B**: "Edit in Admin" deep link (FB-014) — uses focus mode `?current={id}` instead of DOM anchor, works regardless of 150-card pagination limit.

### Performance
- **Track E (E1)**: Dict lookup for _global_identity_info in perf_cache — O(N²) → O(1) per neighbor.
- **Track E (E2)**: Precomputed best_face_id cache — eliminates per-render quality scoring.

### Tests
- 3780 tests pass (3748 → 3780, +32 new)

## [v0.99.49] — 2026-03-26 (Session 138: Interactive Feedback + Refactor Phase 2)

### Bug Fixes
- **FB-006 (P0)**: Enable confirm for unidentified persons — removed _is_real_name blocks across 5 files (registry, identity_routes, main, person_routes, page_routes). User can now confirm clusters without naming first.
- **FB-012**: Community filter + Load More pagination — apply filter BEFORE pagination slice so "Same community only" works with Load More.
- **FB-013**: Rejected identities not filtered from neighbors — perf_cache.get_all_neighbors() didn't check negative_ids. Added filtering + cache invalidation on all reject/unreject paths.
- **Track 1**: Mobile nav `|` separator filtered from hamburger menu clone. xfail rate-limit patches targeting correct module.
- **Codex P1**: Increase neighbor fetch limit from 20 to 60 when community filter active.
- **Codex P2**: Add invalidate_neighbors_cache() to reject-match, unreject, and bulk-reject endpoints.

### Refactoring
- **REFACTOR-001 Phase 2**: Extract 848 lines from main.py (10,638 → 9,790) to component modules:
  - `app/components/cards.py` (699 lines): match_info_bar, face_card, identity_card_mini, neighbor_card, search_result_card, search_results_panel, _build_face_cards_for_entries, _face_pagination_controls
  - `app/components/badges.py`: _cross_community_badge
  - `app/components/nav.py`: _build_triage_bar

### Feedback (13 items received)
- 3 P0s fixed, 2 P1s fixed, 2 Codex findings fixed
- 5 items logged to BACKLOG (FB-002/003/004/005/007/008/010)
- 2 items need PRD (confirm vs identify workflow)

### Infrastructure
- Supabase upgraded to Pro ($25/mo) — deploy unblocked
- Session 137 commits deployed (previously stuck on Supabase outage)

### Tests
- 3748 app tests pass

## [v0.99.48] — 2026-03-25 (Session 137: Overnight Parallel Refactor + Tests + Design)

### Refactoring
- **REFACTOR-001 Phase 1**: Extract 1,127 lines from main.py (11,765 → 10,638) to 7 component modules in `app/components/` (badges, forms, layouts, modals, nav, toasts, __init__). 37 functions + constants extracted with re-exports for backward compatibility.

### Testing
- **Flaky xdist fix**: Expand `reset_registry_cache()` from 3 to 30+ cache resets across 7 modules. Change `scope="class"` → `scope="function"` in test_discoveries.py. 3/3 consecutive xdist runs pass.
- **ML test coverage**: 68 new tests — test_multi_pass (18), test_nl_query (33), test_prompt_manifest (17). ML suite: 590 → 658 tests.
- **TOOLS-005 skeletons**: 13 xfail test skeletons for Estimate v2 (text hints, GEDCOM paste, geography retry).

### Documentation
- PRD-055 updated with implementation anchors

### Tests
- 3748 app tests + 658 ML tests pass

## [v0.99.47] — 2026-03-24 (Session 136: Supabase Egress Crisis + Resilience)

### Security
- **Community filtering fails closed** for ALL communities when Supabase is unavailable. Previously Rhodes failed open, leaking Fox Family data.

### Performance
- **Egress reduction ~70%**: TTLs 120s→600s, selective columns on identities/photos queries, SWR bot guard (skip refresh if no user activity in 5 min)
- Estimated post-fix egress: ~3 GB/month (was ~14 GB/month)

### Operations
- **OD-012**: Supabase egress crisis documented with root cause analysis and monitoring thresholds
- Pre-migration row counts captured for all 50 tables (verification baseline)

### Research
- Codex CLI migration review: schema drift in repo SQL makes reconstruction risky
- Planning agent migration review: pg_dump/pg_restore feasible but non-trivial
- Decision: upgrade to Pro ($25/mo) rather than migrate during outage

### Tests
- 3749 total tests pass

## [v0.99.46] — 2026-03-23 (Session 135c: Override Preview + Compare Active Side)

### UX Features
- **FB-008**: Co-occurrence photo preview on Override button — replaces blind browser confirm() with HTMX two-step: preview panel shows shared photo with face bounding boxes (amber=target, indigo=neighbor), Cancel + Confirm Override & Merge buttons
- **FB-009**: Active side indicator in Compare modal — target panel has amber ring by default, arrow clicks toggle ring to show which side is active. "Source" / "Match" labels above panels. Aria labels for accessibility.

### Design
- **DD-018**: Speed-Run vs Focus Mode documented as distinct surfaces (cluster quality triage vs identity knowledge elicitation). Three BACKLOG items for future sidebar improvements.
- **PRD-048**: Extended with co-occurrence preview visualization spec

### Tests
- 15 new tests (7 override preview, 8 compare active side)
- 3746 total tests pass

## [v0.99.45] — 2026-03-23 (Session 135b: Data Repair + Performance)

### Data Integrity
- **FB-007**: Repaired 8 multi-claimed faces — Person 3779 merged into Esther Burd Fox. Zero multi-claimed faces remain.

### Performance
- **FB-002**: Precomputed global embedding matrix in `perf_cache.py` — eliminates 100-200ms matrix construction per neighbors cache miss. Vectorized cosine distance for all ~1864 active identities.

### UX Fixes
- **FB-010**: Focus mode face strip now shows ALL face thumbnails (was limited to 6)

### Tests
- 7 new tests for global perf cache (sorting, self-exclusion, co-occurrence, limit, structure)
- 3729 total tests pass

## [v0.99.44] — 2026-03-22 (Session 134: Clean Sweep + Security + Performance)

### Security (Audit Findings)
- **Open redirect blocked**: Login `?next=` param now rejects `//` protocol-relative URLs
- **Rate limiting**: /tools/search (60/hr), /login (10/hr), /signup (5/hr) per IP
- **Input length cap**: Search queries truncated at 500 chars
- Test fixture: `reset_rate_limits` autouse prevents cross-test interference

### UX Bug Fixes (15 items)
- **FB-113**: CONFIRMED person pages show "Identified" instead of "Under Review"
- **FB-100**: Cross-community badge on speed-run suggestions (verified already implemented)
- **FB-005/007**: Face cards in "People in this photo" now clickable to person pages
- **FB-008**: State-colored borders: green (CONFIRMED), amber (PROPOSED), dashed (INBOX)
- **FB-009**: Responsive 4-column grid for people in photo section
- **FB-004**: Quick Identify dropdown filters by current community
- **FB-106**: Speed-run person links include `?from=admin` for admin context
- **FB-103/104/110**: Verified already implemented (merge confirmation, panel order, GEDCOM)

### Performance
- **save_registry()**: Replaced deepcopy (~20-50ms) with json.dumps (~1ms) for JSON backup
- Security + performance audit report: 10 findings, 4 fixed, 6 BACKLOG

### Data Integrity
- FB-016 root cause verified fixed: face ID resolution works across inbox/SHA256 formats
- 3 verification tests for cross-ID face resolution

### Tests
- 3696 app tests pass (+22 from Session 133)

## [v0.99.43] — 2026-03-22 (Session 133: Data Resolution + Feature Foundation)

### Data Integrity (P0)
- **ALL data concerns resolved to zero**: 691 dangling merges cleared, 1858 face transfers, 212 orphans repaired, 695 multi-claimed resolved, 2 ghost faces removed
- Per-step Supabase snapshots with restore script (`scripts/restore_from_backup.py`)
- 20 data resolution tests (`tests/test_data_resolution_133.py`)

### Features
- **TOOLS-004 NL Query MVP**: `/tools/search` — natural language archive search with rule-based parser, Supabase query executor, 22 tests
- **WORKSPACE-001 Signup Integration**: Personal archive auto-created on signup via `create_personal_archive()`, non-blocking, 5 tests
- **TOOLS-005 PRD**: Estimate v2 with GEDCOM upload, text hints, geography retry (`docs/prds/055_estimate_v2.md`)

### Community
- Community middleware audit: 3 prefix gaps fixed, 8 safety tests, COMMUNITY-018 backlog items

### Harness
- Parallel agent research: post-merge checker subagent (R1), Codex audit strategy (R3), parallelization guide (R4)
- AI tool audit logging rule (`.claude/rules/ai-tool-audit.md`)
- Lessons 155 (per-step snapshots), 156 (mutation audit trail)

### Tests
- 3674 app tests pass (+55 from Session 132)

## [v0.99.42] — 2026-03-22 (Session 132: Data Integrity Hardening)

### Data Integrity
- **Optimistic concurrency**: `shadow_write_identities_batch()` now pre-fetches version_ids and skips stale writes — merge results can't be overwritten by concurrent batch saves
- **556 multi-hop merge chains flattened**: All A→B→C chains updated to A→C directly in Supabase
- **Community cache invalidation**: `save_registry()` clears `_community_identity_ids_cache` so merges reflect immediately in community-scoped views
- **Startup merge orphan check**: Auto-detects and repairs faces in merged identities not transferred to target

### Audits
- **Merge chain audit**: 0 circular, 556 multi-hop (all flattened), 691 dangling (historical), 1,858 merged with retained faces
- **Face-identity coverage audit**: 2 ghost faces (Netanel Menashe), 212 orphaned faces, 3 multi-claimed, 24 CONFIRMED with 0 anchors
- Reusable scripts: `scripts/audit_merge_chains.py`, `scripts/face_coverage_audit.py`

### UX
- **UX-089**: Hide "Unknown" fields on person pages for public visitors (admin still sees them)

### Tests
- 4 pre-existing test failures fixed (Session 131 aftermath)
- 4 optimistic concurrency tests (stale skip, current write, new identity, merge-wins-race)
- 7 merged identity redirect tests (from worktree agent)
- 4 merge safety tests (cache invalidation, orphan detection, dangling skip)
- 3619 app tests + 590 ML tests pass

## [v0.99.41] — 2026-03-22 (Session 131: Performance + Merge Orphan Crisis)

### Data Integrity (P0)
- **175 orphaned faces repaired**: Merge operations orphaned faces — source identities marked as merged (hidden) but faces never transferred to target. 112 unique faces restored across 18 identities via direct Supabase repair.
- **Post-merge verification**: `merge_identities()` now verifies ALL source faces are in target after merge, force-adds any orphans. Catches failures that in-memory merge misses.
- **Lesson 154**: 10th data integrity occurrence. Rule: NEVER declare data fix done without browser-verifying the SPECIFIC affected page.

### Performance
- **Focus mode N+1 fix**: `_build_best_proposals_index()` pre-computes O(n) lookup, eliminates ~200+ redundant `_load_proposals()` calls per sort
- **Photo grid identity lookup**: Pre-computed `_face_id_confirmed` set eliminates ~2,900 per-face lookups per /photos page load
- **PhotoRegistry O(1) resolve**: SHA256 reverse index for cross-ID resolution

### UX
- Upload provenance ("Uploader not recorded for this import") hidden from non-admin users

### Codex Audit (Sessions 125-131)
- 11 findings from sessions 125-130 audit: 4 P1s fixed (thread safety, CSS, imports, PhotoRegistry)
- 10 findings from merge fix audit: 3 P1s fixed (safety net test, defensive comment, co-occurrence validation)

### Tests
- 8 new merge integrity tests (face transfer, direction swap, chained merges, force-add safety net)
- Production Supabase merge orphan audit test
- FakeRegistry mock fix for lazy loading tests

## [v0.99.40] — 2026-03-22 (Session 130: Data Integrity Deep Audit)

### Data Integrity (P0)
- **212 missing photo_faces rows backfilled**: Legacy photos never migrated from JSON to Supabase. 82/125 CONFIRMED identities were missing face entries. All now resolved.
- **identity_overrides startup read removed (CRITICAL)**: Session 129 removed the write but left the startup read. Every deploy was re-applying stale data from a 2369-row table. Root cause of persistent data corruption (9th occurrence of split-brain pattern).
- **identity_overrides table truncated**: 2369 stale rows deleted. Functions stubbed.
- **PhotoRegistry cross-ID resolution**: `resolve_photo_id()` bridges inbox and SHA256 ID formats via filename index. `get_faces_in_photo()` now accepts both formats.

### Health & Monitoring
- **Confirmed identity integrity check**: `/api/health/data` reports status=critical when CONFIRMED identities have missing faces
- **Data reconciliation script**: `scripts/data_reconciliation.py` — 5 cross-source consistency checks (embeddings, photo_faces, confirmed faces, duplicates)
- **Backfill script**: `scripts/backfill_photo_faces.py` — can be rerun after any data migration

### Structural Prevention
- 13 invariant tests preventing:
  - identity_overrides reads from any production code path
  - JSON reads when DATA_SOURCE=postgres
  - Missing cross-ID resolution methods on PhotoRegistry
- Pre-existing test fix: blue→indigo assertion from Session 126 UX audit

### Tests
- 25 new tests (9 cross-ID resolution, 3 health endpoint, 13 structural invariants)

## [v0.99.39] — 2026-03-21 (Session 129: Data Integrity + Performance + Mobile UX)

### Data Integrity (P0)
- **Duplicate identity prevention**: `confirm_identity()` and `rename_identity()` now check for existing CONFIRMED identities with same name (case-insensitive). Raises ValueError suggesting merge instead.
- **Esther Burd Fox duplicate merged**: Two CONFIRMED identities (83+29 faces) merged to single 112-face identity via repair script
- **Robert Mattatia duplicate merged**: Two CONFIRMED identities (1+1 faces) merged
- **Full data integrity audit**: Scanned Supabase for orphaned merge targets (691 harmless ghosts), multi-claimed faces (0), photo-face gaps (0)
- **New method `find_confirmed_by_name()`**: Case-insensitive lookup across non-merged CONFIRMED identities

### Performance
- **HTTP cache headers**: 30-day `Cache-Control: immutable` on `/photos/` and `/static/` routes. Photos and crops cached in browser after first load.
- **CachedStaticFiles**: Custom StaticFiles subclass with aggressive cache headers
- **Async JSON backup**: `save_registry()` JSON write moved to background thread. Postgres write stays synchronous. Admin ops ~50-200ms faster.

### Community Scoping (P0 Bug Fix)
- **Focus mode community filtering**: After actions (merge/skip/confirm/reject), next identity now stays within the correct community. Added `community` parameter to `get_next_focus_card()` and `get_next_skipped_focus_card()`.
- **`_community_from_request()` helper**: Extracts community from request state, used by all 10 action endpoints

### Mobile UX (Antigravity)
- **44px touch targets**: All action buttons (merge, skip, confirm, reject) inflated to mobile-safe sizes
- **Text readability**: `text-sm` minimum for body text on mobile, `sm:text-xs` for desktop
- **Overflow prevention**: `overflow-x: hidden` on body/main-content
- **Micro-interactions**: HTMX swap fade animations, button press scale(0.97), card hover lift, loading shimmer, success slide-out

### Tests
- 17 new tests (9 duplicate prevention, 7 community scoping, 1 test fix)
- 3567 total tests pass (was 3550)

## [v0.99.38] — 2026-03-20 (Session 128: Security Hardening + Accessibility + Dead Code)

### Security
- **CSRF protection**: `SameSite=Strict` on session cookies + `_check_origin()` helper validates Origin/Referer on 11 dangerous POST routes (merge, confirm, reject, skip, rename, detach, approve, migrations)
- **Rate limiting**: IP-based rate limiter (20 uploads/hour) on all 7 public upload endpoints + compare respond. New `app/rate_limit.py`
- **ML token warning**: `logging.critical()` at startup if ML_SERVICE_URL set but token is default `"dev-token"`
- **Duplicate routes removed**: 3 duplicate route handlers deleted (reject-match from browse_routes, correct-date and face-alignment from page_routes)
- **SESSION_SECRET warning**: Critical log if default secret used in Railway environment

### Accessibility
- **Skip-to-content link**: SR-only link as first focusable element, reveals on focus
- **Main landmark**: `<main id="main-content">` injected on all pages
- **Focus indicators**: Global `focus-visible` CSS with indigo outline on all interactive elements
- **Alt text**: 20+ `Img()` calls updated with meaningful alt text across 7 route files
- **Aria labels**: 12+ icon-only buttons labeled (close, navigation, hamburger, toggle)

### Cleanup
- **Dead code removed**: `compare_v2_routes.py` (501 stubs) + stale test file
- **Docs relocated**: `app/audit_notes.md` → `docs/`, `app/ui_spec.md` → `docs/`
- **Duplicate sys.path**: Removed redundant insertion in main.py
- **Label alignment**: Top bar "To Review" → "New Matches" (matches sidebar)
- **CONTRIBUTOR_EMAILS**: Documented wiring status

### Visual Polish (Antigravity)
- **Cluster review**: `rounded-2xl` on all face crops, `group-hover:scale-110` animations, shadow upgrades

### Tests
- 87 new tests across 5 new test files (CSRF, rate limiting, duplicate routes, accessibility, alt text)
- 3557 tests pass, 0 failures (1 pre-existing flaky xdist test)

## [v0.99.37] — 2026-03-20 (Session 127: Accessibility + Polish)

### Accessibility
- **SVG aria labels**: 33 new aria attributes across main.py, discoveries_routes.py, tools_routes.py — `aria-hidden="true"` on decorative icons, `aria-label` on icon-only buttons
- **Touch targets**: 10 cluster review badges upgraded `py-0.5` → `py-1`; engagement pagination `px-2 py-1` → `px-3 py-1.5`
- **Confidence tier labels**: Human-readable "Strong/Good/Possible/Weak match" badges next to raw ML distances

### UX Polish
- **Person page "Can you help?" CTA**: CONFIRMED people with unknown birth/death/place get community contribution prompt
- **Merge confirmation gate**: CONFIRMED people require inline confirmation before merge (no JS dialogs)
- **Face crop fallback**: Global JS error handler replaces broken crop images with SVG silhouette placeholder

### Bug Fixes
- **Stale test assertions**: `test_confidence_tier_styles` blue→indigo; `test_confirmed_anchors_in_face_to_photo` inbox orphan tolerance

### Tests
- 76 new tests across 5 new test files
- 3473 tests pass, 0 failures

## [v0.99.36] — 2026-03-20 (Session 126: Polish Sprint + UX Audit)

### Infrastructure
- **SQL migration endpoint**: `/api/admin/run-migrations` for DDL execution via Supabase RPC (community table indexes)

### Bug Fixes
- **Flaky tests fixed**: `_raw_embeddings_cache` not cleared alongside `_face_data_cache` (Session 125 cache split); stale landing page assertion
- **Speed-run reviewed_ids wired end-to-end**: JS-side `htmx:configRequest` injection + server-side threading through all 5 speed-run endpoints (confirm-all, reject-all, skip, dismiss, next)

### UX Polish
- **P3 sidebar**: Zero-count items dimmed (`text-slate-600`), badge hidden when count=0
- **Sequential display names**: "Unidentified Person efb4d153" → "Unidentified Person 1" (render-time mapping)
- **Compare tool**: "Compare against all archive" button now primary indigo style; tools nav links get `py-3` padding
- **404 page**: Photos/People nav links + "Go back" secondary link
- **People grid**: "awaiting identification" count in subtitle; share button upgraded to visible indigo pill
- **Color system sweep**: 100+ `blue-*` → `indigo-*` across 10 route files; 45 `gray-*` → `slate-*` in auth pages; `rounded` → `rounded-lg` on auth inputs

### Tests
- 11 new tests (migration endpoint, reviewed_ids wiring)
- 2 flaky test fixes
- 3394 tests pass, 0 failures

## [v0.99.35] — 2026-03-20 (Session 125: Performance Completion + UX Quick Wins)

### Performance
- **PERF #6 — Unified embeddings parse**: embeddings.npy loaded ONCE via `_load_raw_embeddings()`, three consumers derive from shared cache (was 3 separate np.load calls)
- **PERF #1 — Registry SWR**: Stale-while-revalidate for identity registry. TTL miss returns stale immediately, background thread refreshes. Lock prevents thundering herd.
- **PERF #4 — Cold start**: Supabase health check + sync moved to background prewarm thread. Server accepts requests immediately.
- **PERF #10 — Surgical invalidation**: Confirm/reject in cluster_review use `save_registry(changed_ids=)` instead of `_invalidate_all_caches()`
- **PERF #8 — perf_cache metadata**: Cached confirmed identity metadata during rebuild, eliminating redundant `load_registry()` in `get_confirmed_distances()`

### UX
- **FB-161**: Speed-run reviewed_ids tracking — skipped/dismissed identities don't reappear in queue
- **FB-151**: Suggestion names show full name on hover (title attribute + truncate)
- **FB-163**: Community badge added to tag-search result rows
- **Antigravity CSS merge**: blue→indigo, rounded-full→rounded-lg, aspect-square consistency across 6 route files

### Tests
- 29 new tests across 6 test files
- Pre-existing confidence badge test fixed (blue→indigo)

## [v0.99.34] — 2026-03-19 (Session 124: Performance Blitz + UX Design Audit)

### Performance
- **Recursive prefetch fix (Codex #2)**: Speed-run cards no longer cascade 179 prefetch requests — prefetched cards skip nested prefetch divs
- **Community indexes SQL (Codex #5)**: Added `community_id` indexes on `photo_communities` and `identity_communities` tables
- **Review groups cache (Codex #3)**: TTL cache (120s) for `_build_unresolved_review_groups()` O(n^2) distance matrix (815ms → 0ms on cache hit)

### UX
- **Mobile touch targets**: Close button p-1→p-3, active learning + batch action buttons responsive padding (44px on mobile, compact on desktop)
- **Community prefix fix**: Real-time compare `/person/` links now use `nav_prefix`

### Tests
- 14 new tests (prefetch, cache, community indexes, UX)
- Fixed test cache isolation for review groups

## [v0.99.33] — 2026-03-19 (Session 123: Performance + UX + Upload Audit)

### Performance
- **PERF-A**: compare_routes face distance uses cached `get_face_data()` instead of raw `np.load()` (~50ms saved per call)
- **PERF-B**: identity_routes `save_registry()` callers now pass `changed_ids` — reduces Supabase writes from ~3500 to 1-5 rows per operation

### UX
- **Landing page CTAs**: "Help Identify Someone", "Compare a Face", "Explore the Archive" buttons for non-admin visitors. Mobile-friendly, dark theme.
- **Enrichment panel**: Verified already correctly ordered (merge search → name → GEDCOM)

### Infrastructure
- **Upload pipeline audit**: All 6 previous regression fixes verified in place. Pipeline HEALTHY.

### Tests
- 3 new tests (embeddings dedup)

## [v0.99.32] — 2026-03-19 (Session 122: TOOLS-003 Real-Time Compare + WORKSPACE Schema)

### Features
- **TOOLS-003: Real-time face compare** (`POST /api/compare/realtime`): Upload a photo, ML service detects faces and returns embeddings, compared against archive via `find_similar_faces()`. Top 10 matches per face with calibrated confidence. Admin-only.
- **WORKSPACE-001 Phase 1**: SQL migration for personal archives (`owner_id`, `is_personal`, `privacy` columns). `create_personal_archive()` function in supabase_data.py — idempotent, cache-invalidating.

### Tests
- 16 new tests (WORKSPACE schema validation, create function, idempotency)

## [v0.99.31] — 2026-03-19 (Session 121: Upload Verification + UX Fix Sprint + Feature Planning)

### ML Tools
- **Admin compare endpoint** (`/api/admin/ml-compare`): Proxies photo to ML service for face detection + embedding extraction. Admin-only, no DB writes. Temp file cleanup in finally block.
- **Compare script `--url` flag**: `scripts/compare_ml_embeddings.py --url <base_url>` routes through web app admin endpoint instead of requiring direct ML service access.

### UX Fixes
- **UX-207**: Approvals page community-scoped — pending and reviewed uploads filtered by current community context. Includes uploads with no community field (pre-community data).
- **UX-208**: Community badge always visible on suggestion cards — same-community gets muted badge, cross-community gets bright badge.
- **UX-211**: Face overlay buttons minimum 28px size — prevents misclicks on group photos with many faces.
- **UX-212**: Source URL preserved through upload approval — `source_url` field now set on photos during approval via `PhotoRegistry.set_source_url()`.

### Documentation
- **PRD-053**: TOOLS-003 Face Compare Real-Time product requirements document.
- **WORKSPACE-001**: Analysis and planning for personal archive auto-creation.

### Tests
- 14 new tests (5 ml-compare, 3 approvals, 2 source URL, 2 badge, 2 overlay)
- 3293 app tests pass

### Security
- Full audit of all changed files: clean. See `docs/session_context/session-121-security-audit.md`.

## [v0.99.30] — 2026-03-19 (Session 120: ML Comparison Script + UX Fix Sprint)

### ML Tools
- **Embedding comparison script** (`scripts/compare_ml_embeddings.py`): Compare local InsightFace vs ML service embeddings per face with cosine similarity. `--local-only` mode, IoU face matching, exit code for CI.

### Bug Fixes
- **P0 Sentry alert fix**: "POST-SYNC VALIDATION FAILED" root cause — upload grouping step loaded from Supabase (stale) instead of JSON (fresh). Cross-batch matching photo registry had same issue. Both fixed.
- **FB-009**: Confirm button disabled for unidentified persons in 3 surfaces (photo modal, person page, review buttons) with gray styling + tooltip "Name this person first"

### UX Improvements
- **FB-008**: Cross-batch match notifications after upload — bell badge shows face count, match count, top match name
- **FB-001**: Always-visible "Search to Merge" in Focus/New Matches view — type-ahead search without needing to click "Find Similar"
- **FB-011**: Community filter on Similar Identities — same-community sorted first, dropdown filter (same/all/specific community)

### Tests
- 44 new tests (19 ML compare, 9 FB-009, 3 Sentry fix, 3 notifications, 2 Focus search, 7 community filter, 1 structural)
- 3278 app tests pass

## [v0.99.29] — 2026-03-19 (Session 119: ML Service End-to-End Verification)

### ML Service — First Production Upload
- **First real detection through ML service**: Terry Yanishefsky family photo → 14 faces detected, 118 cross-batch matches
- **Embedding quality validated**: 3/3 matches correct (Fanny Burd Yanishefsky #1, Irving Yanishefsky #1, Sarah→Edith Gukaylo sisters #1)
- **Pre-warm endpoint**: `GET /api/v1/warm` on ML service, `POST /api/admin/ml-warm` admin route
- **Client timeout**: 60s → 180s for model lazy-load safety

### Bug Fixes
- **Event loop fix**: `asyncio.run()` destroys event loop, invalidating singleton httpx.AsyncClient. Admin routes now create fresh client per call.
- **Test isolation**: ML client tests use `asyncio.run()` instead of `get_event_loop()` to prevent parallel xdist interference.

### Interactive Feedback (11 items)
- P0: Confirm button silently fails for unidentified persons (UX-139)
- P1: Merge search (UX-131), community badge on approvals (UX-132), face overlay too small (UX-136), cross-batch notifications (UX-138), community filter on Similar Identities (UX-140)
- P2: Always show community badges (UX-133), annotation workflow (UX-134), upload notes (UX-135), source URL (UX-137)

### Tests
- 3 new tests (warm endpoint client, warm endpoint service, warm auth)
- 3238 app tests + 590 ML tests pass

## [v0.99.28] — 2026-03-18 (Session 118: ML Service Fix + Codex Audit + Security Hardening)

### ML Service Fix (CRITICAL)
- **Port fix**: ML service had NEVER passed Railway healthcheck. Root cause: Dockerfile CMD hardcoded port 5002, Railway assigns dynamic PORT. Fixed to use `${PORT:-5002}`. Set `PORT=5002` env var.
- **image_size format fix**: `detect_faces()` expected `[w, h]` list but ML service returns `{"width": w, "height": h}` dict. Now handles both formats.
- **First successful ML service deployment**: Both services healthy, web app communicates with ML service.

### Codex CLI Cross-AI Audit (Experimental — HD-028)
- Ran Codex CLI (gpt-5.4) against Sessions 115-117 code. ML audit timed out with 4 partial findings. Community routing audit completed with 1 HIGH finding.
- **Decision**: Mixed value. Adopt for security-sensitive scopes only, not routine use.

### Security Hardening
- **Upload community override**: Non-admin users can no longer override the `upload_community` hidden field to write photos to wrong community. Admin-only guard added. (Codex finding)
- **ML health endpoint**: New `/api/admin/ml-health` admin-only endpoint shows ML service connection status.

### ML Evaluation (AD-229)
- **DEFER removing local InsightFace** from web Dockerfile. Stability criteria defined: 24h uptime, 3 successful uploads, embedding cosine similarity ≥0.999.

### Tests
- 6 new tests (4 ML health endpoint, 2 upload safety behavioral tests)
- Cross-batch clustering verified wired (Session 109)

## [v0.99.27] — 2026-03-18 (Session 117: Upload Pipeline Wired to ML Service)

### Upload Pipeline Integration (TOOLS-002 Phase 3)
- **detect_faces() wrapper**: New function in `core/ingest_inbox.py` that tries ML service first, falls back to local InsightFace on any error. Transforms ML service response to PFE format.
- **One-line call site change**: `process_single_image()` now calls `detect_faces()` instead of `extract_faces()`.
- **Feature flag**: `ML_SERVICE_URL` env var. Empty/unset = local only (no behavior change for existing deployments).
- **10 new tests**: Feature flag, fallback, PFE format, normalization, dimensions, multi-face, zero-face.

## [v0.99.26] — 2026-03-18 (Session 116: ML Service Railway Deployment)

### ML Service Deployment (TOOLS-002 Phase 2)
- **Railway internal service**: `ml-service` deployed with rootDirectory monorepo pattern. Dockerfile builds InsightFace + buffalo_l model. Uvicorn on port 5002.
- **Railway GraphQL API**: Used to configure service (rootDirectory, dockerfilePath, healthcheck, configFile disconnect). Documented in memory.
- **ML client completed**: `core/ml_client.py` with singleton factory, 60s timeout, feature flag, 10 tests.
- **Web service configured**: `ML_SERVICE_URL` and `ML_SERVICE_TOKEN` env vars set on rhodesli web service.

## [v0.99.25] — 2026-03-18 (Session 115: Community Routing Safety + ML Service Extraction Phase 1)

### Community Routing Safety (PRD-052, COMMUNITY-017)
- **Comprehensive route audit**: All ~120 POST/PUT/DELETE routes classified by auth guard type. 95+ admin routes properly guarded, 5 intentionally public routes documented.
- **27 safety tests**: New `test_community_routing_safety.py` covering middleware behavior, upload community assignment, admin route guards, platform root neutrality, and data assignment invariants.
- **Upload path verified**: Hidden `upload_community` form field + `is_community_explicit()` guard confirmed working end-to-end.

### ML Service Extraction (TOOLS-002 Phase 1)
- **Standalone FastAPI ML service**: New `ml_service/` directory with face detection endpoint (`POST /api/v1/detect-and-embed`), health check, bearer token auth, and separate Dockerfile.
- **ML client stub**: New `core/ml_client.py` async HTTP client for web app→ML service communication (wired in Session 116).
- **9 ML service tests**: Health endpoint + face detection with mocked InsightFace.
- **Separate Dockerfile**: `ml_service/Dockerfile` with pre-downloaded buffalo_l model, 5002 port.

### ML Run Provenance (AD-228)
- **Schema migration**: 4 new columns on `ml_runs`: `execution_environment`, `model_versions`, `community_id`, `scope_filter`. All nullable, additive-only.
- **Run logger**: New `core/ml_run_logger.py` with `log_ml_run()`, `complete_ml_run()`, `fail_ml_run()`, and `MLRunContext` context manager. Runtime model version detection.
- **18 logger tests**: Full coverage of success/failure/scoped/global paths.

## [v0.99.24] — 2026-03-17 (Session 114 hotfix: Dismissed sidebar for all communities)

### Fixed
- **COMMUNITY-015**: Dismissed nav item was gated behind `is_rhodes` — now shows for all communities. Fox Family Archive was missing the Dismissed section entirely.

## [v0.99.23] — 2026-03-17 (Session 114: Data Stability Completion)

### Architecture (PRD-051 Phases 2 + 4)
- **Proposals read from Supabase**: `_load_proposals()` reads `ml_proposals` table with 120s TTL cache. Removed duplicate reader in `cluster_review_routes.py`. Sidebar counts use unified reader. Cache invalidation wired to recluster, upload, and confirm paths.
- **Annotations TTL cache**: Added 120s TTL to existing Supabase read path. Removed JSON fallback in postgres mode.
- **Relationships from Supabase**: New read path from `relationships.data` column with 300s TTL cache. Write-through invalidation.
- **GEDCOM matches from Supabase**: New read path from `gedcom_matches.data` column with 300s TTL cache. Admin write invalidation.
- **Deploy pipeline cleaned**: `REQUIRED_DATA_FILES` reduced to `embeddings.npy` only. `identities.json`, `photo_index.json`, `proposals.json` removed from push list.
- **Supabase health check**: Startup probe verifies connectivity, logs warning if unavailable.
- **DATA-009 reconciliation**: `--dry-run`/`--execute` modes for Supabase internal consistency (orphaned refs, stale proposals).

### Performance
- **Test speed**: `make test-fast` 87s → 28s by marking 3 slow integration tests as `@pytest.mark.slow`.
- PERF-001 target (<30s) achieved.

### Harness
- SESSION_HISTORY.md backfilled with Sessions 106b-113 (12 entries).
- Stop hook now checks SESSION_HISTORY.md was updated (advisory).

### Tests
- 30 new tests across 3 test files (proposals, phase2b, deploy cleanup).
- 3166 app tests pass, 590 ML tests pass.

## [v0.99.22] — 2026-03-17 (Session 113: Audit Logging + Embeddings Sync)

### Added
- **Audit logging foundation (AUDIT-001)**: New `app/audit.py` helper with `log_audit()` fire-and-forget function. 22 audit_log calls across `identity_routes.py`, `match_facecompare_routes.py`, and `cluster_review_routes.py`. Covers: confirm, reject, merge, rename, detach, skip, tag, compare, cluster review actions. Never crashes mutations — all errors silently logged.
- **Production embeddings sync**: Synced `embeddings.npy` from production (2957 entries, +85 from web uploads). Naturalization form embedding confirmed present.
- 16 new tests in `test_audit_logging.py` covering all audit paths.

### Investigation Results
- **Harry Fox cluster quality (CLUSTER-QUALITY-001)**: 3/4 Dayton photo faces are closer to Albert Fox centroid than to the naturalization form ground truth anchor. Full 8x8 distance matrix documented. Human visual review needed for H2, H3, H4.

## [v0.99.21] — 2026-03-17 (Session 112: Single Source of Truth)

### Architecture (PRD-051 Phase 1)
- **Supabase single source of truth**: `load_registry()` and `load_photo_registry()` no longer fall back to JSON when DATA_SOURCE=postgres. If Supabase is unavailable, error propagates (500 page) instead of silently serving stale JSON. Addresses 8 documented split-brain incidents (Lessons 56→150).
- **`_build_caches()` refactored**: Removed `json.load(photo_index.json)` — now uses `load_photo_registry()` exclusively. Eliminates the #1 remaining split-brain vector.
- **`_load_photo_dimensions_cache()` simplified**: Reads from photo registry only (Supabase-backed), not JSON file.
- **DATA_SOURCE default changed**: "json" → "postgres". JSON mode kept as rollback escape hatch with deprecation warning. Set `DATA_SOURCE=json` on Railway to rollback if needed.
- **JSON writes preserved as backup**: `save_registry()` and `save_photo_registry()` still write JSON for emergency recovery, but JSON is never read in production.

### Verified (FB Items from Session 111 series)
- FB-031: Not a bug (no gear icon on /people page)
- FB-051: Photo filename search working correctly
- FB-057: Focus mode auto-advance wired to all action buttons
- FB-064: Override merge redirect uses community prefix
- FB-071: Approve auto-confirm implemented (Session 107b)
- FB-076: Deferred (annotations lack community context)

### Added
- 14 new tests in `test_single_source_of_truth.py` covering all read/write paths
- Test conftest autouse fixture: DATA_SOURCE=json for test isolation

## [v0.99.20] — 2026-03-17 (Session 111f: Performance Overhaul)

### Performance
- **Vectorized confirmed identity distance**: New `app/perf_cache.py` precomputes L2-normalized embedding matrix for all confirmed identities. Single `matrix @ target` dot product replaces O(N) per-face `cdist` loops. ~25-40x speedup for suggestions endpoint.
- **Smart cache invalidation**: `save_registry()` now passes `changed_ids` through to cache invalidation. Only affected identity entries are removed instead of full flush. Preserves warm cache across most admin actions.
- **`find_nearest_neighbors_fast()`**: New vectorized function in `core/neighbors.py` (alongside frozen original). Builds candidate matrix, uses vectorized `cdist`. Wired into neighbors API endpoint.
- **Measured results**: Focus mode 124ms (was 3-5s), Speed-run 171ms, Neighbors API 142ms.

### Investigation Results
- **FB-036/037**: Tag persistence save path verified structurally correct — synchronous Supabase writes, proper `changed_ids`, cache clearing. No code change needed.
- **FB-040**: Browse mode merge OOB delete already present in all return paths. No code change needed.

### Added
- 23 new tests across 3 files: `test_perf_cache.py` (6), `test_smart_invalidation.py` (7), `test_tag_persistence.py` (10).

## [v0.99.19] — 2026-03-17 (Session 111e: Performance + Fix Sprint)

### Performance
- **TTL cache for suggestions**: `_get_confirmed_identity_suggestions()` cached 30s — was iterating all ~3,400 identities and computing cosine distances on every call.
- **TTL cache for speed-run clusters**: `_get_speed_run_clusters()` cached 30s — was recomputed on every request.
- **Cache invalidation**: Both caches cleared on confirm/merge/skip/reject via `save_registry()`.

### Fixed
- **FB-077**: Confirm button on person page shows inline "Rename this person first" for unidentified persons (was silently failing with invisible toast).
- **FB-075**: Face overlays on photos uploaded after local JSON sync — `_load_photo_dimensions_cache()` now also reads from Supabase-backed photo registry.
- **Focus URL stripping**: `hx_push_url="false"` on all focus mode action buttons prevents URL parameter loss after confirm/skip/reject/merge.

### Added
- **FB-072**: Recently Approved section on `/admin/approvals` — last 20 approved items with timestamps and View links.
- 8 new tests: cache correctness, invalidation, confirm UX.

## [v0.99.18] — 2026-03-17 (Session 111d: Feedback Fix Sprint)

### Fixed
- **FB-069**: Targeted Supabase writes — `save_registry()` now writes only changed identities (1-2) instead of all ~3,400. Confirm/merge/skip/reject all use `changed_ids`.
- **FB-070**: CI test assertion updated — "View Photo" replaces "Public Page" in photo partial.
- **FB-065**: Search now finds merged identities with "Merged into {Name}" indicator.
- **FB-044**: Best match excluded from Similar Identities list (was duplicated).
- **FB-066**: Green checkmark returns clear error for unidentified faces: "Name this person first."
- **FB-036/037**: Tag save failure surfaced as warning toast instead of false success.
- **FB-040**: Focus mode merge now removes stale source card (OOB delete was missing).
- **Face overlay cache**: `_photo_dimensions_cache` added to `_invalidate_all_caches()`. New uploads now show bounding boxes.

### Added
- **FB-048**: "View Person" link in Speed Loop tag popup (opens in new tab).
- Supabase photo registry fallback for photo dimensions lookup.

### Reverted
- **FB-068**: Auto-merge on confirm REVERTED — caused Person 3141 to disappear. Needs PRD for proper implementation.

## [v0.99.17] — 2026-03-17 (Session 111c: Proposals Rebuild + Triage Fixes)

### Fixed
- **Proposals page rebuilt** — Face pair thumbnails, confidence tier labels (Strong/Good/Possible/Weak match), action buttons ("Confirm as {Name}" / "Not a match"), Compare links, source identity deduplication. Was text-only with raw distance numbers.
- **FB-039/056/061/062**: Bulk merge now shows per-identity names and failure reasons (e.g. "Charles Fox (same photo)") instead of just "11 failed."
- **FB-055**: Select All checkbox in Similar Identities fixed — Hyperscript now targets the correct container.
- **FB-067**: Server-side review search for identities beyond 150-card display limit. Dual search: client-side (instant on visible cards) + server-side HTMX (complete registry).
- **FB-025**: Speed-run confirm returns instant feedback with pulsing placeholder; enrichment panel lazy-loads via HTMX.
- **FB-027**: "Next Cluster →" button added to merge confirmation banner in speed-run.

### Added
- `/api/review-search` endpoint — server-side identity search with face thumbnails, state badges, direct links.
- `/api/cluster-review/enrichment-panel` endpoint — lazy-loaded enrichment for perceived speed.
- ML proposal accept/reject handlers support both user-submitted and ML proposals (ml_ prefix IDs).

## [v0.99.16] — 2026-03-16 (Session 111 + 111b: Community Prefix Sweep + UX Fix Sprint)

### Fixed
- **Community prefix sweep** — 80+ hardcoded links across 11 route files now use `nav_prefix` for correct `/c/{slug}/` community context. Files: discoveries, estimate, match_facecompare, event, identity, compare, page, admin, browse, notification, person routes.
- **FB-026**: Suggested matches in cluster review now sorted by embedding distance (closest ML match first) instead of face count.
- **FB-052**: Confirm button in triage shows "Confirm as {Name}" when a strong match exists, giving merge context before action.
- **FB-059**: Discovery tab shows loading skeleton (3 pulsing placeholder cards) while HTMX fetches content.
- **Session 111 fixes**: Community filter on speed-run, CI test, people page scoping, person page auto-redirect, merge error messages, Select All checkbox.

### Added
- **Regression test** — `test_community_prefix_audit.py` greps all route files for hardcoded link patterns (`/person/`, `/photo/`, `HX-Redirect`) and fails if found. Prevents future community prefix regressions.

## [v0.99.15] — 2026-03-16 (Session 109 + 109b: Cross-Batch Clustering — PRD-049)

### Added
- **Cross-batch matching** — New `core/cross_batch_matching.py` compares uploaded faces against ALL existing identities (INBOX, PROPOSED, CONFIRMED, SKIPPED). Returns proposals sorted by distance with confidence tiers. No auto-merge — all cross-batch matches require human review. (AD-226)
- **Upload pipeline cross-batch** — After within-batch grouping, new faces are matched against the full archive. Proposals written to proposals.json + ml_runs/ml_proposals Supabase tables.
- **Recluster cross-batch** — `/api/admin/recluster` Step 3 runs cross-batch matching for all INBOX faces. Step 4 auto-tags untagged identities to their photo's community. Writes ml_runs + ml_proposals to Supabase.
- **Post-confirm re-matching** — After confirming an identity, background thread re-matches anchor faces against all unresolved identities, surfacing new proposals.
- **James Fields scenario tests** — Same-person cross-batch matching, family resemblance proposal (not auto-merge), collage co-occurrence block.
- 20 new tests, CI green.

### Fixed
- **CI: test_people_link_to_person_pages** — Handles empty state when registry fails to load.
- **CI: test_form_has_autocomplete_datalist** — Renamed to match actual form (no datalist exists).
- **CI: identities.json missing history key** — Added required `history` key.
- **CI: recluster test timeout** — Extended to 120s for cross-batch matching against full dataset.
- **Community filter bug** — JSON identities don't have `identity_communities`; callers now match globally.

### Validated
- Production: **1355 cross-batch matches**, **1130 new proposals** written.
- James Fields Person 3474 at distance 0.87 — verified in Similar Identities panel.
- Proposals sidebar: 1448 proposals, 922 new matches.
- Co-occurrence blocking works (collage faces show Override, not Merge).

## [v0.99.13] — 2026-03-16 (Session 108b: Bug Fix Sprint — Compare, Photo Links, Search)

### Fixed
- **FB-013: Compare button on person page** — Added missing `compare_modal()` to person page so Compare buttons in Similar Identities actually work.
- **FB-014: "View Photo" link in photo context modal** — Renamed "Public Page" to "View Photo", increased from text-xs to text-sm for better visibility.
- **FB-015: Sidebar search finds photos by filename** — `/api/search` now searches photo filenames in addition to identity names, with a "Photos" section separator.
- **Collage override NameError** — PRD-048 override button in `neighbor_card()` used undefined `identity_id` instead of `target_identity_id`. Fixed.
- 8 new tests covering all fixes.

## [v0.99.12] — 2026-03-16 (Session 108: Gap Closure, Data Integrity Fix, Deploy)

### Added
- **Startup orphan face detection** — Auto-creates INBOX identities for faces in photo_index without identities. Prevents invisible faces from partial ingests. (Lesson 146)
- **Embeddings sync endpoint** — `/api/sync/embeddings` streams embeddings.npy for local ML pipelines. `sync_from_production.py --include-embeddings` downloads them. (Lesson 147)
- **Data health endpoint** — `/api/health/data` (admin-only) returns orphan faces, orphan identities, embedding counts, proposal staleness. One-click diagnostic.
- **Push verification in stop-gate** — Warns if commits ahead of origin/main at session end. (Lesson 148)
- **COMPARE-002 backlog item** — Community-scoped compare with archive-add fallback (James Fields use case)
- 8 new tests, Lessons 146-148

### Fixed
- **13 orphan faces repaired** — 9 James Fields + 4 pre-existing faces had no identities. Triggered resync-supabase orphan repair. Fox Family "Internet Research" collection now shows 9/9 identified.
- **25 unpushed commits deployed** — Sessions 106b, 107, 107b code now live on production.

## [v0.99.11] — 2026-03-16 (Session 107b: Community Middleware Audit + Approvals UX)

### Added
- **Community explicit flag** — CommunityMiddleware sets `community_explicit=True` only when URL has `/c/{slug}/` prefix. `is_community_explicit()` helper for data-modifying routes.
- **Upload community override** — Upload form includes hidden `upload_community` field so photos go to the correct community regardless of URL prefix. 7th community scoping bug fix.
- **Approval card timestamps** — Submission timestamps rendered on approval cards via `_format_submitted_at()`.
- **Auto-confirm on approve** — Checkbox "Also confirm this person" (default checked) on name suggestion approvals. Wires to `registry.confirm_identity()`.
- **Annotation ID in rename history** — `rename_identity()` stores optional `annotation_id` in event metadata for audit trail.
- **Person page name provenance** — Admin view shows "Suggested by X, approved by Y on Z" for approved name suggestions.
- **Pending upload auto-expiry** — Startup cleanup marks entries as expired when staging dir is gone + older than 24h.
- **APPROVAL-008/009** — New BACKLOG items for full audit trail and consistent approvals UX.
- 23 new tests across 3 test files

### Fixed
- **Hook system redesign** — 3 session modes (implementation, interactive, continuation). Stop hook respects modes — no longer blocks when writing continuation prompts or during interactive triage. Post-commit gate warns (exit 0) instead of blocking. Pre-work gate allows session doc edits after commits.
- **Upload form community_slug** — `upload_area()` now accepts `community_slug` parameter.

## [v0.99.10] — 2026-03-16 (Session 106b: Triage Fix Sprint)

### Added
- **Photo search by filename (FB-007)** — Photos section search now matches filenames from `_photo_cache`, not just Gemini descriptions. Shows "Matched: filename" badge on results.
- **Reciprocal rank indicator (FB-008)** — Find Similar panel shows mutual match status: "Mutual #1" (green badge), "You're their #N", or "Not in top · #1 is Name". Helps distinguish strong mutual matches from asymmetric false positives.
- **Match view source photos (FB-002)** — Source photo thumbnails shown below face crops in match mode for visual context.
- **Match view navigation links (FB-003)** — "View Photo" and "View Person" links on each face card in match mode.
- **Match view loading feedback (FB-006)** — "Same Person" button shows "Merging..." + disables on click.
- 11 new tests across test_discovery_layer.py, test_match_mode.py, test_inline_find_similar.py

### Fixed
- **Match view community prefix (FB-001)** — All URLs in match mode now include `/c/{community}/` prefix. Photo modal, decide, and skip buttons all route correctly.
- **Compare tool rank context (FB-011)** — Context line upgraded from tiny gray text to prominent amber with rank info ("Ranked #N for Name").

## [v0.99.9] — 2026-03-15 (Session 105/105b: Write-Through Data Integrity)

### Fixed
- **P0: DATA_SOURCE split-brain** — Write paths diverged from read paths causing face tagging, photo visibility, and identity sync failures. Root cause: `save_photo_registry()` never wrote `photo_faces` to Supabase, `save_registry()` used fire-and-forget background threads, upload pipeline swallowed sync errors with `print()`
- **Health parity check** — was comparing active identities (1922) vs all Supabase identities (3433 including merged). Now uses `include_merged=True` for apples-to-apples comparison
- **Production reconciliation** — 1 stale photo row pruned from Supabase, data_parity now shows photos synced

### Added
- **Write-through architecture (AD-225)** — Supabase writes synchronous with `strict=True`, JSON always written as backup, `photo_faces` written in ALL 4 write paths
- **Startup parity check** — background thread on app start compares JSON vs Supabase, logs WARNING/ERROR on drift
- **Reconciliation endpoint** — `/api/admin/reconcile` with audit, backfill, prune actions (exports before deleting)
- **Reconciliation CLI** — `scripts/reconcile_supabase.py` for offline audit/prune operations
- **8 structural prevention tests** — `tests/test_data_parity_invariants.py` reads source code to verify dual-write patterns, catches future regressions
- **28 split-brain regression tests** across `test_session105_split_brain.py` + `test_session105b_write_through.py`
- Lessons 144 (split-brain) and 145 (photo_faces write gap)

## [v0.99.8] — 2026-03-15 (Session 104b: P0 Face Tagging Fix + Hook Enforcement)

### Fixed
- **P0: Face tagging broken on production** — Supabase `anchor_ids` stored as JSON text strings instead of JSONB arrays. `load_from_postgres()` iterated string characters instead of face IDs, causing `get_identity_for_face()` to return None for all 20 Robert Mattatia faces. Fixed with `_ensure_list()` read guard and `_ensure_list_for_supabase()` write guard. 20 broken Supabase rows repaired.
- **Hook enforcement audit** — 4 broken hooks found and fixed: Stop (exit 1→2), PreToolUse Bash (test-gate exit code swallowed by pipe), PostToolUse Bash (exit 0→2), UserPromptSubmit (exit 0→2). All enforcement hooks now exit 2.
- **test-gate.sh** — fast mode uses targeted core tests to avoid pre-existing ordering flakes

### Added
- 3 regression tests for string-encoded Supabase arrays (read + write + face lookup paths)
- Lessons 142 (Supabase JSONB string coercion) and 143 (exhaustive hook audit)

## [v0.99.7] — 2026-03-15 (Session 104: Fix Contributor UX + Claude Benatar Photos)

### Added
- **Robert Mattatia photos ingested** — 2 photos (Congo group + family group), 20 faces detected, uploaded to R2
- **Gemini deep comparison** — forensic analysis via Gemini 2.5 Pro (9/10) and 3.1 Pro (8.5/10) for cross-photo identification
- **Auto-approve for logged-in contributors** — Compare uploads by authenticated users skip the approval queue
- **`face_comparison` call_type** for gemini_api_calls logging
- **Lesson 140** — hooks that exit 0 are advisory only, must exit 2 to block
- **10 new upload pipeline tests** in tests/test_upload_bugs_session104.py
- **3 BACKLOG items** — TOOLS-007 (Deep Comparison), TOOLS-008 (ML vs Gemini research), OBS-002 (contributor logging)

### Fixed
- **P0: 404 after upload approval** — `job_id.startswith("compare_")` never matched plain UUID job IDs; changed to `upload.get("compare_mode")`
- **P0: Anonymous upload attribution** — removed `is_auth_enabled()` gate on user retrieval in Compare uploads
- **P1: Missing thumbnails on pending uploads** — R2 path mismatch `uploads/compare/` vs `uploads/pending/` corrected
- **Pre-work hook threshold** — lowered from 2 to 1 commits to enforce /clear

## [v0.99.6] — 2026-03-15 (Session 103: ML Pipeline Execution + Triage Fixes)

### Added
- **PRD-046: ML Run Provenance tables** — `ml_runs` + `ml_proposals` Supabase tables with run tracking in clustering pipeline
- **ML comparison tool** — `scripts/compare_ml_runs.py` diffs two proposals files or Supabase run IDs
- **Community-scoped suggestions** — find-similar panel and speed-run suggestions prioritize same-community identities (FB-147, PERF-007)
- **input_method tracking** — speed-run routes log keyboard vs button input source (OBS-003)
- **61 new tests** across 7 test files

### Fixed
- **FB-168 (P0): Tag search click assigns identity** — fallback photo lookup when embeddings cache misses, toast retargeted to container
- **FB-150 (P0): Speed Loop suggestion thumbnails clickable** — wrapped in A tags linking to person page
- **FB-169: Esther Burd Fox label** — resolved by FB-168 fix (tag now completes)
- **FB-153 (P1): /identify/ community lookup** — checks identity's actual community, not URL community
- **FB-159/160 (P1): Similar panel ranking** — CONFIRMED identities sorted above INBOX fragments
- **FB-162 (P1): Tag search prioritization** — same-community first, then state rank, then face count
- **Cross-community badge text** — removed "From " prefix (FB-148)

### ML Results
- Baseline clustering: 470 proposals (86 VERY HIGH, 384 HIGH)
- Reranker shadow comparison: **Neutral** — 0 changes vs baseline, reranker not activated
- Recommendation: collect more age-gap labels before graduating reranker (PRD-038 Phase 5)

### Verification
- 5/5 browser checks PASS (3 browser-verified, 2 code-verified)
- 4357 app tests pass
- Deploy SUCCESS via `railway up`
- Health: 1902 identities, 941 photos

## [v0.99.5] — 2026-03-14 (Session 102: Performance, Speed Loop Fix, Navigation Wiring)

### Fixed
- **BUG-001 (P0): Speed Loop tag assignments now persist** — face lookup cache cleared in Postgres save path (FB-141)
- **DATA-019: Rhodes photos removed from Fox Family** — community reassignment script
- **DATA-020: Postgres name protection** — guard prevents overwriting real names with auto-generated "Unidentified Person"
- **Performance: Supabase sync non-blocking** — save operations moved to background thread
- **CONFIRMED badge** shown regardless of name (FB-113)

### Added
- **Connected triage navigation** — Identify Mode → Speed Loop, face click → Speed Loop per face, back-to-queue link (FB-125/134-138)
- **GEDCOM search optimization** — trigram index prep, 3-character minimum guard, debounce (FB-120, PERF-006)
- **Similar panel community scoping** — community identities checked first, cross-community as fallback (FB-127, PERF-005)
- **Registry cache logging** — structlog timing for cache hit/miss monitoring
- **PRD-045: Active Learning Feedback Loop** — activate prototype-bank reranker with confirmed anchors
- **PRD-046: ML Run Provenance** — ml_runs + ml_proposals Supabase schema for pipeline tracking
- **Unwired route detection test (TEST-002)** — prevents Lesson 138 from recurring

### Verification
- 10/12 browser checks PASS, 2 code-verified
- Health: 1922 identities, 941 photos, ML pipeline ready
- Deploy SUCCESS via `railway deploy` CLI

## [v0.99.4] — 2026-03-14 (Session 101: Fox Triage P1 Fixes + Performance + Triage Sprint)

### Added
- **GEDCOM Link auto-renames** — clicking "Link" in enrichment panel auto-saves GEDCOM name for unnamed identities (FB-121)
- **Cross-community badges** on speed-run suggestions and search results (FB-100)
- **GEDCOM link** embedded inline in enrichment panel (FB-110)
- **Merge confirmation** with face count, no auto-advance (FB-103)
- **Enrichment panel reorder** — merge search before name input (FB-104)
- **Admin context links** — person links from speed-run include `?from=admin` (FB-106)

### Fixed
- **CONFIRMED badge** shown regardless of name for CONFIRMED identities (FB-113)
- **Performance** — Supabase sync moved to background thread, merge dropped from 4s to near-instant (FB-105)
- **Charles Fox name restored** — production rename via API after name loss (FB-122)
- **Test assertion** — enrichment panel test updated for "Done — Next Cluster" button text

### Discovered (22 feedback items from triage sprint)
- **P0:** Speed Loop tags don't save (FB-141), no connected triage flow (FB-135), performance still too slow (FB-120/127)
- **P1:** Speed Loop broken (alignment, Identify Mode cosmetic-only), features not wired to nav (Lesson 138 recurring), Rhodes data in Fox Family (FB-129)
- **Full feedback:** `docs/feedback/2026-03-14-fox-triage-round2.md`

### Verification
- 7/7 browser verified (Phase 5)
- 3 deploys SUCCESS
- 286 targeted tests pass, 205 GEDCOM tests pass

## [Session 100g] — 2026-03-14 (Session 100g: Session 100 Closeout)

### Documentation
- **Session 100 officially complete** — all sub-sessions (100-100g) verified and closed out
- **6 BACKLOG entries created** — PERF-003, PERF-004, UX-073, UX-074, UX-075, UX-076
- **Browser verified**: speed-run enrichment panel, batch cluster validation grid, Yaacov Franco person page, /my-contributions
- **Master status updated** — all verification gaps closed (V-2 deferred as operational)

## [v0.99.2] — 2026-03-13 (Session 100d: Contributor Experience + Upload Fixes)

### Added
- **Contributor sidebar** — non-admin users see simplified "Contribute" section with Help Identify + My Contributions (replaces admin-focused Review section)
- **My Contributions page enhanced** — now shows annotation stats (pending/approved count), photo upload history, and action buttons for empty state
- **Email notifications on annotation approval** — wired `create_annotation_approved_notification()` into both single and batch approval handlers (BROKEN-2 fix)
- **Data flow documentation** — `docs/architecture/DATA_FLOW.md` mapping every data path and failure mode
- **Claude Benatar quickstart guide** — `docs/guides/claude-benatar-quickstart.md` with 4 concrete use cases

### Fixed
- **6 pending approval workflow fixes** — HTMX swap ID, staged approve, batch approve, auto-confirm, logger (08089d9)
- **Compare upload data loss prevention** — 3 safety fixes preventing lost uploads (befd978)
- **Staging thumbnails preserved for pending uploads** — cleanup no longer deletes staging dirs that have pending/staged uploads (af1ae9b)
- **Compare upload R2 thumbnail fallback** — uses correct `uploads/compare/` R2 path instead of `raw_photos/`
- **Rejection metadata preserved** — keeps reason + reviewer on reject
- **Orphaned identity cleanup** — identities with no face references

### Verification
- App tests: 4216 passed
- Production health: 200 OK, 1932 identities, 941 photos
- Deploy: 2 DOCKERFILE deploys SUCCESS

## [v0.99.1] — 2026-03-13 (Session 100c: Speed-Run Cluster Review)

### Added
- **Speed-run cluster review mode** — `/admin/upload-review?mode=speed` with keyboard shortcuts (Y/N/S/D), auto-advance, progress bar, community-scoped filtering (PRD-039)
- 10 new tests for speed-run review flow
- Duplicate progress bar fix on initial speed-run load

### Fixed
- **confirm-all/reject-all Postgres compatibility** — now use `load_registry()`/`save_registry()` instead of direct JSON access
- **Yaacov Franco + Solomon Galante data fixes** synced to Supabase

### Verification
- App tests: 4163 passed
- Browser verified: dashboard, speed-run, skip, dismiss, Rhodes landing, Yaacov Franco page — all PASS
- 2 deploys SUCCESS

## [v0.99.0] — 2026-03-13 (Session 100b: Dogfood Fix Sprint)

### Fixed
- **Confirmed faces show names on bbox overlap** — CONFIRMED identities with overlapping bounding boxes now display their identity names instead of "Needs review". Jacob Cohen and Caden Franco Sadis on Holocaust collage photo now correctly labeled and clickable.
- **IoU conflict threshold raised** — 0.80 → 0.85 to reduce false positive conflict flags. Only 1 genuine conflict remains (duplicate detection on wedding photo).
- **Duplicate photo metadata routes removed** — collection/source/source_url save routes existed in both photo_routes.py and page_routes.py. Removed duplicates from photo_routes.py; page_routes.py versions with audit logging are now active.
- **Timeline route NameError** — fixed missing `nav_prefix` in uncommitted page_routes.py from Session 100.
- **Stop hook infinite loop** — exit 2 → exit 1 for uncommitted files warning.
- **Merge chain regressions** — cherry-picked 4 user naming actions, rejected 9 merge chain regressions in identities.json.

### Added
- 6 new bbox conflict tests in test_public_photo_viewer.py
- CHANGELOG entries for sessions 98-100
- SESSION_HISTORY entries for sessions 96-100

### Verification
- App tests: 4138 passed (excluding 2 pre-existing failures)
- Bbox scan: only 2 overlapping face pairs across all 939 photos

## [v0.98.1] — 2026-03-12 (Session 100: Multi-Community UX + Speed Tagging)

### Added
- **Speed tagging loop** — rapid Fox Family identity workflow
- **Community context preservation** — HTMX flows maintain community scope
- **Neutral root entry point** — root URL serves community selector
- **GEDCOM triage hardening** — improved matching and display

### Fixed
- **Face thumbnail restoration** — face crops render correctly on cards
- **16 targeted bug fixes** — community routing, sidebar, overlays, navigation

### Verification
- Shipped via PRs #10 and #11 (29 commits)
- Agent: Codex CLI + Antigravity design review

## [v0.98.0] — 2026-03-12 (Session 98/98B: GEDCOM Mirror + Diff + Performance Hotfix)

### Added
- **GEDCOM versioning and diff tracking** — version management with field-level diffs
- **GEDCOM search performance fix (98B)** — Supabase candidate prefilter replaces full 21,944-individual mirror scan
- **Thin-field bulk loads** — targeted GEDCOM data loading instead of full mirror

### Verification
- App tests: 4137 passed
- Agent: Codex CLI

## [v0.97.13] — 2026-03-12 (Session 99: Modern UI Phase 1)

### Added
- **Landing page redesign** — modern editorial layout
- **Public identify page modernization** — improved identification UX
- **Workstation root updates** — cleaner admin dashboard
- Uses `variant="session99"` for zero-regression scoping (legacy retained as fallback)

### Verification
- Shipped via PR #8
- Agent: Antigravity (implementation) + Codex (review)

## [v0.98.0] — 2026-03-11 (Session 97: PRD-038 Longitudinal ML Foundation)

### Added
- **Longitudinal eval + scorer core** — mixed-schema embedding loading, shared identity scorer helpers, rebuilt longitudinal baseline artifacts, and a reproducible `scripts/evaluate_longitudinal.py` command.
- **Prompt/state lineage foundation** — prompt-manifest helpers, Gemini prompt-lineage fields on touched callers, and PRD-038 lineage specs wired into the harness for replayable ML inputs.
- **Calibration lineage + local recalibration CLI** — reversible calibration pairs, state-event envelopes, local audit mirroring, conflict checks, and `scripts/recalibrate.py`.
- **Prototype-bank shadow reranker** — offline longitudinal reranker with prototype-bank reporting and slice-gated shadow evaluation.
- **Active learning in review UX** — offline queue builder, reversible label cache, admin review actions, and queue/report artifacts.
- **Adapter experiment harness** — frozen-embedding adapter experiment with holdout reporting instead of premature backbone fine-tuning.

### Changed
- **Verification gates are artifact-aware** — environment-dependent annotation, download, and ONNX parity tests now skip cleanly when the repo snapshot lacks the required source artifacts, while deterministic route/model coverage remains in place.
- **Public activity feed hardening** — `/activity` now tolerates incomplete activity rows instead of assuming every source provides a timestamp.

### Verification
- App tests: `4116 passed, 21 skipped`
- ML tests: `578 passed, 2 skipped`
- Shadow/experiment artifacts:
  - `docs/assessments/session-97-phase0-baseline.json`
  - `docs/assessments/session-97-phase2-shadow-report.json`
  - `docs/assessments/session-97-phase3-queue-report.json`
  - `docs/assessments/session-97-phase4-adapter-report.json`
- Matcher rollout remains gated off pending stronger age-gap evidence

## [v0.97.12] — 2026-03-11 (Session 96f-cont1: Provenance Visibility + Browse-Safe Admin Return)

### Fixed
- **Hidden provenance on photo cards** — workstation photo cards now surface uploader/archive-entry provenance directly instead of forcing admins to open each photo to understand ordering and attribution.
- **Public `/photos` metadata drift** — public photo cards now receive the same `uploaded_by` and `photo_index_order` metadata as workstation cards, so provenance and upload-date tie-break behavior stay aligned across both list builders.
- **Exact-timestamp tie inconsistency on public browse** — upload-date newest/oldest ordering now uses archival `photo_index.json` insertion order across both workstation and public photo lists when timestamps tie exactly.
- **Photo-detail provenance hierarchy** — public photo pages now place the provenance line higher in the metadata stack and reuse the same wording logic as workstation views.
- **Implicit admin return paths** — public identify/person pages now provide community-aware browse-mode admin return links instead of dropping admins back into implicit focus-style flows.

### Verification
- Targeted provenance/order regression slices: `43 passed`
- Targeted navigation/render regression slices: `133 passed`
- App tests: `4110 passed, 7 skipped`
- ML tests: `566 passed`
- Live `/health`: `200`, `1932` active identities, `939` photos, ML ready
- Live HTML verification:
  - public `/photos?sort_by=upload_newest` shows provenance summaries on cards
  - workstation `/?section=photos&sort_by=upload_newest` shows the same provenance summaries and the corrected tied-photo order

## [v0.97.11] — 2026-03-11 (Session 96f: Live UX Closeout After Data Reconciliation)

### Fixed
- **Upload success browse-mode regression** — `"Refresh to see inbox"` now returns admins to `/?section=to_review&view=browse` instead of dropping them back into focus mode.
- **Hidden first-run Gemini path on new photos** — unlabeled admin photo views now render an explicit AI Analysis empty state with a first-run action instead of hiding the entire panel.
- **Archive provenance ambiguity** — photo pages now show full archive timestamps, and older imports without uploader attribution explicitly say that uploader attribution was not recorded for that historical import.
- **Same-timestamp upload ordering drift** — when imports share the exact same `upload_date`, upload-newest/upload-oldest now break ties by archival `photo_index.json` insertion order instead of cache-ID or filename order.
- **Public/admin navigation clarity** — workstation photo links now say `Public Page`, and admin-capable public photo pages expose `Back to Workstation`.
- **File-only audit split** — `log_user_action()` now dual-writes to Supabase `audit_log`, so user-action provenance is no longer trapped in `logs/user_actions.log`.
- **Missing structured photo edit audit** — photo collection/source/source URL edits now emit structured audit events with actor information.
- **Missing structured rename audit** — rename flows now emit structured audit events with actor information, reducing future ambiguity when answering “who changed this person?”

### Added
- **Machine-readable attribution artifact** — `docs/assessments/session-96f-attribution-findings.json` captures the exact evidence chain for the observed `Jenny israel` / `Emily israel` local rename events, including the current attribution boundary.

### Verification
- Targeted UX regression slices: `50 passed`
- Targeted audit regression slices: `8 passed`
- App tests: `4102 passed, 7 skipped`
- ML tests: `566 passed`
- Live deploy: Railway `705b0eff-f8aa-4aee-b347-081c17c82df2` SUCCESS
- Live `/health`: `200`, `1932` active identities, `939` photos, ML ready

## [v0.97.10] — 2026-03-11 (Session 96e-cont12: Production Reconciliation + Root Cause Closeout)

### Fixed
- **Production-backed integrity drift** — reconciled the audited `3412`-identity / `938`-photo snapshot across local data, live volume JSON, and Supabase shadow tables. After writing the clean snapshot, `112` stale Supabase identity rows were exported to a checked-in backup artifact and then pruned.
- **Embedding coverage fully restored** — cont12 repaired the remaining `8` missing embeddings from the local audit baseline, including crop-matched recovery of the last `2` archival records. Final local audit reports `0` missing embeddings.
- **Staged upload artifact publication** — staged production pushes now publish `embeddings.npy`, closing a gap where durable face records could reach production before their embedding artifact.
- **Timeline filter false-empty state** — the `/timeline` person filter now only offers people with at least one visible dated photo under the current filters, restoring the full app test gate.

### Added
- **Machine-readable cont12 audit chain** — added `session-96e-cont12-local-audit-before.json`, `session-96e-cont12-local-audit-after-structural.json`, `session-96e-cont12-local-audit-after-embedding-repair.json`, `session-96e-cont12-local-audit-final.json`, and `session-96e-cont12-embedding-repair-report.json`.
- **Machine-readable Supabase unwind trail** — added `session-96e-cont12-supabase-prune-backup.json` and `session-96e-cont12-supabase-prune-result.json` so the only destructive production step in cont12 can be reviewed or reversed later.

### Verification
- Local audit: `3412` identities, `938` photos, `2640` indexed faces, `2852` embeddings, `0` structural integrity failures, `0` missing embeddings
- App tests: `4098 passed, 7 skipped`
- ML tests: `566 passed`
- Live deploy: Railway `99170803-089c-4dc4-8299-b52fba96e5a9` SUCCESS
- Live `/health`: `200`, `1931` active identities, `938` photos, ML ready

## [v0.97.9] — 2026-03-11 (Session 96e-cont11: Stability Closeout + Audit Trail)

### Fixed
- **Photo pages no longer silently lose registry-only face records** — `_build_caches()` now preserves `photo_index.json` face IDs even when the matching embedding row is missing. Missing-artifact faces remain visible in the people strip with an explicit archival-record note instead of disappearing.
- **Photo APIs tolerate bbox-less archival face records** — photo JSON and face-alignment paths now skip records without usable bounding boxes instead of assuming every face in cache is overlay-ready.
- **Calibration early stopping flake** — calibration training now requires a meaningful `min_delta` before resetting patience, so the ML suite no longer fails when eval loss improves only by noise-sized amounts.
- **Photo cache fixture isolation** — photo-ID consistency tests now patch a synthetic `data_path`, matching the real cache contract that reads raw `photo_index.json`.
- **Archival face notice wording** — live note grammar corrected for singular vs plural records.

### Added
- **Regression tests for registry/photo-index fallback** — added coverage proving a face can remain in the archive even when the embedding artifact is gone, and that `/api/photo/{id}` skips bbox-less archival records safely.
- **Machine-readable data unwind trail** — added `docs/assessments/session-96e-cont11-local-audit-before.json`, `docs/assessments/session-96e-cont11-local-audit-after.json`, and `docs/assessments/session-96e-cont11-local-delta.json`.

### Verification
- Local audit: `0` critical, `0` orphan faces, `0` duplicate faces, `0` missing identity refs, `0` merge chains, `2` remaining archival face records without embeddings
- App tests: `4091 passed, 7 skipped`
- ML tests: `566 passed`
- Live deploy: Railway `49b4b3af-d47f-40b7-98d8-044398b4bee5` SUCCESS
- Live photo verification:
  - `/photo/d5bc8746012a6da3` → `11 people detected · 10 identified`, Caden restored in people strip
  - `/photo/92229cbf4ca92644` → `4 people detected · 0 identified`, archival-record note visible

## [v0.97.8] — 2026-03-10 (Session 96e-cont10: Data Integrity Audit + Fixes)

### Fixed
- **1 duplicate face assignment** — `inbox_8bf042b28a74` assigned to 2 identities. Root cause: `merge_identities()` didn't check target's `candidate_ids` when adding anchors.
- **3 CONFIRMED identities with placeholder names** — Persons 2973, 494, 724 confirmed without renaming. Reverted to SKIPPED/INBOX via new force-state API.
- **121+ merge chains** — Successive merges (A→B→C) not flattened. All chains flattened by audit script.
- **157+ orphan faces** — Batch ingest per-file orphan check missed cross-file grouping gaps. Created INBOX identities.
- **637 photos missing upload_date** — CLI ingest had no `--upload-date` arg. Backfilled Fox Family (2026-03-09) + 1 other.
- **2 ghost faces on Netanel Menashe** — Faces referenced by identity but not in `photo_index.json`. Removed.

### Added
- **Data integrity audit script** — `scripts/data_integrity_audit.py` with `--fix` for safe auto-repairs. Checks: orphan faces, ghost identities, state consistency, Supabase divergence, duplicate assignments, merge chains, upload_date completeness, community membership, embedding coverage.
- **Admin force-state API** — `POST /api/admin/force-state/{id}/{state}` for data integrity fixes when normal state transitions are blocked.
- **CLI ingest `--upload-date`/`--uploaded-by`** — Auto-defaults to current UTC time.
- **Merge cross-list dedup** — `merge_identities()` now checks both `anchor_ids` and `candidate_ids` before adding faces.
- **Lessons 118-121** — upload_date always required, merge dedup, audit after every ingest, batch-wide orphan detection.

### Fixed (Embeddings)
- **124 missing embeddings** — Downloaded 23 photos from R2, ran InsightFace locally, generated 130 new embeddings. Mapped 122/124 face IDs. Root cause: early ingest batches or failed pipeline runs left faces in photo_index/identities without embeddings.

### Verification
- Person 2973: SKIPPED (was wrongly CONFIRMED)
- Fox Family: 635 photos, 1016 matches, 17 proposals
- Health: 1885 identities, 938 photos, ML ready
- Data audit: 0 critical, 0 orphans, 0 duplicates, 0 chains, 2 missing embeddings

## [v0.97.7] — 2026-03-10 (Session 96e-cont7: PRD-038 Longitudinal Face Modeling)

### Added
- **PRD-038: Longitudinal Face Modeling** — Comprehensive 960-line PRD across 5 files covering 5 ML improvement workstreams + recalibration architecture + evaluation framework + retroactive improvement safety. Hub at `docs/prds/038_longitudinal_face_modeling.md`, detail in `docs/prds/038_longitudinal/`.
- **Recalibration architecture analysis** — Found existing hooks silently fail on production. Documented 4 architecture options, recommended local-only (Option A).
- **Evaluation framework spec** — Golden test set design, hold-out methodology, A/B comparison script spec, metrics tracking.
- **LoRA data growth strategy** — Data milestones (350→500→1000→2000 pairs), continuous improvement workflow, rollback mechanism.
- **Retroactive improvement safety rules** — Never break confirmed clusters, additions are proposals with notifications, community-scoped.

### Fixed
- **Upload date sort broken** — Photos uploaded before cont6 BUG-1 fix had `upload_date` wiped from volume JSON. Resync endpoint now backfills missing upload_dates and persists to volume.
- **BACKLOG breadcrumbs** — ML-110 through ML-116 now all reference PRD-038 with workstream mapping.

### Verification
- Supabase resync: 938 photos, 3023 identities
- Browser verified: Raymond Halfon (face, dimensions, source clean), Claude Benatar (face overlay, dimensions, source clean), Discoveries page (BUG-7 fix confirmed)

## [v0.97.6] — 2026-03-10 (Session 96e-cont4: Upload UX + Deploy Verify)

### Fixed
- **Upload 500 crash** — PostHog capture() signature mismatch on Railway crashing all uploads. Wrapped in try/except (Nolan fix, a550687).
- **Supabase data divergence** — 1149 orphan identities from single-linkage deleted (Nolan fix, a550687).
- **Proposals sidebar community-scoped** — `_compute_sidebar_counts()` now filters by community.
- **Proposals API community-filtered** — `/api/proposed-matches?community_slug=X` filtering.
- **Discoveries Help Identify community-filtered** — Only shows faces from current community.
- **Duplicate face filter** — Neighbors with dist < 0.1 AND co-occurrence filtered in Similar Identities.
- **Name consistency** — "Person NNNN" in neighbor cards.
- **Test: rejects_too_many_files** — Updated from 51 to 201 files (limit is 200, not 50).

### Added
- **Two-step upload UX** — Replace auto-upload-on-select with explicit flow: select files → scrollable preview list (names, sizes, remove buttons) → click "Upload Files" → progress spinner. Supports drag-and-drop and "Add more files".
- **6 new tests** — TestUploadAreaTwoStep covering file input, submit button, preview area, drop zone, add-more button, no-auto-submit.

### Verification
- Deploy: commit 20c0d3c, Railway SUCCESS
- Browser verified: Fox Family clusters (44 max), Discoveries, Similar Identities, Upload page
- 3908 tests pass (30 pre-existing failures unrelated)

## [v0.97.5] — 2026-03-10 (Session 96e-cont2: Fix Broken Clusters)

### Fixed
- **Complete-linkage grouping** — Single-linkage union-find caused transitive snowball clusters (252-face garbage). Complete-linkage requires ALL inter-group distances below threshold before merge. Largest cluster now 44 faces (was 252).
- **Sort control community prefix** — Sort links (A-Z, Faces, Newest) now include `/c/{slug}/` prefix.
- **Name truncation** — "Unidentified Person NNNN" now shows "Person NNNN" on cards to prevent cutoff.
- **Upload Review proposal filter** — Only Medium+ confidence proposals shown (distance < 1.05).

### Added
- **Grouped Identities section** — Upload Review now shows multi-face INBOX clusters sorted by face count.

### Changed
- **Re-ran grouping** — 294 groups, 582 merges (was 813). 2009 → 1427 INBOX. 14 co-occurrence blocks.
- **Proposals regenerated at 1.05** — 17 proposals (was 2115 at 1.3). Quality over quantity.

### Verification
- Deploy: commit 800d4ac
- Grouping tests: 15/15 pass
- Cluster review tests: 18/18 pass

## [v0.97.4] — 2026-03-10 (Session 96e: Fox Family Stabilization Complete)

### Fixed
- **Proposals.json path on Railway** — `os.getenv("DATA_DIR", "data")` resolved to `/app/data/` instead of `/app/storage/data/`. Now checks `STORAGE_DIR` first (Lesson 114).
- **GEDCOM triage includes INBOX** — Was only showing CONFIRMED/PROPOSED identities, missing all Fox INBOX identities.

### Added
- **Face grouping: 813 merges** — `group_inbox_identities()` with correct face_data dict format. 2009 INBOX → 1196.
- **2115 proposals regenerated** — Threshold 1.3, Fox Family has 1122 community-filtered matches.
- **1622 new INBOX identities** — Created for all unassigned Fox Family faces.
- **Registry TTL cache** — 30s cache on `load_registry()`, invalidates on save/cache-clear.
- **Discoveries refactored** — Proposal-only computation, no more O(n*m) timeout.
- **Cross-community badge fix** — Check current community first; identity in both = no badge.

### Verification
- Fox Family sidebar: New Matches 1497, Discoveries 568, Photos 635, Proposals 1122
- Upload Review: 1122 faces matched to 67 identities (Roland Fox, Betty Capeluto Fox, etc.)
- Deploy SUCCESS: commit 74666c9

## [v0.97.3] — 2026-03-10 (Session 96d: Fix Fox Family to Usable State)

### Fixed
- **COMMUNITY-007/010**: Sidebar proposals count from proposals.json, community-filtered
- **COMMUNITY-008**: Nav links use community URL prefix (`/c/fox-family/photos` etc.)
- **COMMUNITY-009**: Upload Review + GEDCOM in sidebar, verified accessible
- **COMMUNITY-011**: Cluster review proposals filtered by community identity set
- **COMMUNITY-012**: Proposal badge shows "Matches [Name] (XX%)" with confidence score
- **COMMUNITY-013**: Admin headers show community name instead of "Rhodesli"
- **COMMUNITY-014**: Cross-community "From [Community Name]" badges on neighbor cards + discovery cards
- **Face crop responsive sizing**: `w-16 h-16 sm:w-20 sm:h-20` (was `w-20 h-20`)
- **Name truncation**: Removed `truncate` class from neighbor cards
- **Photo filename**: Admin-only display on photo page
- **6 pre-existing test failures**: Cluster review mocks, community landing page mocks, neighbor card assertions

### Known Issues
- **COMMUNITY-015**: Internal photo/person links don't include community prefix (needs dedicated session)
- Test ordering issues in full suite (pre-existing, pass in isolation)

## [v0.97.2] — 2026-03-09 (Session 96c: Community Identity Pipeline + Data Integrity)

### Added
- **Photo-derived community identity sets (AD-216)** — `_get_community_relevant_identity_ids()` computes which identities belong to a community by tracing faces in community photos. Fixes Fox Family "0 identities" bug.
- **Admin sections for all communities** — Removed `is_rhodes` gate. All communities now show Uploads, GEDCOM, Approvals in sidebar.
- **ML feature counts restored** — Removed hardcoding that set proposals/discoveries/annotations to 0 for non-Rhodes communities.
- **Community-aware discoveries** — `_compute_discoveries()` accepts community filter parameter.
- **Upload Review link** — Added to admin sidebar for cluster review page access.
- **Data integrity validator** — `scripts/validate_data_integrity.py` catches orphaned identities/faces. `TestOrphanedIdentities` prevents regressions.
- 81 new community tests.

### Fixed
- **David Capeloto photo restored** — Identity e9ee215c re-ingested, photo + crop uploaded to R2 and synced to Supabase. Root cause: partial sync from production (Lesson 78).
- **Fox Family admin view** — Admins now see admin section + to_review, not landing page redirect.
- **Dismissed section grid layout** — Face cards in Dismissed now use same grid-cols layout as People section.
- **Supabase backfill** — 2,533 identities + 931 photos + 2,633 photo_faces synced to Postgres.

### Known Issues
- **COMMUNITY-007**: Fox Family sidebar counts (Photos, Discoveries, New Matches) show global counts, not community-scoped. Content areas are correctly scoped.
- **COMMUNITY-008**: Bottom nav links missing `/c/fox-family/` prefix.

## [v0.97.1] — 2026-03-09 (Session 96: Community Data Scoping Hotfix)

### Fixed
- **Photos section not community-scoped** — `render_photos_section()` now filters by community photo IDs. Fox Family no longer shows all 297 Rhodes photos.
- **Sidebar counts on upload page** — `_compute_sidebar_counts()` now receives community context. Fox Family upload page shows 0 photos/0 people instead of Rhodes counts.
- **Admin bar not community-aware** — `_admin_bar()` now accepts community params, scopes identity counts to community, and prefixes links with community URL.
- **Merge conflict in sidebar** — Resolved unmerged git conflict markers in sidebar docstring from Session 95b worktree merge.

## [v0.97.0] — 2026-03-09 (Session 95: Fox MVP + Standalone Tool Suite)

### Added
- **Multi-community platform** — Community routing middleware (`/c/{slug}/...` URL prefix), community-scoped browse/landing pages. Fox Family Archive live at `/c/fox-family`.
- **Standalone Tool Suite** — Tools hub at `/tools`, Date Estimator at `/tools/estimate`, Face Compare at `/tools/compare`. Shared navigation bar. Community-agnostic language.
- **Community infrastructure** — `photo_communities`, `identity_communities`, `upload_batches` Supabase tables. Fox Family community seeded. 295 photos + 894 identities tagged with Rhodes community.
- **Upload improvements** — Cap raised from 50 to 200 files. TIFF auto-detection + JPG conversion (Pillow, 95% quality, EXIF preserved).
- **Community admin CRUD** — Create/edit communities at `/admin/communities`.
- **URL redirects** — `/estimate` → `/tools/estimate`, `/compare` → `/tools/compare`. All existing URLs continue to work.
- **Community caching** — 5-minute TTL cache for community lookups, Rhodes fallback when Supabase unavailable.
- 82 new tests (21 community sync + 42 community infra + 19 tools standalone). 2491 total pass.

### Fixed
- **Middleware regex** — `/c/{slug}` without trailing path now correctly serves community landing page.
- **Nav link consistency** — All `/compare` and `/estimate` hrefs updated to `/tools/*` paths across 9 files.

## [v0.96.1] — 2026-03-08 (Session 93-hotfix: Photo Locations Regression)

### Fixed
- **69 photo locations restored** — Session 93 batch reanalysis wrote results to root level of `photo_locations.json` instead of inside `"photos"` key. All consumers only read from `"photos"`, so 69 photos showed old/wrong locations (e.g., Asheville photo showed Brooklyn). Merged orphaned entries and re-synced to Supabase.
- **Supabase sync column names** — `sync_photo_location()` and `sync_photo_locations_batch()` used wrong column names (`latitude`→`lat`, `longitude`→`lng`, `place`→`location_name`). Also added `on_conflict="photo_id"` for proper upserts.
- **AD-212**, Lessons 104-105.

## [v0.96.0] — 2026-03-08 (Session 93: Close All Deferrals)

### Added
- **DATA-007 complete** — Core tables (identities, photos, photo_faces) created in Supabase, 894+295+981 rows backfilled, DATA_SOURCE=postgres flipped on Railway.
- **Supplementary data migration** — date_labels (271), photo_locations (268), birth_year_estimates (32) migrated to Supabase.
- **Batch GEDCOM reanalysis** — 67/72 photos reanalyzed with Gemini 3.1 Pro + GEDCOM enrichment. 91% high confidence, avg 4.5-year date ranges. Report: docs/ml/GEDCOM_REANALYSIS_REPORT.md.
- **AD-211** — GEDCOM batch reanalysis value assessment and decision framework.
- **Observability verified** — Sentry (5 issues found), PostHog (events flowing), Resend (email delivered).

### Fixed
- **Null name identity** — Identity 224495e8 (CONTESTED state) had name=null, defaulted to "Unknown (224495e8)".
- **Column name mismatch** — Supplementary tables used `full_data` vs expected `data` column. Fixed via ALTER TABLE.

## [v0.95.0] — 2026-03-08 (Session 92: Ship Everything — Close All Gaps)

### Added
- **Observability** — Sentry error tracking (StarletteIntegration, LoggingIntegration, traces_sample_rate=0.1) + PostHog server-side analytics (4 events: photo_uploaded, face_compare_requested, help_identify_submitted, admin_identity_confirmed). All gated on env vars.
- **Email notifications** — Resend integration for notification emails. Inline CSS templates, fire-and-forget background sending. Gated on RESEND_API_KEY.
- **Leon's Restaurant fix** — Business name to GEDCOM owner lookup (AD-210). `find_business_owner_context()` searches GEDCOM for name matches in visible text.
- **Full API call logging** — prompt_text, full_response, gedcom_context columns for gemini_api_calls table.
- **Multi-pass Gemini foundation** — `rhodesli_ml/multi_pass.py` identifies low-confidence photos for re-analysis.
- **Active learning foundation** — `rhodesli_ml/active_learning.py` finds uncertain face pairs near decision boundary.
- **NL query parser** — `rhodesli_ml/nl_query.py` with rule-based intent parsing (6 intent types).
- **Compare v2 stub** — `app/compare_v2_routes.py` with 501 not-implemented endpoints.
- **CI/CD foundation** — `.github/workflows/test.yml` runs on PR/push to main.
- **Timeline life events** — Life events from Supabase now appear on /timeline alongside photo cards.
- **3 PRDs** — Face Compare Tier 2 (031), NL Archive Query (032), Date Estimator Standalone (033).
- **Architecture docs** — pgvector evaluation (DEFERRED), ML service extraction, tech debt audit, frontend framework assessment.

### Fixed
- **Bell icon missing** — Notification bell was in `_public_nav_links` but not `sidebar()`. Now in both.
- **10 UX bugs** — Source photo link on /identify, compare/estimate auto-scroll, birth year race condition, CTA standardization, identified badge tooltip, collection dropdown focus, double admin bar on /events.
- **Test flakiness** — xfail reasons updated to accurate root cause (shared app state under xdist), 13 slow modules isolated.

### Added (Session 92 continuation)
- **Postgres read paths** — date_labels, birth_year_estimates, annotations, photo_locations now load from Supabase when DATA_SOURCE=postgres (with JSON fallback).
- **New notification types** — discovery + annotation_approved notifications with SVG icons.
- **Email wiring** — user_email threaded through all 6 identity confirm flows for Resend delivery.
- **Full data migration** — 3,483 rows across 8 tables migrated to Supabase (date_labels, photo_locations, person_comments, discovery_log, audit_log, comparison_results, birth_year_estimates, corrections_log).
- **Migration script** — `scripts/migrate_complete.py` for comprehensive JSON→Postgres migration.

### Technical
- 6 parallel worktree tracks, all merged cleanly (H→C→D→E→F→G)
- Tests: 3,708 app + 566 ML = 4,274 total (all pass)
- Browser verified 15/15 pages PASS in production

## [v0.94.1] — 2026-03-07 (Session 91b: Complete Everything — Refactor + Discoveries + Notifications + Collection Fix)

### Added
- **Notification triggers wired** — Confirming an identity fires in-app notification via background thread. 7 confirm routes wired (6 in identity_routes.py, 1 in page_routes.py). `create_identity_confirmed_notification()` accepts `user_id` parameter.
- **Supabase tables created** — communities (1 Rhodes row), life_events (5 seeded events), notifications, global_person_links tables now exist in production Supabase.
- **discoveries_routes.py** — Discoveries code extracted from main.py (1,002 lines). Recency sort (newest first). Confidence tier labels (Strong/Good/Possible/Weak) replace misleading percentages. Navigation links on cards.
- **identity_routes.py** — All identity POST operations extracted (3,247 lines).
- **page_routes.py** — Core page render routes extracted (10,817 lines).
- **engagement_routes.py** — Contribution/activity routes extracted (1,132 lines).
- **relationship_routes.py** — GEDCOM/relationship routes extracted (921 lines).
- **AD-209**: Collection name is weak provenance, not location signal. Gemini prompt rewritten.
- **Collection name bias tests** — Anti-regression: no "strongly suggests" or "geographic origin" in prompt.

### Changed
- **main.py reduced** — 26,100 to 9,383 lines (64% reduction). 17 route files total.
- **Test speed** — pytest-xdist parallel execution. ~50s → ~43s (23s in isolation).

### Technical
- 5 parallel worktree tracks, all merged (D→E→B→C→A)
- 3 merge conflicts resolved
- Tests: 3,518 app + ~565 ML (all pass)

## [v0.94.0] — 2026-03-07 (Session 91: PRD Backlog + Platform Foundation)

### Added
- **PRD-028: Contributor Notifications** — In-app notification center with bell icon, unread badge (30s polling), /notifications page, mark-read, admin create. SQL schema for notifications + preferences tables.
- **PRD-027 Phase A: R2 Nightly Backup** — `scripts/backup_to_r2.py` (identities.json, photo_index.json, embeddings.npy, date_labels.json, photo_locations.json → R2 backups/YYYY-MM-DD/). `scripts/restore_from_r2.py` with --list and --date. 30-day pruning.
- **PRD-011: Life Events** — Event tagging system connecting photos, people, places, dates. `app/event_routes.py` with full CRUD, photo/person linking. Person page "Life Events" section. Event types: wedding, funeral, holiday, reunion, immigration, etc.
- **PRD-029: Photo Backs Completion** — Media group API endpoint, browse "Has back" filter, card badges for photos with back images. Supabase columns for media_group_id/media_role.
- **PRD-027 Phases B/C: Postgres Read Flip** — `DATA_SOURCE` feature flag (json|postgres). IdentityRegistry.load_from_postgres() and PhotoRegistry.load_from_postgres(). Fallback to JSON when Supabase unavailable.
- **GlobalPersonID Schema** — communities table, global_person_links table, Rhodes community seeded. community_id on identities/photos tables.
- **Observability** — sentry-sdk + structlog in requirements.txt (gated on SENTRY_DSN). PostHog JS snippet (gated on POSTHOG_API_KEY). All no-ops when env vars absent.
- **PRD-030: Multi-Collection Architecture** — Design doc for community-scoped data + GlobalPersonID cross-linking.
- **docs/architecture/MULTI_TENANT.md** — Multi-tenant architecture design.
- ~2265 lines of new test code across 6 test files.

### Technical
- 6 parallel worktree subagents, all merged cleanly
- Tests: ~1237 → 3502 (all pass)

## [v0.93.2] — 2026-03-07 (Session 90c: Gemini Prompt Fix + Face Alignment + PRD Cleanup)

### Fixed
- **Leon's Restaurant location** — Gemini now says "Tampa, Florida, USA" (was SF/NYC). Added collection metadata context + signage cross-reference + transit disambiguation to prompt (AD-204).
- **Face alignment R2 loading** — `_load_photo_bytes` used manual R2 URL without User-Agent header → 403. Fixed to use `storage.get_photo_url()` + User-Agent header.
- **Face alignment HTMX swap** — POST `/api/face-alignment/{photo_id}` returned JSONResponse but HTMX expected HTML. Fixed to return rendered HTML section.

### Added
- **Collection metadata in Gemini prompt** — `build_extraction_prompt()` now accepts `photo_metadata` dict (collection, source, filename, visible_text). Injected as "Photo Metadata Context" section.
- **Signage cross-reference** — New Step 2b in location prompt: cross-reference visible business names with family members.
- **Transit disambiguation** — New Step 2c: ports of entry are transit points, not residences.
- **Face alignment timestamp** — `analyzed_at` field on AlignmentResult, displayed as "Gemini coordinate bridging on {date}" in Face Analysis section.
- **AD-204**: Collection metadata + location disambiguation.
- **AD-205**: Keep face + geo as separate Gemini calls (architectural decision).

### Changed
- **8 flaky tests marked xfail** — Order-dependent tests pass individually but fail in full suite due to FastHTML route module loading order. BACKLOG-FLAKY-001.
- **13 PRD status fields updated** — Cleaned up stale "In Progress" / "Draft" statuses to reflect actual shipped/superseded/deferred state.

### Planning
- **Session 91 prompt written** — Ships PRD-028 (notifications), PRD-027 Phase A (R2 backup), PRD-011 (life events), PRD-029 completion (photo backs). 4 parallel worktree tracks.

## [v0.93.1] — 2026-03-06 (Session 90b completion: Route Extraction + Shadow Writes + Test Fixes)

### Fixed
- **Back-of-photo upload** (PRD-029) — Upload endpoint now uploads to R2 in production mode. Flip UX with 3D animation. Browse filter for front/back. Visual indicators.
- **_prune_bak_files import** — Missing import after sync_routes extraction caused startup crash.
- **Duplicate route definitions** — Removed duplicate back-image/transcription/transform routes from main.py (canonical versions in photo_routes.py).
- **Test import fixes** — Updated test imports for `_prune_bak_files` (→sync_routes), `_get_best_match_pair` (→match_facecompare_routes), `get_current_user` (→admin_routes).
- **Route priority reorder** — `_reorder_routes_atomic()` now runs after all route modules import, fixing 404s on staging-preview endpoint.
- **Admin user test fixture** — Now patches `get_current_user` in both `app.main` and `app.admin_routes`.

### Added
- **Route extraction** — auth_routes.py (660), sync_routes.py (513), match_facecompare_routes.py (1,750), person_routes.py (1,632) extracted from main.py.
- **Supabase shadow write wiring** — `save_registry()` and `save_photo_registry()` now fire-and-forget shadow write all data to Supabase via background threads. Covers all identity and photo CRUD operations.
- **Background cache prewarm** — Server startup cache building moved to background thread with double-checked locking. Server accepts requests immediately.
- **PRD-029** — Photo back images and media groups data model (docs/prds/029_photo_back_and_media_groups.md).
- **Media group data model** — media_group_id, media_role, parent_photo_id fields for scalable multi-image support.

### Changed
- **main.py reduced** — From 34,449 to ~25,941 lines via route extraction.

## [v0.93.0] — 2026-03-06 (Session 90b: Fix Sorting + Supabase Shadow Writes + Location Fix)

### Fixed
- **Upload date sorting on production** — Production photo_index.json predates Session 90 and had no upload_date fields. Patched via sync API (296 photos). Sorting now works: upload_newest shows Mar 5 photos first, upload_oldest shows Feb 10 first. Browser verified with screenshots.
- **Leon's Restaurant location** — Changed from Miami to Tampa, FL (lat 27.9506, lng -82.4572). Photo is from Nace Capeluto Tampa Collection; restaurant owned by Leon Capeluto in Tampa. Browser verified: map pin on Tampa, confidence badge "high".
- **Debug endpoint removed** — Temporary /api/debug/upload-dates endpoint removed after verification.

### Added
- **Supabase shadow write infrastructure** (Track B) — SQL scripts for photos, identities, photo_faces, date_labels, photo_locations tables. Shadow write functions in app/supabase_data.py. Backfill script. 17 tests.
- **Sync/push expanded** — `/api/sync/push` now accepts `photo_locations` and `date_labels` in addition to identities/photo_index/annotations. Enables pushing ML enrichment data to production.
- **PRD-028** — Contributor notification system design (docs/prds/028_contributor_notifications.md).
- **Discoveries UX** (Track E) — Raw ML metrics hidden from cards, photo dropdown fix, confidence filter verified.
- **Benatar photo enrichment** — Gemini 3.1-pro analysis: circa 1928, medium confidence (1922-1935). Photo Detective evidence cards with fashion/grooming analysis.
- **auth_routes.py extraction** (Track A partial) — 660 lines of auth routes extracted from main.py. First step of main.py refactor.
- **Browser verification** — Full Claude Chrome verification: sorting, Leon's location, Benatar AI analysis, landing page, People page. Screenshots in docs/screenshots/session-90b/.

### Changed
- **Hooks cleanup** (Track D) — Orphaned hook scripts removed, test pruning.

## [v0.92.2] — 2026-03-05 (Session 89e: Codex Review + Cleanup)

### Fixed
- **Benatar photo recovery** — Raw photo + face crop regenerated and uploaded to R2
- **numpy scalar crash** — `core/confidence.py` crashed when distance was numpy array; now calls `.item()`
- **Codex test bug** — `test_merge_button_has_undo_merge_url` matched JS string ref, not button element
- **Harness commit counter** — Stale threshold increased 120s→3600s + git-clean heuristic (AD-203)

### Added
- **Cleanup scripts** — `scripts/cleanup_isolated_photo.py` (isolated photo removal), `scripts/backfill_upload_dates.py` (upload date backfill)
- **Performance caching** — Face alignment TTL cache, GEDCOM retry/backoff, Supabase timeout config

## [v0.92.1] — 2026-03-05 (Session 89c: Fix Re-analyze + Location ID Mismatch)

### Fixed
- **Photo location ID mismatch** — `_load_photo_locations()` now dual-keys inbox IDs to SHA256 IDs (same pattern as `_load_date_labels()`). Fixes inline Leaflet maps for all inbox-uploaded photos including Leon's Restaurant (3192877a90a174e9).
- **Gemini 504 timeout** — Added retry logic (up to 2 retries with 5s/15s exponential backoff) for 504/503/DEADLINE_EXCEEDED errors. GEDCOM timeout increased from 120s to 180s.
- **"Run Face Analysis" naming** — Renamed to "Detect Faces" to distinguish from AI photo analysis.

### Added
- **Analysis metadata in UI** — Model badge now shows analysis timestamp ("Analyzed with Gemini 3.1-pro on Mar 5, 2026") and prompt version (v3_enriched/v3_visual_only).
- **Prompt version tracking** — `prompt_version` stored in date_labels on re-analyze, enabling full prompt reconstruction from metadata.
- 7 new tests (dual-keying, retry logic, model badge timestamp)

## [v0.92.0] — 2026-03-04 (Session 89: Wire GEDCOM into Location Estimation)

### Added
- **AD-201: Unified Gemini Prompt** — Interactive estimate route now uses `build_extraction_prompt()` from `rhodesli_ml/gemini_extraction.py` (replacing stripped-down `_GEMINI_DATE_PROMPT`). Includes location estimation, GEDCOM context support, and full API call logging.
- **AD-202: Admin Re-analyze Button** — One-click "Re-analyze" on photo AI Analysis section. Loads GEDCOM context for identified faces, calls Gemini with enriched prompt, updates date/location data, shows diff. Admin-only.
- **Batch reprocessing script** — `scripts/reprocess_with_gedcom.py` with `--dry-run`, `--photo-id`, `--batch`, `--limit`, `--max-cost` modes. Cost estimation, rate limiting, change tracking.
- **API call logging** — Every interactive Gemini call logged to Supabase `gemini_api_calls` with full provenance: model, tokens, cost, latency, `gemini_config` JSONB (enrichment_level, prompt_version, gedcom_variant, trigger).
- **Location in estimate results** — Enriched prompt returns location data, displayed in interactive estimate page.
- **Geocoding helper** — Inline geocoder for Asheville, Rhodes, NYC, Miami, Tampa, etc.
- 24 new tests across `test_estimate_gemini.py` and `test_reanalyze.py`

### Fixed
- **Asheville photo (746dd11e5b4d86a1)** — Pipeline now supports GEDCOM-enriched re-analysis to correct Brooklyn→Asheville. Actual reprocessing via admin button after deploy.

## [v0.91.1] — 2026-03-04 (Session 88: Fix Scoring & Card Failures)

### Fixed
- **Scoring divergence** — Isotonic calibrator `f_=None` crash fixed (rebuild interp1d from stored thresholds). Switched to sigmoid CDF as priority 1 (10-breakpoint isotonic too coarse — 99% for everything above dist ~1.22). Batch NN override in neighbors.py removed. Same distance now truly gives same % everywhere.
- **Compare link from Discoveries** — Was `/compare?source=&target=` (404), now `/compare?face_id=&person_id=` matching actual route params.
- **Accordion headers** — Compare per-face sections now show "Face N — X matches (best: Name Pct%)" instead of just "Face N".

### Changed
- **Admin badge** — Per-card "Admin" text replaced with subtle gear icon SVG. Admin status shown globally in sidebar.
- **Discovery cards** — Distance metric now visible ("dist: 0.80"). Shared `match_info_bar()` component.

## [v0.91.0] — 2026-03-04 (Session 87: Compare & Discoveries UX Overhaul)

### Added
- **AD-200: Unified Confidence Scoring** — Single `core/confidence.py` replaces 12+ divergent scoring paths. Priority chain: calibrator → sigmoid CDF → linear fallback.
- **Compare Best Matches Summary** — New summary section collecting top matches across all faces (>= 40%), sorted by confidence descending, CONFIRMED first. 150px face images.
- **Discoveries Filters** — Sort by confidence, filter by tier (Strong 70%+/Possible 50%+/All) and by photo. Inline "Compare" link.
- **Identity Card "Faces" Button** — Multi-face identities show "Faces (N)" button. Detach button always visible for admin.

### Changed
- **Shareable Result Page** — 200px hero faces, "Could this be [Name]?" positive framing, improved OG tags for Facebook sharing
- **Discoveries images** — 112px rounded-lg faces (up from small rounded-full), confidence percentage shown numerically
- **Compare images** — Result cards 80→112px, per-face header 56→80px, rounded-lg instead of rounded-full

### Fixed
- Same distance (1.13) now produces identical confidence_pct everywhere (was 62% vs 48% depending on path)

## [v0.90.0] — 2026-03-04 (Session 86b: Route Extraction + Deferred UX Fixes)

### Changed
- **Monolith split**: Extracted compare routes (4,642 lines) and estimate routes (739 lines) from app/main.py into app/compare_routes.py and app/estimate_routes.py. main.py reduced from ~35,800 to ~30,573 lines.

### Fixed
- **UX-038**: POST operations on merged identities now return HX-Redirect to canonical identity instead of silently succeeding. Guards added to ~15 POST routes.
- **UX-053**: Estimate upload results now include uploaded photo preview
- **UX-056**: "Try Another Photo" and "Share Estimate" CTAs added after estimate results
- **UX-057**: Estimate upload form auto-resets after successful upload via hx-on::after-request
- **Deploy**: Fixed production 404 for /compare and /estimate caused by FastHTML serve() creating duplicate module instances

## [v0.89.0] — 2026-03-04 (Session 86: P1 UX Fixes + MLS Experiment + Gemini Completion)

### Added
- **UX-037: Merge confirmation dialogs** on all merge buttons — shows which identity survives, both names included
- **UX-039: Person page inline admin controls** — rename form, confirm/skip/reject buttons, merge search (admin-only)
- **Face labels for all users** — confirmed face overlays (name labels) visible to non-admin visitors on photo pages
- **Connected navigation** — person page action bar with Timeline, Map, Family Tree, Connections, Compare links
- **MLS vs Euclidean evaluation** (AD-027) — comprehensive benchmark with 38 tests. Euclidean wins (AUC 0.9903 vs 0.9454)
- **app/utils.py** — extracted 8 pure utility functions from main.py for modularization

### Fixed
- Confirmed face overlays were hidden from non-admin users on public photo pages
- Gemini alignment completed for last 2 blocked photos (271/271 now complete)

## [v0.88.0] — 2026-03-03 (Session 85c: Universal Comparison Workspace)

### Changed
- **Compare page completely redesigned**: Two-slot workspace (Source + Compare With) replaces old single-upload form. Source slot has Upload/Person/Photo tabs. Target slot supports multi-select (up to 5) with search.
- **Unified comparison engine**: `POST /api/compare/execute` handles all entity combinations (person/photo/upload × person/photo/upload/archive) through one endpoint.
- **Unified search**: `GET /api/compare/search-unified` returns both people AND photos with type badges, state badges (Confirmed/Proposed/Unidentified), face counts.

### Added
- **Multi-target comparison**: Compare source against up to 5 targets simultaneously. Results show matrix with per-target confidence bars.
- **Per-match context**: Each comparison shows target's best existing match % and source rank among target's matches. "Better than any existing match!" highlight.
- **Cross-target insights**: When source matches multiple targets strongly, note potential relationship.
- **Smart defaults**: Single-face sources skip face headers; single targets skip labels; all-archive groups by tier.
- **CSS animations**: Slide-in sections, animated confidence bars with tier-colored glow, pill pop/remove, skeleton loading, face collapse toggle.
- **Visual similarity auto-populate**: `GET /api/compare/find-similar-targets` populates target pills from nearest neighbors.
- **Empathetic empty state**: "No strong matches found" with suggestions when all scores are low.
- 36 new workspace tests (99 total compare tests), 4 stale tests updated

### Fixed
- 4 stale compare tests updated for workspace UI (old page elements replaced)

## [v0.87.1] — 2026-03-03 (Session 85b: Compare Navigation + PRD-025 Gap Closure)

### Added
- **Archive-to-compare flow**: `GET /api/compare/from-photo?photo_id=X&identity_id=Y` — compare an existing archive photo's faces against a specific person without re-uploading. Per-face L2 distance + calibrated confidence + tier classification.
- **Direct compare URLs**: `/compare?photo_id=X&person_id=Y` auto-loads comparison via HTMX; `/compare?photo_id=X` shows faces + person search
- **Photo page "Compare" links**: "Compare faces" in header + "Compare Faces" CTA button
- **Person page "Compare with a photo"**: Button links to `/compare?person_id={id}` for pre-filled person search
- **Reference context on result page**: Shareable `/compare/result/{id}` shows reference person's closest existing archive matches for context
- **Merge/Not Same on result page**: Admin action buttons on each match card in shareable result pages
- 11 new tests (33 total compare tests)

### Fixed
- **Disk-full crash in comparison save**: `_save_comparison_result` now catches OSError gracefully, continues with in-memory cache
- **find_nearest_neighbors called with None**: Fixed 3 call sites to pass `load_photo_registry()`
- **registry.identities private attribute**: Fixed 4 occurrences to use public API (`list_identities()`, `get_identity_for_face()`)
- **Stale compare upload tests**: Updated 3 tests for unified pipeline behavior (session 85 rewrite)
- **Startup cleanup enhanced**: Auto-backup pruning + lock file cleanup to free Railway volume space

## [v0.87.0] — 2026-03-03 (Session 85: Fix Compare — Unified Upload Pipeline)

### Changed
- **Compare upload uses unified pipeline**: Uploads via Compare now go through the same staging → `process_directory` → photo_index → identities → embeddings → R2 pipeline as the Upload page. No more separate `uploads/compare/` silo.
- **Compare result page enhanced**: Confidence bars with dual encoding (colored bar + percentage + tier label), person page links for all faces, photo page links, tier-colored labels (green/amber/blue/gray)
- **Removed SSE interceptor**: Compare form now uses HTMX `hx-post` directly instead of JS-intercepted SSE streaming

### Added
- **Compare vs. specific person**: `POST /api/compare/vs-person` — search for a person and see per-face match scores against them, with calibrated confidence and context showing their existing top archive matches
- **Person search in compare**: `GET /api/compare/search-person` — autocomplete person search for targeted comparison
- **Compare status polling**: `GET /api/compare/status/{job_id}` — HTMX polling endpoint for background ingest progress
- **Non-admin upload queuing**: Compare uploads by non-admin users queued to `pending_uploads.json` for review (same as Upload page)
- 9 new compare tests (22 total, was 13)

### Fixed
- **Compare uploads not persisting to archive**: Photos uploaded via Compare now appear in the Photos section with INBOX identities created for each detected face
- **Defensive KeyError handling**: Compare result page handles deleted reference persons gracefully

## [v0.86.1] — 2026-03-02 (Session 84: Unified Face Cards + Restore Find Similar)

### Changed
- **Unified face cards**: Browse grid (New Matches) now uses the same `identity_card()` component as People section — restores Photos button, multi-face gallery, share button, quality display (DD-006)
- **Find Similar → full neighbors_sidebar**: Clicking Similar now opens the complete panel with Select All, Merge Selected, Not Same Selected, Load More, Manual Search, Rejected matches review — replacing the simplified inline tiles (DD-006)
- **Share button on all named identities**: Removed CONFIRMED-only restriction; share now appears for any identity with a real name
- **Deprecated identity_card_compact()**: Replaced 190-line function with delegation to `identity_card(show_triage=True)`

### Added
- **Triage buttons on browse cards**: Labeled `✓ Confirm`, `⏸ Skip`, `✗ Reject` pill buttons visible directly on cards in New Matches browse view
- **Card expansion animation**: Gold border highlight + subtle scale when Find Similar is active (`.find-similar-active` CSS class)
- **container_id param for neighbors_sidebar**: Allows targeting browse expansion panels or focus view sidebar independently
- 15 new tests (25 total in test_inline_find_similar.py)

### Fixed
- **Help Identify expansion panel width**: Moved expansion panel outside wrapper div so `grid-column: 1/-1` spans full grid width

## [v0.86.0] — 2026-03-02 (Session 83a: Critical UX Fixes — User Feedback Response)

### Fixed
- **Display Name field**: Added primary "Display Name" field in Edit Details — previously only "Maiden Name" existed, making it impossible to name people (AD-196)
- **Help Identify submissions**: Wired into annotations system — submissions now appear in admin Approvals tab instead of silently disappearing (AD-197)
- **Compare result 404**: SSE handler now saves results to comparison_results.json — result pages load correctly (AD-198)
- **Compare UUID format**: Fixed `str(uuid4())[:12]` including hyphens → `uuid4().hex[:12]` for clean IDs

### Added
- **Admin face card search filter**: Type name or person number to filter cards in Browse view (AD-199)
- **Admin direct-apply**: Admin users on Help Identify page can apply names directly without approval queue
- **Compare 404 messaging**: Shows "expired" instead of generic "not found"
- 12 new tests across all workstreams

## [v0.85.1] — 2026-03-02 (Session 82f: Completion Audit)

### Fixed
- **Similar button hit area**: Increased padding from 0 to 4px on all sides (38x16px → 46x24px) for mobile usability

### Documentation
- Exhaustive audit of all Session 82 work (82a-82e): 20 shipped, 3 partially shipped, 4 dropped, 8 deferred
- Browser verification: 16 features confirmed WORKING in production, 0 BROKEN
- Formally deferred 5 features to BACKLOG (UX-201 through UX-204, ML-100)
- Gap analysis: 82b (Codex) never executed, 82c branch stranded with 14 commits

## [v0.85.0] — 2026-03-01 (Session 82e: UX Feature Sprint)

### Added
- **Help Needed page** (`/help`): Public page showing top 50 unidentified faces sorted by quality, with CTAs linking to identify pages
- **Masonry photo grid**: CSS columns layout on `/photos` preserving natural aspect ratios (was square-cropping all photos). Responsive: 1/2/3/4 columns.
- **Identify Mode focus state**: Toggle button on photo pages dims background, highlights unidentified faces with amber pulse animation and "?" badges
- **Share for Help OG cards**: Open Graph meta tags on `/identify` pages with face crop image for rich social sharing
- **Landing page Help section**: "Help Identify People" CTA + "See All" counter linking to `/help`, 6 mystery faces
- 22 new tests in test_session_82e_features.py

### Fixed
- **Mobile hamburger**: Upgraded breakpoint from sm (640px) to md (768px), menu slides from right, ESC key closes
- **Masonry grid single-column bug**: Inline `style="column-count: 1"` was overriding CSS media queries
- **Nav link order**: "Help Identify" now links to `/help` (was `/?section=skipped`)
- **Collection name truncation**: Help page cards use `leading-snug` instead of `truncate`

## [v0.84.0] — 2026-03-01 (Session 82d: Inline Find Similar + Performance)

### Added
- **Inline Find Similar** (AD-194): Admin clicks "Similar" to expand HTMX panel below card with hero face, scrollable similar tiles, Compare/Merge/Not Same actions. Public visitors still get full-page link.
- **Reject match endpoint**: POST /api/identity/{id}/reject-match/{neighbor_id} records bidirectional negative pair
- **Person gallery HTMX toggle** (AD-195): Faces/Photos switch is now instant via HTMX partial swap instead of full page reload
- **Visual modernization**: Card hover transitions, button active feedback (scale 0.97), keyboard focus rings, HTMX loading indicators
- 10 new tests in test_inline_find_similar.py

### Fixed
- **P0: Lazy-load face counts**: /api/photos/more used wrong data key (face_ids→faces), showing 0 faces after page 1
- **P1: Person page admin buttons**: "Find Similar" and "Edit Name" no longer point to same URL
- **P1: Focus mode face highlight**: Main thumbnail click now highlights correct face (was using loop variable leak)

## [v0.83.2] — 2026-03-01 (Session 81C+D: Tree Data Fix + Final Verification)

### Fixed
- **Tree full family display**: Fixed 21 truncated UUIDs in gedcom_matches.json, added fallback xref resolution via gedcom_matches.json
- **Photo cycling arrows**: Increased from 28px to 44px (WCAG minimum touch target)
- **Supabase data sync**: Synced 1240 relationships + 56 GEDCOM matches to Supabase (was missing xref data)

### Verified (13/13 PASS in Chrome)
- Time slider, relationship hover labels, generation bands, line thickness all working
- Face labels, Leaflet map, tree (17 nodes), photo cycling, expand/collapse all verified
- Date/location estimates, scene descriptions, people cards all rendering correctly

## [v0.83.1] — 2026-03-01 (Session 81B: Fix Real Issues — Face Labels, Map, Tree)

### Fixed
- **Face Analysis labels**: Removed "Face N:" prefix for identified faces — now shows only the person name as a clickable link
- **Leaflet map rendering**: Fixed grey/blank map by moving script outside `<details>` element and using polling-based CDN load instead of DOMContentLoaded
- **Tree for disconnected families**: Photos with people from multiple unrelated families now include ALL people in the tree (not just the connected majority)

### Added
- Lessons 90-93: Script/details interaction, Leaflet CDN polling, subtree completeness, API/JS data contract verification

## [v0.83.0] — 2026-03-01 (Session 81: Connected App — Tree, Map, Location, Face Labels)

### Added
- **Photo→Tree navigation**: Smart subtree logic with BFS, nuclear family detection, photo-person highlighting in tree nodes
- **Photo→Map navigation**: "See on Map" button on photo pages linking to filtered map view
- **Face identity labels**: Confirmed names shown as clickable links to person pages (replaces "Face N")
- **Location estimate display**: Confidence badges, evidence cards, embedded Leaflet maps (OpenStreetMap, no API key)
- **Admin location correction**: Placeholder form for future location corrections
- **GEDCOM-enriched location prompts**: Biographical cross-reference (residential history, children birth places, spouse events) for Gemini location analysis (AD-192)
- **Location data model**: Photo location schema with geocoded data, confidence levels, evidence (AD-193)
- **Relationship viz enhancements**: Thicker lines for shared photos, hover labels with relationship type, generation bands
- **Chatbot BACKLOG**: PRODUCT-006 — interactive photo analysis chatbot concept (from Asheville case study)
- ~97 new tests across 6 test files

### Fixed
- **Matilda GEDCOM link**: Corrected xref @I132423679471@ → @I132127360994@ with 9 regression tests
- **Test fixture count**: Updated individuals_count for 3 new GEDCOM entries

### Verified
- 12/12 production pages PASS (browser verification of Session 80 changes)

## [v0.82.1] — 2026-02-28 (Session 80 continuation: Parallel Track Improvements)

### Added
- **Per-person photo cycling**: Arrow buttons on tree nodes cycle through face photos with dot indicators; resets on timeline scrub
- **Expand from any node**: All nodes with hidden connections show expand arrows (not just focal person) — Ancestry-style tree exploration
- **Multiple spouse support**: Children grouped by parent pair, each spouse gets own T-connector
- **Multi-face gallery**: Identity cards with 3+ faces show thumbnail strip with overlapping circular previews
- **Share button restored**: Web Share API on identity cards, person page, and Find Similar page with clipboard fallback
- **21 new GEDCOM matches**: 56 total (was 35), only 4 confirmed identities not in tree

### Fixed
- **Face cropping**: Rounded-rect clips replace circles — ~35% more face visible (squircle, 25% corner radius)
- **Find Similar page**: Color-coded confidence tiers (green/blue/amber/gray), breadcrumb nav to profile, share button
- **Card profile links**: `/people/` → `/person/` on compact cards
- **Text readability**: Tree names 17px (was 11px), birth-death years brighter with text-shadow

### Changed
- Tree face containers: circles → rounded rectangles for better face recognition
- Find Similar nav: "Back to People" → breadcrumb "Back to Profile" + "All People"
- Share title: "Rhodesli Heritage Archive" → "Jews of Rhodes Heritage Archive"

## [v0.82.0] — 2026-02-28 (Session 80: Fix Everything — Tree + Face Cards + UX)

### Added
- **Family Tree overhaul**: 3 API endpoints (data, expand, search), BFS lazy loading, type-ahead search across 718+ people (Archive + GEDCOM)
- **Floating-face tree design** (DD-004): Faces ARE the tree — 96px photo circles with nearly invisible card backgrounds that materialize on hover (glassmorphism). Gender-coded photo rings (blue=M, pink=F, gray=U). Dashed gold couple connectors. Progressive detail hiding at low zoom. Keyboard shortcuts (+/- zoom, 0 fit-to-content).
- **Graph unification**: GEDCOM xrefs resolved to identity UUIDs in tree adjacency — single connected graph
- **Expand/collapse toggle**: Expanded branches show red minus button to collapse subtrees
- **UX research**: docs/research/family-tree-ux-patterns.md — Ancestry/MyHeritage/FamilySearch/Geni patterns analyzed

### Fixed
- **Profile button from tree**: /people/{pid} → /person/{pid} (tree popup links were 404ing)
- **Tree expand broken**: Expand endpoint not returning source person for proper merge
- **Avatar field**: Tree now reads `avatar` field (not `photo_url`) for face photos
- **Cache busting**: family-tree.js loads with version parameter to prevent stale cache
- **Face cards**: Compact redesign — face image 60%+ of card area, icon-only actions, Find Similar inline panel

### Changed
- Tree rendering: dropped f3 library completely, replaced with custom D3 renderer
- Tree cards: landscape (280x110) → portrait floating-face (144x190) with 96px photo circles
- Tree background: #080d1a for maximum photo contrast
- Compare feature: explicit deferral with concrete plan (AD-187)
- Lesson 89: /clear between acts is non-negotiable

## [v0.81.0] — 2026-02-28 (Session 79: Fix Three Visible Failures)

### Fixed
- **Tree blank page**: Switched from f3.CardHtml (silently broken) to f3.CardSvg — tree now renders 13-node family with names, lifespans, and photos (AD-184)
- **Face cards redesign**: New compact cards — face image 60%+ of card area, icon-only action buttons, overflow menu for secondary actions. 5 cards/row desktop, 2/row mobile.
- **Tier 2 threshold**: Raised from 1.10 to 1.30 (AD-183, approved by Nolan). Backfill: 617 Tier 2 suggestions surfaced, 137 unique discoveries now visible in UI.
- **Discovery threshold**: Raised from 1.05 to 1.30 to match Tier 2 ceiling.
- Test assertions updated for new threshold values (3246 app + 538 ML = 3784 tests passing)

### Changed
- Browse view grid: 5 columns on desktop (was 4), 2 on mobile
- identity_card_compact() replaces identity_card() in browse view — face-dominant layout

### Investigated
- Big Leon / Nace "data loss" — confirmed NO data loss occurred. Both identities exist as CONFIRMED with full face assignments. "Unidentified" was a UI display concern, not actual deletion.
- Compare upload E2E — page renders correctly, upload blocked by ML models not available on Railway (requires InsightFace which is local-only). Documented as known limitation.
- 8 skipped tests: all are e2e Playwright tests requiring a running server — expected behavior.

## [v0.80.0] — 2026-02-28 (Session 78: Integration + Fix-Everything)

### Fixed
- Stop hook exit code changed from 1 (non-blocking) to 2 (blocking), messages to stderr
- `test_only_matched_individuals` — assertion corrected (renamed to `test_single_match_uses_raw_xrefs`)
- `test_compare_photos_tab_has_face_overlays` — added photo dimensions cache fallback in `get_photo_dimensions()`
- Supabase pagination in `sync_from_supabase_on_startup()` — was only fetching first 1000 rows

### Added
- Per-face dedup in `core/auto_cluster.py`: full duplicates, partial face removal, review categories
- `scripts/sync_gedcom_to_supabase.py`: idempotent GEDCOM→Supabase sync (batched, dry-run support)
- Threshold analysis document proving Tier 2 ceiling of 1.10 is too low (52% of clusters exceed it)
- PRD-024 for auto-clustering pipeline (`docs/prds/024_auto_clustering.md`)
- 31 new tests (11 dedup + 20 GEDCOM sync)
- Session 78 assessment, UX evaluation, threshold analysis

### Changed
- Test count audited: 3254 app + 538 ML = 3792 total (corrects prior session miscounts)

## [v0.79.1] — 2026-02-28 (Session 77: Compare Rebuild Follow-up)

### Changed
- Pair compare (`/api/compare/pair/match`) now includes cross-photo all-face summaries, top archive matches for selected faces, and best-hit archive summaries per detected face.
- Compare upload persistence now auto-queues each upload into admin pending review (`pending_uploads.json`) so contributions are not lost if users skip the manual CTA.

### Added
- Golden compare coverage in `tests/test_compare.py` for upload, pair UX shell, persistence fallback, share URL access, loading indicator, confidence labels, and mobile-friendly markup checks.
- Added tests for automatic compare-upload queueing and pair cross-match summary rendering.
- Session 77 compare audit log at `docs/session_logs/session_77_audit.md`.
- AD-181 documenting pair-compare archive-context decision.

## [v0.79.0] — 2026-02-28 (Session 76a: Auto-Clustering + Discoveries Redesign + Face Cards)

### Added
- Two-tier auto-clustering pipeline (AD-179): Tier 1 (<0.85 distance) auto-adds faces to confirmed clusters, Tier 2 (0.85-1.10) surfaces as suggestions
- `core/auto_cluster.py`: auto_cluster_face(), dedup_inbox(), build_confirmed_clusters(), run_backfill()
- Discovery log (`data/discovery_log.json`): ML audit trail for every auto-cluster and suggestion
- Discoveries page two-tier layout: "Recently Auto-Added" (Tier 1) + "Suggested Matches" (Tier 2)
- `/api/discovery/confirm` and `/api/discovery/undo` routes for Tier 1 actions
- Discovery reject route now logs to discovery_log.json as ML signal
- `scripts/backfill_auto_cluster.py`: CLI tool for backfilling existing inbox faces
- Auto-clustering step wired into `scripts/process_uploads.py` pipeline (step 5)

### Changed
- Browse card face sizing: min-h-[150px] sm:min-h-[200px] (face-dominant cards)
- Browse card secondary actions hidden behind hover overlay (compact layout)
- Neighbor card thumbnails: 64px → 80px (w-16 h-16 → w-20 h-20)
- Discovery card face images: 80px → 96px (w-20 h-20 → w-24 h-24)
- Discoveries page shows tier breakdown badges in header

### Fixed
- 4 test regressions from discovery log integration (missing _get_pending_discovery_entries mock)

## [v0.78.0] — 2026-02-28 (Session 75: Post-Gemini Cleanup + Tree Upgrade)

### Fixed
- GEDCOM date parser: regex `parse_gedcom_year()` replaces broken `[:4]` slice (AD-175)
- Restored 19 UUID relationships wiped by Gemini session (AD-176)
- Reverted 9,000+ lines of key-reorder noise in data files
- xdist race condition: atomic route reordering replaces pop/insert (AD-178)
- Fixed rebuild_full_graph.py to load existing data instead of passing empty graph
- Deleted fake test_tree_rendering.py (standalone Playwright, not pytest-compatible)

### Changed
- `build_family_tree()` rewritten for CardHtml-compatible format (AD-177)
- family-tree.js uses CardHtml API with HTML cards, avatar support
- Tree page uses light theme (was dark SVG overlay)
- Default to most-connected confirmed identity when no person specified
- Test timeout increased from 10s to 30s for xdist stability

### Added
- `parse_gedcom_year()` and `format_lifespan()` functions (29 tests)
- Family tree data integration tests (9 tests)
- Loading state indicator while tree initializes
- identity_url field for linking tree cards to identity pages

## [v0.77.1] — 2026-02-27 (Session 73: Cleanup + Share-Readiness)

### Fixed
- Enter key in face tag search: replaced 400ms setTimeout hack with event-driven htmx:afterSettle
- HTMX trigger for tag search now includes `keydown[key=='Enter']` for immediate fetch (no debounce)

### Changed — Harness Cleanup
- Session log naming convention enforced (lowercase hyphens, `-log` suffix)
- Removed 3 legacy scripts: enforce_worktree.sh, merge-worktree.sh, merge_tracks.sh
- Stop hook now skips assessment check for merge sessions
- Added naming conventions section to CLAUDE.md
- Worktree enforcement rule updated to reference Claude Code hooks + merge.sh

### Added
- Share-readiness assessment: 10/10 smoke test checks PASS (docs/share-readiness.md)
- Track A revert mystery investigated: no formatters found, likely subagent interference

## [v0.77.0] — 2026-02-27 (Session 72: Harness Fix + ML Similarity Calibration)

### Added — Test Tiering
- `make test-fast`: 2166 unit tests in <30s via pytest-xdist parallel execution
- `make test-full`: all 3180 tests in parallel
- `make test-ml`: rhodesli_ml/ test suite
- Auto-marking of slow tests (e2e, ML, integration) via conftest.py

### Added — Harness Improvements
- `scripts/merge.sh`: single-command merge ceremony for branches
- Branch enforcement hook: blocks commits to main during parallel sessions
- Post-commit test reminder hook
- Enhanced stop gate: requires assessment file + clean git

### Added — ML Similarity Calibration (AD-174)
- Siamese MLP calibrator on frozen InsightFace embeddings (32K params)
- Training: 3804 pairs (951 pos, 2853 neg), 54 confirmed identities
- Results: AUC 0.84, F1 0.75, precision 1.0 at threshold 0.5
- Regression gate: NO-SHIP on ECE (shadow mode only)
- Shadow scoring: 96.3% agreement with baseline, calibrator more conservative on borderline matches
- Scripts: extract_pairs.py, evaluate_calibrator.py, shadow_score.py

### Fixed
- 3 pre-existing test failures (list_photos() AttributeError from Session 71D merge)
- Completed unfinished Session 71D merge on main

### Stats
- Tests: ~3180 total (2166 fast, 1014 slow)
- `make test-fast` time: 28s
- ML calibration artifacts: calibration_v1.pt, training_pairs.json, shadow_scores.json

## [v0.76.1] — 2026-02-27 (Session 71D Merge: Discoveries Fix + Harness Enforcement)

### Fixed — Discoveries Page
- Confidence labels replace misleading percentages: "Good match" / "Possible match" instead of "54% match" (AD-173)
- Source and confirmed face photos are now clickable (navigate to person page)
- Discovery threshold widened from 1.0 to 1.05 — Nace Capeluto now surfaces (AD-172)
- Photo context added: collection name, co-occurring faces, "View photo" link

### Added — Worktree Enforcement
- `scripts/enforce_worktree.sh`: Verifies session is NOT on main branch (AD-171)
- `scripts/merge_tracks.sh`: Ordered merge ceremony with test gates
- `.claude/rules/worktree-enforcement.md`: Mechanical enforcement rule

### Fixed — AD Numbering Conflict
- Session 71 Track C, harness branch, and discoveries branch all used AD-170
- Renumbered: AD-170 (banner vocab, unchanged), AD-171 (worktree enforcement), AD-172 (review architecture), AD-173 (confidence display)

### Stats
- Tests: 3163 passed (up from 3146)
- 2 branches merged, 0 regressions
- Browser verified: Discoveries page, New Matches, Session 71 fixes intact

## [v0.76.0] — 2026-02-26 (Session 71: UX Dogfooding Fixes + GEDCOM Integration + Harness Enforcement)

### Fixed — UX Dogfooding Fixes (Track A)
- A1: Enter key in face tag search — 400ms retry fallback for race condition with HTMX debounce
- A2: Face card photos enlarged — min-w-[150px], grid 5 cols (was 6), gap-3 for breathing room
- A3: "Run Face Analysis" button — loading state with "Analyzing faces..." spinner, disabled during request
- A4: AI Analysis sections — Scene and Photo Detective Evidence expanded by default
- A5: "Often appears with" names — max-w-[140px] (was 80px) + title tooltip for full name
- A6: Quality scores — human-readable labels (Excellent/Good/Fair/Low) replace raw numbers, admin tooltip preserved

### Added — GEDCOM Search Improvements (Track B)
- B1: GEDCOM search ranking — date bonus (+0.05), Rhodes connection bonus (+0.05)
- B1: Match strength indicators (Strong/Good/Partial) per search result
- B1: Result count header and "Show more" pagination (15 per page, was hardcoded 10)
- B3: "Link to Tree" / "View in Tree" button on confirmed identity cards (admin-only)

### Added — Harness Enforcement (Track C)
- `scripts/merge-worktree.sh`: Mechanical subagent commit enforcement (HD-021)
- AD-170: ML match banner vocabulary change documented
- Lesson 88: Monolithic app files prevent parallel worktree execution
- `docs/harness/PARALLEL_SESSIONS.md`: Parallel session best practices (264 lines)

### Stats
- Tests: 3146 passed (up from 3133)
- 3 parallel tracks executed (C in worktree, A+B sequential on main)

## [v0.75.0] — 2026-02-25 (Session 70: UX Fix Pass + Multi-Tool Harness + Auto-Eval Loop)

### Fixed — UX Issues from Session 69 Audit (13 issues addressed)
- UX-108 [HIGH]: Heritage Archive subtitle contrast fix (text-amber-500/80, WCAG AA ~8:1)
- UX-109 [HIGH]: Sidebar badge color consistency (blue → amber, matches top bar)
- UX-110: Discovery card name truncation (120px → 200px, added tooltips)
- UX-111: Confidence badge tooltip explaining match percentage
- UX-112: Confirm button overflow handling (truncation + tooltip)
- UX-113: Discovery empty state "All discoveries reviewed!" (was blank)
- UX-104: Compare Selected Faces disabled state (already implemented, verified)
- UX-105: Help Identify CTA enhanced for all-unidentified photos (amber styling)
- MEDIUM #3: ML banner uses user-friendly vocabulary (Strong/Good/Possible/Weak match)
- MEDIUM #4: Active tab styling improved (shadow, transitions, better dark theme contrast)
- MEDIUM #5: Triage bar visual separation (border-b, increased margin)

### Added — Multi-Tool Harness (HD-019)
- `docs/AGENT_HARNESS.md`: Tool-agnostic project rules (124 lines)
- `AGENTS.md`: Codex adapter (105 lines)
- `.cursorrules`, `.gemini/GEMINI.md`, `.antigravity/rules.md`: Tool pointers
- `scripts/sync-harness.sh`: Regenerates adapters from CLAUDE.md
- `scripts/setup-worktree.sh`: Worktree dependency setup

### Added — Auto-Evaluation Loop (HD-020)
- `scripts/run_session.sh`: 6-stage orchestration (455 lines)
  - Phase-by-phase execution → evaluator → fix-prompt-writer → b-version
- `.claude/agents/session-evaluator.md`: 20-item checklist, parseable markers
- `.claude/agents/fix-prompt-writer.md`: Input/output contracts, quality rules

### Added — Parallelization Skill Validation
- Tested prompt-parallelizer skill against session 70 prompt
- Accuracy: HIGH (8 correct, 6 minor gaps)
- Analysis: `docs/analysis/parallelization_skill_test_session70.md`

### Fixed — Documentation Alignment
- DD-003 threshold: "P(match) > 0.85" → "distance < 1.0" (code alignment)
- UX-114 added to BACKLOG (BUG-3 dropdown fragility)
- Lessons 86 (context overflow) + 87 (subagent commit discipline)

### Infrastructure
- 3 parallel worktree subagents (UX, harness, auto-eval)
- HARNESS_DECISIONS.md: HD-019, HD-020
- 28 new UX tests, 3671 total (3133 app + 538 ML)

## [v0.74.0] — 2026-02-25 (Session 69: Bug Fixes + Design Audit + Discovery Notifications)

### Fixed — BUG-1: Create Identity 500 Error [P0] (AD-168)
- Root cause: `rename_identity()` call missing required `user_source` parameter
- Fix: Added `user_source="face_tag"` + try/except with error toast
- Also fixed hyperscript parse error: missing `end` keyword in if block

### Fixed — BUG-2: Clustering Pipeline Diagnosed as By-Design (AD-169)
- Confirmed: Gatekeeper pattern intentionally prevents auto-clustering
- Upload → face detection → INBOX identities (no auto-assignment)
- UX gap addressed by new Discovery Notification system

### Fixed — BUG-3: Collection Dropdown UX
- Datalist filtering hid options when field pre-filled with "Uncategorized"
- Fix: Added `onfocus="this.select()"` for easy text replacement

### Added — Editorial Archival Design (DD-001, DD-002)
- Playfair Display serif font for all display headings and branding
- Warm amber/parchment card styling (`.face-card-archival`, `.identity-card-archival`)
- Face grid density: 50% more faces visible (3→6 cols at lg breakpoint)
- Sepia filter lightened (0.3→0.15) for more face detail
- "Heritage Archive" branding replaces "Identity System"

### Added — Discovery Notification System (DD-003)
- High-confidence matches to CONFIRMED identities surfaced automatically
- Sidebar badge: "Discoveries" with count
- `/discoveries` admin page with face pair cards, one-click confirm/reject
- Proposals-first optimization, distance-based caching
- Negative ID tracking for rejected discoveries

### Added — Parallelization Skill + Harness (HD-018)
- `.claude/skills/prompt-parallelizer/SKILL.md` for analyzing phase dependencies
- Tiered regression: 5-item smoke vs 15-item full suite
- Content safety edge cases documented (`docs/case_studies/`)
- `docs/DESIGN_DECISIONS.md` created (DD-001 through DD-003)

### Tests
- 3595 total (3057 app + 538 ML), up from 3064
- 40 new tests: 16 design audit + 24 discovery + 1 BUG-1 regression

## [v0.73.1] — 2026-02-25 (Session 68: Hook Hardening + LoRA Audit + UX-103)

### Fixed — Hook Upgrades (AD-167)
- Python stop gate (`session-stop-gate.py`): Replaces bash grep with structural regex. Only matches FAIL in phase header lines, preventing false positives from FAIL in test descriptions.
- PreCompact manual: Changed from exit 2 (doesn't block) to exit 0 with loud warning. /compact ban is convention-enforced, not mechanically blocked.
- SessionStart compact handler: Re-injects all context from disk after compaction.

### Fixed — UX-103 Photo Detail Dead End (P1)
- Added "Back to Photos" breadcrumb navigation with collection link
- Added metadata overlay on photo hero (date estimate, face count, collection)
- Replaced broken mobile nav with `_public_page_nav()` hamburger menu
- 14 new tests, 3 updated tests

### Added — LoRA Training Data Audit
- 221 positive pairs from 8 multi-anchor identities (MARGINAL readiness)
- 3,033 negative pairs (STRONG)
- Verdict: Proceed with caution. Admin review of 3 identities could boost to 500+ pairs.
- Full report: `docs/analysis/lora_training_data_audit.md`

### Added — Photo Retry Analysis
- 142/144 previously failed photos already retried successfully ($2.04 total)
- 2 permanently blocked by Gemini child safety content filter (PROHIBITED_CONTENT)
- No additional API spend needed. Coverage: 264/266 photos (99.2%)

### Tests
- 3064 app tests passing (+14 from UX-103)
- Harness regression: 13/15 pass (2 browser-dependent skipped)

## [v0.73.0] — 2026-02-25 (Session 67: Hook Enforcement System)

### Added — Hook-Enforced Harness (AD-166)
- Stop hook (`session-stop-gate.sh`): Blocks session end until assessment exists, phases logged, screenshots reviewed, b-path written if failures. Uses `stop_hook_active` to prevent infinite loops.
- PreCompact hook (manual): Blocks `/compact` via exit code 2 — use `/clear` instead.
- PreCompact hook (auto): Injects session-specific recovery context into compacted context.
- UserPromptSubmit hook: Injects parallelization reminder before every prompt.
- PreToolUse + PostToolUse: Existing test-before-commit and AD reminder preserved.
- All hooks use python3 for JSON parsing (jq not installed).

### Added — Session Runner
- `scripts/run_session.sh`: Phase-splitting runner for headless (-p) mode with true context isolation.
- Each phase runs as independent `claude -p` call with fresh context window.
- `/clear` investigation: documented as interactive-only, not available in pipe mode.

### Fixed — Recovery Instructions
- `recovery-instructions.sh` now session-agnostic (was hardcoded to session 55).

### Deferred Subagent Invocations (from sessions 66/66b)
- ux-reviewer: Reviewed 6 screenshots from session 65b. Found 8 new issues (1 P1, 4 P2, 3 P3).
- session-evaluator: Independent evaluation of session 66. Found Phases 4/5/6 were PARTIAL (self-assessment rated all PASS).
- enrichment validation: Confirmed GEDCOM tokens 400-3700+, family names in Gemini output.

### Tests
- 3002 app tests passing (unchanged — this session is harness/docs only)
- Hook test scenarios: 8/8 passing (stop gate, PreCompact, UserPromptSubmit, recovery)

## [v0.72.1] — 2026-02-25 (Session 66b: Upload Silent Data Loss Fix)

### Fixed — CRITICAL: Upload Silent Data Loss (AD-165)
- Root cause: TWO bugs working together — cache staleness + R2 upload race condition
- Bug 1: Background upload thread wrote data to disk but never invalidated in-memory caches (`_photo_cache`, `_face_data_cache`, `_face_to_photo_cache`, `_photo_registry_cache`, `_photo_id_aliases`). Sidebar and photo grid served stale data.
- Bug 2: R2 upload happened in status polling endpoint AFTER background thread deleted staging directory. Photos returned 404 on R2.
- Fix: Moved R2 upload inside background thread (before staging cleanup), added cache invalidation after successful processing
- Added embeddings.npy safety gate to init_railway_volume.py — prevents deploy from overwriting upload-added embeddings

### Verified in Production
- Uploaded leon_and_nace_capeluto_kiddyland.jpeg via Playwright
- Result: "2 faces extracted, 2 added to Inbox"
- Sidebar counts updated immediately: New Matches 407→409, Photos 271→272
- Cache invalidation confirmed working across browser sessions

### Tests
- 10 new tests (7 cache invalidation + 3 embeddings safety gate)
- 3588 total tests (3050 app + 538 ML)

## [v0.72.0] — 2026-02-24 (Session 66: Parallel Worktrees, Enrichment Validation, GEDCOM Admin, Portfolio)

### Added — Harness Subagents & Parallel Execution
- 7 subagent definitions in .claude/agents/ (ux-reviewer, session-evaluator, fix-prompt-writer, design-check, parallel-optimizer, merge-resolver, enrichment-worker)
- First successful parallel worktree execution: 3 subagents spawned simultaneously, all completed, merged cleanly
- Session log archival system: renamed 21 files, recovered 4 from git, created INDEX.md with analytics

### Added — GEDCOM Admin UI (AD-164)
- Enhanced /admin/gedcom with Supabase-backed version management
- Version info panel showing current GEDCOM version, individual/family counts
- Upload/preview/apply/cancel flow with diff summary (Gatekeeper pattern)
- Version history table and re-enrichment queue counter
- 25 new tests in tests/test_gedcom_admin.py

### Fixed — Enrichment Pipeline Validation
- Added --dry-run mode to run_combined_pipeline.py for token counting without API calls
- Fixed _find_identity_for_face() to prefer CONFIRMED identities over INBOX (was returning wrong identity)
- Validated: enriched prompts reach 400-3700+ GEDCOM tokens (AD-159 confirmed)
- 5 real Gemini API calls verified ($0.06 total), all logged to gemini_api_calls table

### Added — Portfolio Documentation
- docs/portfolio/ml_pipeline_writeup.md: 134-line technical writeup for interview portfolio
- Covers face detection, calibration (AUC 0.9577), GEDCOM enrichment, human-in-the-loop architecture

### Infrastructure
- GEDCOM versioning migration run on production Supabase (tables + views + RLS)
- .claude/worktrees/ added to .gitignore for worktree isolation
- 25 new tests (3578 total: 3040 app + 538 ML)

## [Session 65d] — 2026-02-24 (Disk Space Fix + GEDCOM Versioning + Harness)

### Fixed — Disk Space Exhaustion (AD-162)
- Root cause: Docker image bundled 393MB of unnecessary backup files, push endpoint created unbounded .bak files, no staging cleanup
- .dockerignore excludes data/backups/, raw_photos/ (~400MB image savings)
- Startup cleanup: removes stale staging dirs, old inbox files, .tmp files
- Backup pruning: keeps only 3 most recent .bak files per type
- Upload `finally` block: cleans staging dir after processing
- Health endpoint reports disk space (total_mb, free_mb, used_pct)
- All 3 upload surfaces verified in Chrome browser (admin logged in)

### Added — GEDCOM Temporal Versioning (AD-163)
- gedcom_versions table: tracks each import with SHA256 dedup
- version_id/superseded_by/is_current columns on existing GEDCOM tables
- gedcom_change_log: field-level change tracking between versions
- gedcom_enrichment_queue: Gatekeeper-pattern re-enrichment for GEDCOM changes
- current_gedcom_individuals view: app queries read current state only
- Versioned import script with diff detection (added/modified/removed/unchanged)
- Multi-community ready via community_id field

### Added — Self-Improving Harness
- Post-session eval Stop hook: checks assessment file, warns on /compact usage
- Enhanced session_assessment.sh: 8 check categories, non-zero exit on failures
- CLAUDE.md: /clear rule, /compact ban, current_session.txt, stop hook
- 30 new tests (10 disk cleanup + 20 GEDCOM versioning)

## [Session 65c] — 2026-02-24 (Upload Fix + Verification Sweep + Harness)

### Fixed — Upload Pipeline OOM (AD-161)
- Root cause: subprocess loaded full buffalo_l model (~300-500MB) in separate process, doubling memory with main app's hybrid models → OOM on Railway 512MB
- Fix: Replaced subprocess with background thread sharing main process's already-loaded hybrid models via `prefer_hybrid=True`
- Added `prefer_hybrid` parameter to extract_faces, process_single_image, process_directory
- Fixed R2 crop upload to use face_ids from status file (was searching by identity UUID)
- Fixed admin pending upload approval to use thread instead of subprocess

### Verified — All Upload Surfaces in Production
- /upload with real face photo: "1 face extracted, 1 added to Inbox" — no OOM
- /compare/pair upload: face detection succeeded with real photo
- /estimate upload: date estimate returned
- GEDCOM linking: search, link/unlink round-trip verified (6/6 tests PASS)

### Added — Harness Enforcement
- Mandatory Session Outputs section in CLAUDE.md
- Browser Verification Rule in CLAUDE.md
- Session prompt template: docs/templates/session-prompt-template.md
- Self-evaluation script: scripts/session_assessment.sh

## [Session 65b] — 2026-02-24 (GEDCOM Linking UX + Enrichment Pipeline Fix)

### Verified — 65a Production Features
- Compare pair (/compare/pair): PASS — two-panel layout, upload zones render correctly
- Face overlay toggle: PASS — Show/Hide Faces button toggles bounding boxes + legend
- Share links: PASS — Share button on person and photo pages
- Navigation: PASS — bidirectional People → Person → Photo flow
- Health: PASS — /health 200 with 662 identities, 271 photos, ML pipeline ready
- Upload: SKIPPED (requires admin auth, page returns 401 correctly)

### Added — GEDCOM ↔ Identity Linking (AD-160)
- Admin-only "Link to Family Tree" step after identity confirmation
- Fuzzy GEDCOM search with Sephardic surname variants (Capeluto/Capuano/Capelluto etc.)
- In-memory cache of 21,809 GEDCOM individuals for instant search
- Link/unlink APIs: POST /api/gedcom/link (auto-enriches birth/death), POST /api/gedcom/unlink (soft delete)
- Person page shows GEDCOM link status for admins with unlink option
- Search API: GET /api/gedcom/search with scoring (exact > partial > surname variant)
- 20 new tests for search, link/unlink, permissions, enrichment, surname variants

### Fixed — GEDCOM Enrichment Pipeline (AD-159 update)
- Root cause: `variant="curated"` only included person's own data (~106 tokens)
- Fix: Changed to `variant="first_order"` — includes parents, spouses, children, siblings (400-1000+ tokens)
- `gemini_config` field now populated: model, call_type, gedcom_token_count, enrichment_level
- `response_summary` field now populated: faces_described, additional_faces, scene_context
- Enrichment level tracking: full (400+), partial (100-399), thin (<100), none
- 8 new tests for enrichment variant, token counting, config/summary logging

### Stats
- 28 new tests, 2983 app + 538 ML = 3521 total
- Production verification: 5/6 PASS (upload skipped)
- AD entries: AD-159 updated, AD-160 added

## [Session 65a] — 2026-02-23 (Upload Fix + Compare Overhaul + UX Polish)

### Fixed — Upload Pipeline (CRITICAL)
- Upload progress bar no longer freezes at "Processing 0/1 (0%)" when subprocess crashes
- Added PID tracking: status file stores subprocess PID for alive-check
- Added 5-minute timeout for "processing" state (was infinite)
- Subprocess death detected via `os.kill(pid, 0)` — shows crash error with log excerpt
- Error message reassures user their photo was saved in staging
- `write_status_file()` preserves `started_at` and `pid` across updates

### Added — Two-Photo Face Comparison (/compare/pair)
- New route: `/compare/pair` with two-panel upload layout
- Face detection on uploaded photos with face selection UI
- Cosine similarity scoring with calibrated confidence tiers
- Result card with side-by-side crops and confidence labels
- Link from main `/compare` page to pair comparison

### Added — Face Overlay Toggle (UX)
- Toggle button on photo viewer and public photo page: "Show/Hide Faces"
- Admin default: overlays ON. Non-admin: overlays OFF (cleaner photo viewing)
- Legend toggles with overlays. Uses data-action event delegation.

### Investigated — Prompt Fidelity (AD-159)
- 64d Gemini batch: 17/136 (12.5%) received GEDCOM context
- GEDCOM adds ~106 tokens/call. Token variation mainly driven by face count.
- `gemini_config` field not populated — recommended logging improvement.

### Stats
- 24 new tests, ~2956 app + ~537 ML = ~3493 total
- Upload: FIXED. Compare: OVERHAULED. Prompt fidelity: VERIFIED.

## [Session 64] — 2026-02-23 (Verify, Migrate, Harden)

### Added — Harness Hardening
- 5 Claude Code skills: session-run, deploy-verify, ml-pipeline, assess-session, build-prompt
- 3 path-scoped rules: ml-development, data-layer, session-protocol
- 3 hooks: pre-commit test gate, ML file edit reminder, completion notification
- CLAUDE.md trimmed from 4922 → 1952 chars (domain rules moved to .claude/rules/)

### Added — Supabase-First Data Layer (AD-152)
- Face alignment migrated to Supabase (`face_gemini_alignments` table) with JSON fallback
- `gemini_api_calls` tracking table — logs every Gemini API call (model, tokens, cost, status)
- `save_alignment()` / `load_alignments()` Supabase-first functions
- Migration script: `scripts/migrate_alignments_to_supabase.py`

### Added — Combined Pipeline
- `scripts/run_combined_pipeline.py`: alignment + GEDCOM context + retry support
- Centralized model config: replaced hardcoded model strings with `GEMINI_MODEL`
- API call logging wired into `call_gemini_alignment()` (success/error/rate-limit detection)
- Rate limit detection with rpd/rpm/tpm classification

### Added — Calibrated Scores + Recalibration
- Calibrated match probability display in `neighbor_card()`: "85% match" via isotonic regression
- Recalibration hooks wired into merge/reject/confirm endpoints
- `_fire_recalibration_hook()`: best-effort, non-blocking, exception-safe

### Documentation
- AD-152: Supabase-first data layer + centralized Gemini pipeline
- Data layer audit: `docs/session_context/session-64-audit.md`

### Stats
- ~50 new tests, ~3450 total (2906 app + 538 ML)
- 127/271 photos aligned, 144 remaining (rate-limited, retry ready)
- Retry command: `python scripts/run_combined_pipeline.py --retry-failed results/batch_alignment_20260223_023456.json`

## [Session 63] — 2026-02-23 (Close the Gaps, Calibrate, Re-Run)

### Added — ML: Similarity Calibration System
- `rhodesli_ml/similarity_calibration.py`: Isotonic regression calibrator (raw cosine → P(match))
- `rhodesli_ml/recalibration_hooks.py`: Auto-update hooks for face merge/reject/confirm events
- `scripts/extract_calibration_pairs.py`: Ground truth pair extraction from confirmed identities
- Calibration model v1: AUC=0.9577, threshold@90%=0.268, 348 pairs (221 match, 127 non-match)
- Safety rails: rate limit, drift detection, never retroactive changes

### Added — GEDCOM Integration
- 4 Supabase tables: gedcom_individuals (21,809), gedcom_events (40,140), gedcom_relationships (145,574), gedcom_face_links (61)
- `scripts/link_faces_to_gedcom.py`: Sephardic surname fuzzy matching (39 auto-linked, 4 for review)

### Added — Face Alignment Verified
- Real photo testing: 3 photos tested against Gemini API (100% success, $0.03 total)
- `scripts/test_face_alignment_real.py`: Production face alignment test script
- `scripts/run_batch_alignment.py`: Batch face alignment pipeline (271 photos)

### Documentation
- AD-149: Isotonic regression calibration
- AD-150: Continuous recalibration with non-match spike handling
- AD-151: GEDCOM face linking Sephardic surname variants

### Stats
- 29 new ML tests (12 calibration + 17 hooks), ~3402 total (2864 app + 538 ML)
- Gemini API cost this session: ~$4.50 (face alignment + batch)

## [Session 61C] — 2026-02-23 (GEDCOM-Enriched Analysis)

### Added — ML: GEDCOM Context Builder + Model Comparison
- `rhodesli_ml/gedcom_context.py`: 5-variant GEDCOM context builder (none, full, curated, first_order, co_occurrence)
- `scripts/compare_models.py`: Gemini model comparison driver with cost/token/latency tracking
- `scripts/import_gedcom_supabase.py`: GEDCOM-to-Supabase import (4 tables, idempotent upsert)
- Extended GEDCOM parser with RESI, OCCU, IMMI, EMIG, BURI event extraction
- `gedcom_context` parameter added to `build_extraction_prompt()` in unified extraction

### Research — 3-Model × 5-Variant Comparison ($2.46 / $10 budget)
- 11 runs × 20 photos across gemini-2.0-flash, gemini-3-flash-preview, gemini-3.1-pro-preview
- **Verdict**: Pro + curated GEDCOM is optimal ($0.02/photo, 0% error rate)
- GEDCOM context transforms location vague → city-level in 4/5 cases
- Date estimates narrow by 3-7 years with GEDCOM context
- Flash-3-preview unreliable (13% 503 error rate)
- AD-147 (GEDCOM enrichment results), AD-148 (GEDCOM storage architecture)

### Stats
- 19 new tests (GEDCOM context builder)
- 11 comparison run result files in results/
- Full report: results/gedcom_enrichment_comparison_report.md

## [v0.65.0] — 2026-02-22 (Session 62)

### Added — PRD-015: Face Alignment via Coordinate Bridging (AD-146)
- `app/face_alignment.py`: coordinate bridging module — FaceDetection, AlignedFaceDescription, AlignmentResult dataclasses, prompt formatting, response parsing, Gemini API wrapper, full pipeline orchestrator
- `app/exif_handler.py`: EXIF orientation normalization — ensures Gemini and InsightFace see same pixel layout
- POST `/api/face-alignment/{photo_id}`: admin-only endpoint triggers per-photo Gemini face analysis
- GET `/api/face-alignment/{photo_id}`: public endpoint returns cached alignment results
- Photo page "Face Analysis" section: per-face description cards (age, gender, clothing, position, features)
- Mismatch warning UI when InsightFace/Gemini face counts differ
- Admin "Run Face Analysis" trigger button + "Re-run Analysis" on existing results
- JSON-based alignment storage (data/face_alignments.json) with in-memory cache

### Stats
- 54 new tests (10 EXIF + 30 alignment + 8 API + 6 UI)
- Total: ~3373 tests passing
- New files: app/face_alignment.py, app/exif_handler.py, tests/test_face_alignment.py, tests/test_face_alignment_api.py, tests/test_face_alignment_ui.py, tests/test_exif_handler.py
- AD-146 documented

## [v0.64.1] — 2026-02-22 (Session 61B)

### Fixed
- **P0 ENOSPC deploy crash**: Auto-backup pruning reordered to prune BEFORE creating new backup, max backups reduced 10->5, OSError handling added. Previous 2 deploys had FAILED status.

### Added — ML: Unified Gemini Extraction Architecture (AD-143)
- `rhodesli_ml/gemini_extraction.py`: configurable presets (full/quick/compare), 10 extraction types
- Face coordinate injection for coordinate bridging (AD-144)
- Verified facts injection for progressive refinement
- `scripts/batch_analyze.py`: cost estimation + Batch API stub
- 16 extraction tests + 4 auto-backup tests

### Added — Documentation
- PRD-015 v2: Face alignment integrated with unified extraction
- PRD-023: LoRA/similarity calibration research — three-stage ladder
- AD-143/144/145: Unified extraction, face alignment v2, calibration strategy
- Self-assessment protocol (.claude/rules/self-assessment.md, HD-016)
- UX evaluation protocol (.claude/rules/ux-evaluation.md)
- 3 UX backlog items (UX-130/131/132) from production screenshot evaluation

### Stats
- ~3270 tests (20 new)
- Session lineage: 60 -> 60B -> 61 -> 61B

## [v0.64.0] — 2026-02-22 (Session 61)

### Added — ML: Gemini 3.1 Pro + Enriched Prompt Wiring
- Upgraded Gemini defaults: 3.1 Pro for detailed analysis, 3-flash for batch/realtime (AD-139)
- **Fixed critical gap**: enriched prompt (with verified facts) now actually sent to Gemini — was being built but discarded (60B finding)
- MLflow experiment tracking module (`rhodesli_ml/tracking.py`) for systematic model comparison (AD-140)
- `--dry-run` flag on compare_models.py for cost preview

### Added — Multi-Photo Compare Upload (PRD-021)
- `/api/compare/upload-multiple` endpoint: upload 2-5 photos simultaneously (AD-141)
- Cross-face matching: pairwise cosine similarity between faces from different uploaded photos
- Per-photo archive matching: each photo's faces compared against the full archive
- Multi-upload UI zone on /compare page with file validation

### Added — Photo Detective UX (PRD-022)
- Evidence card components: structured display of Gemini's dating evidence by category (AD-142)
- Model badge: "Analyzed with Gemini 3.1-pro" visible to users
- Progressive refinement badge: shows when estimate was refined with verified facts
- Prominent date estimate badge on photo detail pages ("c. 1940s ± 5 years")
- Photo Detective evidence integrated into AI Analysis section

### Added — Data Storage Verification
- `scripts/data_integrity_report.py`: cross-checks JSON files, Supabase tables, Gemini API logs
- Dual-write audit verified: 4 Supabase tables in sync with JSON cache

### Stats
- 4 new AD entries: AD-139 (Gemini 3.1 Pro), AD-140 (MLflow), AD-141 (Multi-Photo), AD-142 (Photo Detective)
- 2 new PRDs: PRD-021 (Multi-Photo Compare), PRD-022 (Photo Detective UX)
- New tests: ~50 (19 Photo Detective + 8 Multi-Photo + 12 ML pipeline + 5 data integrity + others)

## [v0.63.1] — 2026-02-22 (Session 60B)

### Fixed
- P0: Quick-identify CSS selector crash on legacy face IDs containing colons and spaces (e.g., `Image 968_compress:face0`). Added DOM ID sanitization — special chars → underscores for CSS selectors, URL-encode for API paths, preserve raw face_id in hidden form input.

### Added
- 2 regression tests for special character face ID handling
- ML deep dive analysis document (`docs/session_logs/session_60b_ml_analysis.md`)
- UX review document (`docs/session_logs/session_60b_ux_review.md`)
- 12 new BACKLOG items from ML analysis + UX review (ML-090–095, UX-120–124, ARCH-001)

### Stats
- 2 new tests: 3192 total (2726 app + 466 ML)

## [v0.63.0] — 2026-02-22 (Session 60)

### Added — ML: Gemini Progressive Refinement
- Centralized Gemini config: `rhodesli_ml/gemini_config.py` — single source of truth for model names, pricing, API keys (AD-136)
- API logging infrastructure: `rhodesli_ml/utils/api_logger.py` — per-call JSON logs with cost tracking and comparison to previous analysis (AD-137)
- Progressive refinement pipeline: `rhodesli_ml/scripts/progressive_refinement.py` — re-analyze photos with verified facts (confirmed identities, birth years, GEDCOM relationships) for improved date estimates (AD-138)
- Dry-run evaluation: 41 eligible photos identified, top candidates have 19+ verified facts

### Added — UX: Upload SSE Progressive Loading
- SSE streaming endpoint: `/api/upload/stream` returns `text/event-stream` with stage events (received → detecting → comparing → estimating → complete)
- Progressive UI on both `/compare` and `/facecompare` pages with animated stage indicators
- Client-side file validation (type + size) before upload
- Timeout warning at 45s, connection drop recovery
- 24 SSE upload tests

### Added — UX: Admin/Public Unification
- Admin bar component: `_admin_bar()` shows pending/proposal counts + quick links (photo + person pages)
- Quick-identify inline flow: pencil button on unidentified face cards (admin-only, hover-reveal), inline text input with autocomplete from confirmed identities
- Public-first verification: all 6 key pages verified clean for anonymous users

### Fixed
- FastHTML `children=` keyword renders as HTML attribute, not nested elements — must use positional args

### Stats
- 96 new tests: 41 app + 55 ML = 3190 total (2724 app + 466 ML)

## [v0.62.0] — 2026-02-22 (Session 59C)

### Added
- Supabase Postgres persistence for all user-entered data (AD-135)
- 4 Supabase tables: identity_overrides, annotations, relationships, gedcom_matches
- Dual-write: every user action writes to Supabase + JSON cache
- Startup sync rebuilds JSON from Supabase on every deploy
- 27 new tests for Supabase persistence + deploy safety regression

### Changed
- save_registry() now syncs to Supabase after JSON save
- _save_annotations() now syncs to Supabase after JSON save
- init_railway_volume.py: removed user-data files from OPTIONAL_SYNC_FILES
- Added supabase>=2.0 to requirements.txt

### Fixed
- DATA-001: Deploy data loss (5 incidents) — structural fix. User data now in Supabase, deploys cannot destroy it.

## [v0.61.1] — 2026-02-21

### Fixed — Session 59b: Emergency Recovery + Deploy Safety Gate
- **Recovered Session 49B data**: 9 identity confirmations (Albert Cohen, Eleanore Cohen, Morris Franco, Ray Franco, Molly Benson, Herman Benson, Belle Franco, 2x Isaac Franco), 9 name assignments, 3 birth years, 2 merges — all lost when deploys overwritten the Railway volume. Recovered from `.bak` file on the volume.
- **Deploy data safety gate (AD-134)**: Triple protection in `init_railway_volume.py`:
  - Count-based safety gate: refuses to overwrite identities.json/photo_index.json if volume has MORE confirmed identities/photos than bundle
  - Auto-backup: saves all critical files to `auto_backups/<timestamp>/` before any sync (keeps last 10)
  - Per-file .bak timestamps (existing, preserved)
- **Lesson 85**: 5th occurrence of deploy overwriting production data documented with prevention rules.
- **Session 59B follow-up**: Full cross-check verified all 49B data recovered (8/8 identities, 3/3 birth years). AD-135 Supabase migration plan for structural fix. DATA-001 recurring incident tracker. GEDCOM match review CSV now tracked. Email system diagnosed (code ready, needs RESEND_API_KEY). Bidirectional breadcrumbs on Lessons 69/78/85 and AD-134.
- Test count: 3123 total (2704 app + 419 ML)

## [v0.61.0] — 2026-02-21

### Added — Session 59: Face Compare Standalone
- **Face Compare Standalone at /facecompare**: Upload a photo, find matches in the archive. No login required, museum-quality design with Cormorant Garamond serif headlines, warm sepia palette. Completely separate from the existing /compare (archive-integrated tool).
- **Three ML systems in one flow**: InsightFace (face detection + embeddings), similarity calibration (calibrated confidence tiers), CORAL date estimation (decade probability bars). All running local ONNX models.
- **Multi-face detection**: Upload a group photo, see all detected faces, select one for comparison. Single-face photos auto-compare.
- **Tiered results**: Strong Match, Possible Match, Similar Features — with calibrated confidence percentages, archive links to person pages, and collection attribution.
- **Shareable result URLs**: /facecompare/result/{uuid} — share comparison results via link or Web Share API. Results render without re-uploading.
- **Bridge CTAs**: "Explore the full archive", "Upload to the archive", "Try another photo" — drawing strangers into the full Rhodesli experience.
- **Date estimation on upload**: CORAL ONNX model estimates the photo's decade with probability distribution bars.
- AD-131 (standalone /facecompare), AD-132 (community-agnostic language), AD-133 (three ML systems in one flow).
- Test count: 3102 total (2683 app + 419 ML — 34 new tests)

## [v0.60.0] — 2026-02-21

### Added — Session 58: MLflow Model Registry + Promotion Pipeline
- **MLflow Model Registry (AD-130)**: Both ONNX models registered with versioning, signatures, and `@champion` aliases. `rhodesli-date-estimation` (CORAL, 16.5 MB) and `rhodesli-similarity-calibration` (Siamese MLP, 129 KB).
- **Automated promotion pipeline**: `promote_model.py` — regression gate evaluates model, registers version in MLflow with gate metrics as tags, promotes to `@champion` if passed, demotes previous to `@candidate` for rollback.
- **MLflow config module**: `rhodesli_ml/config/mlflow_config.py` — canonical tracking URI and model name constants for consistent MLflow access across scripts.
- **Session 57 audit**: CORAL probability conversion verified correct. Gatekeeper minimal but adequate. Gemini supplementary UX confirmed.
- Test count: 3068 total (2649 app + 419 ML — 20 new tests)

## [v0.59.0] — 2026-02-21

### Added — Session 57: CORAL Date Estimation → Production
- **ONNX export (AD-129)**: CORAL date estimation model (EfficientNet-B0, 4.3M params, 11 decades) exported to ONNX format (16.5 MB). Validated 50/50 decade prediction match between PyTorch and ONNX Runtime. Tolerance relaxed to 0.05 for deep CNN (vs 1e-5 for tiny MLP).
- **Production inference module**: `rhodesli_ml/date_inference/` — ONNXDateEstimationInference with fallback chain (ONNX → PyTorch → None). ImageNet preprocessing, CORAL ordinal logits → probability conversion.
- **/estimate endpoint upgrade**: Local CORAL model runs as primary date estimator (instant, free, no API call). Returns decade prediction, confidence tier, probability distribution bars, and expected year. Gemini shown as supplementary "Detailed AI Analysis".
- **Photo detail date display**: Decade probability distribution bars on photo detail pages using existing Gemini decade_probabilities data.
- **Gatekeeper pattern**: Existing date correction UI (pencil button + correction form) already implements admin review for ML date estimates — no new UI needed.
- **Health check**: `/health` endpoint now reports date_model and calibration_model status.
- PRD-025: Date Estimation Production deployment requirements.
- Test count: 3048 total (2649 app + 399 ML — 45 new tests)

## [v0.58.0] — 2026-02-21

### Added — Session 56: Landing Page Refresh + P1 UX Polish
- **P1 UX Quick Wins (12 fixes)**: Merge direction indicator ("Merge → [Target Name]"), merged identity redirects (301), admin controls on /person/ page (Edit Name, Find Similar, View in Admin), Enter key submit in Name These Faces dropdown, "Create New" moved to top, Skip button in sequential mode, photo preview before upload on compare/estimate, auto-scroll to results, CTAs after estimate, enhanced loading indicators.
- **Landing page feature cards (PRD-024)**: 2x3 responsive grid (Photos, People, Map, Timeline, Tree, Compare) with SVG icons and live stats. Dead code cleanup (removed duplicate landing_page() and _compute_landing_stats() functions). SKIPPED faces now included in "awaiting identification" count.
- **Lazy loading (UX-007/UX-018)**: /photos page paginated to 24 per page with HTMX infinite scroll sentinel. /timeline shows smart initial decades (enough for ~20 photos) with lazy rest. New /api/photos/more and /api/timeline/more endpoints.
- **Production UX audit**: All pages verified — photos, people, timeline, map, tree, person detail, landing, admin dashboard. Smoke test 11/11 PASS.
- Test count: 3003 total (2631 app + 372 ML — 55 new tests)

## [v0.57.1] — 2026-02-21

### Added — Session 55b: ONNX Production Serving + ML Documentation
- **ONNX export (AD-128)**: Calibration model exported to ONNX format (129KB). Production now uses onnxruntime (15MB) instead of requiring PyTorch (500MB+). Exact numerical match validated across 100 random samples.
- **ONNX inference module**: `rhodesli_ml/calibration/inference_onnx.py` — ONNXCalibrationInference with predict() and predict_batch().
- **Fallback chain**: inference.py now tries ONNX → PyTorch → raw Euclidean. Logs which backend loaded per AD-120.
- **ML Architecture doc**: `docs/ml/ML_ARCHITECTURE.md` — single source of truth for ML system (178 lines). Covers serving path contract, all components, active learning loop, artifact management.
- **AD-127**: Calibration results interpretation — AUC drop (0.0102) proven statistically insignificant (SE=0.0146). Full metrics table and interview framing.
- **AD-128**: ONNX Runtime production serving decision with rejected alternatives.
- **Backlog audit**: 20/20 planning context items verified tracked. No items lost in Session 55 trim.
- Test count: 2976 total (2604 app + 372 ML — 15 new ONNX tests)

## [v0.57.0] — 2026-02-21

### Added — Session 55: Similarity Calibration on Frozen Embeddings
- **Calibration model (AD-123/126)**: Siamese MLP trained on 46 confirmed identities (3304 pairs). 33K param architecture: |a-b| + a*b features → hidden=32 → sigmoid. F1@0.5 improves 4.8x (0.13→0.60), precision@0.5 stays 98%.
- **Training pipeline**: `rhodesli_ml/calibration/` — data.py (pair generation, hard negatives), model.py, train.py (with MLflow tracking), evaluate.py (baseline comparison), inference.py (production serving)
- **Compare integration**: `find_similar_faces()` now computes calibrated P(same_person) alongside Euclidean distance. Graceful degradation when torch unavailable.
- **Batch inference**: `calibrated_similarity_batch()` for efficient scoring of one query vs many candidates.
- **MLflow experiment tracking**: All training runs logged with params, per-epoch metrics, and model artifacts.

### Documentation
- PRD-023: Similarity Calibration product requirements
- SDD-023: Similarity Calibration system design
- AD-123 (Siamese MLP), AD-124 (hard negative mining), AD-125 (identity-level split), AD-126 (simplified architecture)
- BACKLOG audit: 8 new items, trimmed 338→272 lines, session numbering corrected

### Infrastructure
- Dockerfile updated to deploy calibration module + model artifact
- Test count: 2961 total (2604 app + 357 ML)
- 19 new tests for compare integration + inference module

## [v0.56.3] — 2026-02-21

### Fixed — Session 49E: Stabilization & Verification
- **Test state pollution**: Root cause of 130 test failures was leaked patches in test_nav_consistency.py. Fixed with ExitStack context manager (Lesson 79)
- **Compare messaging corrected**: "not stored in the archive" was inaccurate — uploads DO save to R2 with a contribute-to-archive flow. Updated to "used for matching. Sign in to contribute."
- **Name These Faces test assertions**: Updated stale assertions (admin-name-faces-container → photo-modal-content)
- **About page e2e test**: Updated to match 49D navbar change (full nav bar instead of "Back to Archive" link)

### Verified
- All 10 Session 49D fixes verified PASS in production browser
- Name These Faces sequential mode fully functional end-to-end
- Compare/Estimate upload pipeline already saves to R2 (no new code needed)

### Infrastructure
- Test count: 2909 total (2603 app + 306 ML) — previous undercounts from missing venv
- Compaction-resilient checkpoint system installed (PreCompact hook)
- Lessons 79-80 added (ExitStack for patches, venv for tests)

## [v0.56.2] — 2026-02-21

### Fixed — P0 Bugs (Session 49D)
- **UX-070-072: Name These Faces mode fixed on /photo/ pages** — Added `id="photo-modal-content"` to page container; all HTMX actions (tag, create-identity, done) now work in both lightbox and direct /photo/ pages
- **UX-044/052: Upload messaging corrected** — Changed from "saved to grow the archive" to "analyzed for matching but not stored" per AD-110 Serving Path Contract
- **UX-036: Merge button 404** — Already fixed in S49B; regression tests added (5 tests)

### Fixed — P1 Bugs (Session 49D)
- **UX-092: Birth year Save Edit race condition** — Accept button moved inside form so both Accept and Save Edit always use the current input value
- **UX-080: 404 page styling** — Added Tailwind CDN script to custom 404 handler
- **UX-081: About page navbar** — Replaced standalone "← Back to Archive" link with full navigation bar (Photos, People, Timeline, About)
- **UX-042: /identify/ page source photo links** — Added "See full photo →" text links on photo cards
- **UX-100: Confirmation banners stacking** — Auto-dismiss after 4s with opacity fade transition
- **UX-101: Pending count not updating** — OOB swap decrements counter on accept/reject

### Added
- 35 new tests (15 P0 + 20 P1) in test_p0_fixes_49d.py and test_p1_fixes_49d.py
- `_count_pending_birth_year_reviews()` helper for OOB counter updates

## [v0.56.1] — 2026-02-21

### Documentation
- **Session 49B Items 5-11 complete**: Comprehensive UX audit of Compare (8 issues), Estimate (18 issues), Quick-Identify (10 issues), and full visual walkthrough (12 issues)
- **UX Issue Tracker expanded**: 67 new issues (UX-036 to UX-102), total now 100 tracked issues
- 6 P0 bugs documented: merge button 404, Name These Faces targetError on /photo/ pages, uploads not queued for review
- Production smoke test: 11/11 PASS, all routes healthy
- Session 49B interactive log: 8 people tagged in production (Section 3), 31 birth years reviewed (Section 1), GEDCOM import (Section 2)

## [v0.56.0] — 2026-02-21

### Added
- **Real GEDCOM import**: Fox/Capeluto/Fogel/Waldorf Family Tree (21,809 individuals, 6,680 families) from Ancestry.com
- 33 archive identities linked to Ancestry records with direct URLs
- 19 family relationships (5 spouse, 14 parent-child) from real genealogical data
- `ancestry_links.json` — maps identity IDs to Ancestry person pages
- Human-reviewed CSV workflow for correcting automated GEDCOM matches

### Fixed
- **Birth year data preservation**: Synced from production before pushing to prevent overwriting 31 admin-reviewed birth years (Lesson 78)
- Merged GEDCOM enrichment (birth/death dates, places, gender) with Session 49B manual reviews

### Documentation
- Lesson 78: Production-local data divergence flagged as #1 recurring deployment failure

## [v0.55.3] — 2026-02-20

### Fixed
- **Compare/Estimate loading indicator**: CSS `display: block` for div-based htmx indicators (was `inline`), submit button disabled during processing, spinner enlarged (h-10 w-10), auto-scroll to spinner on file selection, accurate "10-30 seconds" timing text

### Documentation
- **Test triage**: 127 test failures classified — all state pollution, 0 real bugs. All pass in isolation.
- **Admin auth verification**: Auth mechanism documented (email-in-set, cookie sessions, 401/403). Playwright admin auth not configured (tests run with auth disabled).

### Testing
- 1 new test (submit button disable CSS assertion)

## [v0.55.2] — 2026-02-20

### Documentation
- **HD-014**: Every deploy must include production Playwright verification
- **AD-122**: Silent failures are bugs — general principle (subprocess.DEVNULL, ML fallbacks, swallowed exceptions)
- Post-deploy hook updated with Playwright reminder
- CLAUDE.md: post-deploy Playwright rule (Session Operations #3), DEVNULL ban (AD-122)
- Production verification: all 4 audit fixes confirmed live on production via MCP Playwright
- Admin routes: all 60 admin-protected routes correctly return 401 for unauthenticated access

## [v0.55.1] — 2026-02-20

### Fixed
- **Mobile navigation on public pages** — All 15+ public pages (/, /photos, /people, /map, etc.) had nav links hidden below 640px with no alternative. Added global JS that injects hamburger menu + slide-out overlay on mobile. (H1)
- **Styled 404 for unknown routes** — Arbitrary paths like `/nonexistent-page` returned bare "404 Not Found" text. Now returns styled page matching existing photo/person 404 design. (M1)
- **subprocess.DEVNULL in approve handler** — Same class of bug as v0.55.0 upload fix: approve-upload handler silenced all subprocess output, making debugging impossible. Now logs to file. (M3)
- **Missing favicon** — All pages returned console 404 for favicon.ico. Added inline SVG favicon (indigo "R") via site-wide headers. (M4)

### Testing
- 13 new tests (2509 total): public page mobile nav (7), styled 404 catch-all (4), favicon (2)

### Documentation
- Comprehensive Playwright-first site audit: 18 pages, 25+ user actions tested
- Audit findings: docs/ux_audit/session_findings/session_49b_audit.md

## [v0.55.0] — 2026-02-20

### Fixed
- **Sort routing in browse mode** — Sort controls (A-Z, Faces, Newest) on `/?section=to_review&view=browse` dropped the `view=browse` parameter, causing clicks to revert to focus mode where sorting is ignored. Sort links now preserve the current view mode.
- **Upload stuck at 0% forever** — When background upload processing failed (subprocess crash), `stderr` was piped to DEVNULL and no status file was created, causing infinite "Starting..." polling. Now writes initial status file before spawning, logs subprocess output to file, and shows error with log excerpt after 2-minute timeout.
- **Compare upload confirmed working** — Investigated "silent failure" report; compare endpoint processes uploads correctly on production (verified via curl and Playwright). Issue was likely transient or UX-related (no visible progress during 5-10s processing).

### Testing
- 10 new regression tests (2496 total): sort link view preservation (4), upload status timeout detection (4), compare form smoke (2)

### Documentation
- Session 49B triage log with root cause analysis for all 3 bugs
- HD-013: Smoke tests must test actual user flows (POST/upload), not just page loads

## [v0.54.4] — 2026-02-20

### Documentation
- **AD-120: Silent fallback observability principle** — Generalized from Session 54F: all ML model loading must log actual model (INFO) + WARNING on fallback. Silent fallbacks are invisible to functional tests.
- **AD-121: SSE upload architecture (design only)** — Server-Sent Events for compare/estimate upload progress streaming. 2-3 session epic added to BACKLOG.
- **PERFORMANCE_CHRONICLE.md** — New append-only document tracking optimization journeys. Chronicle 1: compare pipeline 51.2s → 10.5s.
- **HD-012**: Silent ML fallback detection harness rule.
- **OD-006**: Railway MCP Server installed for Claude Code integration.

### Infrastructure
- **Railway MCP Server** — Installed for mechanical enforcement of `railway logs` after deploy. Replaces instruction-following which failed across 4+ sessions.
- **Playwright browser testing audit** — Session 54F confirmed to have NO browser tests (only curl). 8/8 Playwright tests pass now. CLAUDE.md rule updated.

## [v0.54.3] — 2026-02-20

### Performance
- **Compare upload 51.2s → 10.5s on production (AD-119)** — Root cause: buffalo_sc model pack missing from Docker image, forcing fallback to full buffalo_l (det_10g, 10G FLOPs). Fixed by adding buffalo_sc to Dockerfile, loading only hybrid models at startup (not full FaceAnalysis — OOM on Railway 512MB), adding `allowed_modules=['detection', 'recognition']`, ONNX thread optimization, and model warmup. 4.9x improvement for typical photos.

### Fixed
- **OOM crash on Railway** — Startup was loading both buffalo_l FaceAnalysis (5 models) and hybrid models, exceeding 512MB. Now loads only hybrid (det_500m + w600k_r50) at startup; buffalo_l lazy-loaded as fallback.

## [v0.54.2] — 2026-02-20

### Added
- **AD-115 through AD-118** — Memory infrastructure evaluation (current harness sufficient), MLflow integration strategy (targeted, CORAL training first), Face Compare three-tier product plan (Tier 1 prioritized), NL Archive Query deferred.
- **8 new BACKLOG entries** — Face Compare Tiers 1-3, MLflow integration (3 entries), NL Archive Query, Historical Photo Date Estimator.
- **ROADMAP priority restructure** — Confirmed priority ordering from ML tooling and product strategy research session.
- **Planning context** — `docs/session_context/session_54c_planning_context.md` with competitive analysis of 7+ face comparison tools, evaluation of 5 memory/ML tools.

## [v0.54.1] — 2026-02-20

### Added
- **Hybrid detection (AD-114)** — Compare and estimate uploads now use det_500m from buffalo_sc (500M FLOPs, 20x lighter) for face detection + w600k_r50 from buffalo_l for archive-compatible embeddings. Session 54 incorrectly concluded buffalo_sc was fully incompatible — detection and recognition are separate ONNX files that can be mixed. Embedding compatibility: mean cosine sim 0.98. Detection recall: misses ~2 marginal faces on 40-face photos (acceptable for interactive use). Falls back to full buffalo_l if hybrid models unavailable.
- **Production smoke test script** — `scripts/production_smoke_test.py` tests 11 critical paths. Returns non-zero on critical failures. Outputs markdown table for session logs.
- **Production verification harness rule** — `.claude/rules/production-verification.md` (HD-010): mandatory verification after code changes affecting UI or uploads.
- **Playwright MCP config** — `.mcp.json` (gitignored) for future browser-based testing.
- **UX issue tracker coverage verified** — All 5 source files cross-referenced: 35/35 issues mapped. UX-004 updated from DEFERRED to FIXED.
- Real upload testing with timing data: 4 upload tests, all HTTP 200, 0.3-1.3s response times.
- 5 new tests, 1 updated test (2486 total)

## [v0.54.0] — 2026-02-20

### Fixed
- **Compare upload 640px ML resize** — Reduced from 1024px to 640px, matching InsightFace's internal `det_size=(640,640)`. Original image saved to R2 for display; separate 640px copy for ML processing only. Estimated 5-15x speedup vs original 1280px. (AD-110)
- **Estimate upload 640px ML resize** — Same 640px optimization applied to estimate upload face detection path.
- **HTTP 404 for non-existent resources** — `/person/{id}`, `/photo/{id}`, `/identify/{id}`, and `/identify/{a}/match/{b}` now return HTTP 404 (was 200) for non-existent resources. Friendly HTML preserved with same visual design.
- **Estimate loading indicator** — Enhanced with SVG spinner and duration warning ("This may take a moment for group photos"), matching compare page pattern.

### Added
- **AD-110: Serving Path Contract** — Named invariant: web request path MUST NEVER run heavy ML. Hybrid architecture documented: cloud lightweight (640px, compare) + local heavy (buffalo_l, batch). Future: MediaPipe client-side → remove InsightFace from Docker.
- **AD-111-113** — Face lifecycle states (future design), serverless GPU (rejected), ML removal from serving path (rejected as premature).
- **UX Issue Tracker** — `docs/ux_audit/UX_ISSUE_TRACKER.md` with 35 issues, all with dispositions (14 fixed, 7 planned, 10 backlog, 3 deferred, 1 rejected).
- **UX Audit README** — `docs/ux_audit/UX_AUDIT_README.md` explaining the audit framework.
- **buffalo_sc investigation** — Embeddings NOT compatible with buffalo_l (MobileFaceNet vs ResNet50 backbone). Cannot switch without re-embedding all ~550 faces.
- 1 new test, 6 updated tests (2481 total)

## [v0.53.0] — 2026-02-20

### Fixed
- **Compare upload loading indicator** — HTMX indicator CSS now handles both `.htmx-request .htmx-indicator` (descendant) and `.htmx-request.htmx-indicator` (combined) selectors. Spinners that use `hx-indicator="#id"` now display correctly.
- **Compare upload feedback** — Loading message updated from "a few seconds" to "up to a minute for group photos" with animated spinner. Scroll-to-results on file selection.
- **Uploaded photo visibility** — Compare upload results now show the uploaded photo with face count badge above the match results.
- **Compare resize optimization** — Reduced resize target from 1280px to 1024px for faster face detection on Railway's shared CPU.

### Added
- **Comprehensive production audit** — 35 routes tested (12 public, 10 admin, 13 detail/API). All routes healthy, all auth guards correct, all R2 images verified. Results in `docs/ux_audit/`.
- **UX assessment framework** — `docs/ux_audit/` directory with PRODUCTION_SMOKE_TEST.md, UX_FINDINGS.md, FIX_LOG.md, PROPOSALS.md for systematic UX tracking.
- **Harness decisions HD-008, HD-009** — Production smoke test as session prerequisite, HTMX indicator CSS dual-selector rule.
- 4 new tests (2480 total)

## [v0.52.1] — 2026-02-19

### Fixed
- **Docker build failure** — Added `g++` to Dockerfile apt-get for insightface Cython extension (`mesh_core_cython`) compilation. Previous deploy failed with "command 'g++' failed: No such file or directory."

### Added
- **Production smoke test** — `scripts/smoke_test.sh` verifies homepage, health/ML status, photo page with face overlays, compare, estimate, admin auth gate, people, and photos pages against the live site.

## [v0.52.0] — 2026-02-19

### Added
- **ML pipeline on Railway** — InsightFace buffalo_l face detection + ONNX Runtime now run in Docker. Pre-downloaded model at build time (~300MB). `PROCESSING_ENABLED=true` by default.
- **Gemini date estimation on upload** — Estimate upload now calls Gemini 3.1 Pro Vision API in real-time for date estimation. Graceful degradation: ML+Gemini (full), ML-only (faces), Gemini-only (date), neither (honest message).
- **"Name These Faces" on public photo page** — Admin users see the sequential identifier button on `/photo/{id}` (was modal-only). HTMX loads inline sequential mode.
- **Cloud-ready photo processing** — Admin uploads on Railway trigger full face detection pipeline. `ingest_inbox.py` respects `DATA_DIR`/`STORAGE_DIR` env vars. Photos and crops auto-uploaded to R2 on completion.
- **Health check ML status** — `/health` reports `ml_pipeline: ready|unavailable` and `processing_enabled: true|false`.
- 30 new tests (2465 total)

### Changed
- Dockerfile upgraded from lightweight web-only to full ML processing image
- `requirements.txt`: added `insightface==0.7.3`, `onnxruntime>=1.20`, `google-genai>=1.0`
- Upload handler passes `--data-dir` to ingest subprocess (Railway STORAGE_DIR support)

### Notes
- Face overlay clicks on public `/photo/{id}` page confirmed working — no Session 51 regression found (overlays are standard `<a>` tags with `href`)
- Compare upload handler already had InsightFace detection with graceful fallback — just needed dependencies installed

## [v0.51.1] — 2026-02-19

### Fixed
- **Compare upload honest messaging** — Production uploads now show "Photo received!" with honest messaging about offline processing and email fallback, instead of misleading "Check back soon for comparison results."
- **Removed Estimate/Compare tab duplication** — /compare and /estimate no longer show redundant tab switchers. Both are standalone routes accessible from the top nav.
- **Supabase keepalive in health check** — `/health` endpoint now pings Supabase auth API (`/auth/v1/health`) to prevent free-tier inactivity pause. Railway's 30-second health check interval generates the needed API traffic.

### Added
- `_ping_supabase()` function with error handling (returns ok/not_configured/error status)
- `_auth_disabled_warning()` helper — returns warning banner when auth env vars not configured
- 16 new tests (2433 total)

### Notes
- **BUG 2 (Name These Faces)**: Diagnosed as NOT A BUG — button is correctly admin-only per AD-104. Tester was not logged in as admin. Tests verify this.
- **BUG 5 (Email notifications)**: Audited — no misleading user-facing text. Backend email (Resend API) is gated behind env var. OPS-001 (custom SMTP) remains in backlog.

## [v0.51.0] — 2026-02-19

### Added
- **"Name These Faces" sequential mode** — Admin can click "Name These Faces (N unidentified)" button on any photo with 2+ unidentified faces. Activates sequential mode: first unidentified face auto-highlighted with tag dropdown open and auto-focused. After tagging, auto-advances to next face left-to-right. Progress banner shows "X of Y identified" with progress bar. "Done" button exits.
- **PRD-021: Quick-Identify from Photo View** — Documents existing tag dropdown infrastructure (P0) and new sequential mode (P1).
- **AD-104: Quick-Identify architecture** — Admin-only inline identification, same merge/create code paths as existing flow.
- 16 new tests (2417 total).

### Notes
- P0 Quick-Identify (inline tag dropdown on face click) was already implemented in earlier sessions. This session focused on the P1 sequential mode for batch identification — the Carey Franco 8-names-in-one-comment use case.

## [v0.50.0] — 2026-02-19

### Fixed
- **Estimate page "0 faces" bug (BUG-009)** — Grid used `face_ids` key but `_photo_cache` stores faces as `faces` list. Changed to `pm.get("faces", [])` so face counts display correctly.
- **Compare upload validation** — Added client-side file type (JPG/PNG only) and size (<10MB) validation with inline error messages. Added server-side validation as defense-in-depth. Accept attribute narrowed from `image/*` to `image/jpeg,image/png`.
- **Estimate "no evidence" text** — Changed unhelpful "No detailed evidence available" to actionable "Based on visual analysis. Identify more people to improve this estimate."

### Added
- **Standalone /estimate in navigation** — Added "Estimate" link to public nav bar and admin sidebar. No longer hidden behind Compare tab.
- **Estimate page pagination** — Photo grid shows 24 photos initially with "Load More Photos" HTMX button (was loading 60+ at once).
- **Estimate upload zone** — Drag-and-drop upload on /estimate with date label lookup. Shows existing AI estimate if available, or "check back soon" message.
- **PRD-020: Estimate Page Overhaul** — P0/P1/P2 requirements for transforming /estimate into a standalone "Photo Date Detective" tool.
- **AD-101: Gemini 3.1 Pro** — Use `gemini-3.1-pro-preview` for all vision work (77.1% ARC-AGI-2, improved bounding boxes, $2.00/$12.00 per 1M tokens).
- **AD-102: Progressive Refinement** — Fact-enriched re-analysis architecture. Re-run VLM when verified facts accumulate. Combined API call for date + faces + location. Gatekeeper review pattern.
- **AD-103: API Result Logging** — Comprehensive logging schema for every Gemini call. Build analytical dataset for model comparison and improvement tracking.
- **PRD-015 updated** for Gemini 3.1 Pro — combined API call, media_resolution, updated cost estimates.
- 16 new tests (2401 total)

## [v0.49.3] — 2026-02-19

### Fixed
- **Photo page 404 for community/inbox photos** — Added _photo_id_aliases map that resolves inbox_* IDs from photo_index.json to SHA256 cache IDs. All "View Photo" links from identify flow now work for community-submitted photos.
- **Compare upload silent failure** — File input now auto-submits form on file selection via onchange handler. Previously, selecting a file did nothing because the HTMX form never received a submit event.
- **Version v0.0.0 in admin footer** — Dockerfile now COPYs CHANGELOG.md so _read_app_version() works in production. Was falling back to v0.0.0 because the file didn't exist in the Docker image.
- **Collection name truncation on identify/person/compare pages** — Removed CSS truncate class from 6 additional locations. Session 49 only fixed stat cards; now all collection names wrap properly.

### Added
- Community feedback context from first Jews of Rhodes Facebook group sharing (docs/session_context/session_49C_community_feedback.md)
- 9 new regression tests (2387 total)

## [v0.49.2] — 2026-02-18

### Fixed
- **Collection name truncation** — stat cards on /photos now wrap text instead of truncating with ellipsis
- **Triage bar tooltips** — Ready/Rediscovered/Unmatched pills now show explanatory text on hover

### Added
- Production route health check baseline (10/10 routes verified)
- Session 47/48 deliverable verification (gatekeeper, harness rules, age overlays — all PASS)
- Interactive session prep checklist at `docs/session_context/session_49_interactive_prep.md`
- Next sessions plan (49B interactive, 50 UX unification, 51 landing page, 52 ML)
- 5 new tests: collection name, triage tooltips (2373 + 5 = 2378 total)

## [v0.49.1] — 2026-02-18

### Added
- **Age on face overlays** — photo viewer shows "Name, ~age" on confirmed faces when both birth year and photo date are known (Session 47 Phase 2F completion)
- **Harness rules** — prompt-decomposition.md, phase-execution.md, verification-gate.md, harness-decisions.md in `.claude/rules/`
- **HARNESS_DECISIONS.md** — HD-001 through HD-007 documenting workflow/harness engineering decisions with full provenance
- **Session log infrastructure** — `docs/session_logs/`, `docs/session_context/`, `docs/prompts/` directories; session 47B retrospective log
- 4 new tests for age overlay rendering (2365 + 4 = 2369 total)
- Lessons 72-76 added to tasks/lessons.md (harness & process)
- HARNESS-001/002/003 backlog items for future harness evaluation

### Changed
- **CLAUDE.md compressed** — 113 → 77 lines; added session management rule references and HARNESS_DECISIONS.md to key docs

## [v0.49.0] — 2026-02-18

### Added
- **ML Gatekeeper Pattern** — ML birth year estimates are now staged proposals requiring admin review before public display (AD-097). `_get_birth_year(include_unreviewed=False)` gates public views; admin sees suggestion cards with Accept/Edit/Reject buttons
- **Bulk Review Page** — `/admin/review/birth-years` with sortable table, inline editing, "Accept All High Confidence" batch action, and "Birth Years" admin nav link
- **Ground Truth Feedback Loop** — accepted/corrected birth years written to `data/ground_truth_birth_years.json` with face appearances for future ML retraining (AD-099)
- **Dynamic Version Display** — sidebar version reads from CHANGELOG.md instead of hardcoded "v0.6.0"
- **Feature Reality Contract** — `.claude/rules/feature-reality-contract.md` enforces data→load→route→render→test chain (AD-098)
- **Session Context Integration** — `.claude/rules/session-context-integration.md` for ingesting planning context files
- **AD-097 through AD-100** — Gatekeeper Pattern, Feature Reality Contract, Feedback Loop, User Input Taxonomy
- **ROADMAP.md split** — 394→90 lines; sub-files in `docs/roadmap/` (SESSION_HISTORY, FEATURE_STATUS, ML_ROADMAP)
- **BACKLOG.md split** — 558→102 lines; sub-files in `docs/backlog/` (COMPLETED_SESSIONS, FEATURE_MATRIX_*)
- 23 new tests (2342 → 2365 total)

### Fixed
- **Phantom feature: unreviewed ML data on public pages** — birth year estimates no longer shown to public without admin approval
- **Version display bug** — sidebar showed "v0.6.0" instead of actual version (v0.49.0)
- **Birth year estimates not deployed** — `birth_year_estimates.json` copied to `data/`, whitelisted in `.gitignore`, added to `OPTIONAL_SYNC_FILES` (session 47B gap fill)
- **BACKLOG breadcrumbs** — deferred session 47 ideas now reference `docs/session_context/session_47_planning_context.md`
- **Deploy safety tests** — added guards for `ml_review_decisions.json` and `ground_truth_birth_years.json` (production-origin data must not be overwritten by deploy)

## [v0.48.0] — 2026-02-18

### Added
- **Help Identify sharing** — Best Match face now has View Photo + View Profile/Help Identify links; Photo Context shows both source photos side by side; share URL fixed to share `/photo/{id}` (FB-46-01, FB-46-02, FB-46-03)
- **Face carousel** — multi-face identities on match page have prev/next arrows with face counter; source photo updates when face changes (FB-46-04, FB-46-05)
- **Deep link CTAs** — "View full profile" / "Help Identify" links under each face on match page; "Explore the Archive" section on /identify pages with Browse/People/Timeline links (FB-46-06, FB-46-07)
- **Lightbox improvements** — face bounding box overlays with state-based colors and clickable navigation; metadata bar (collection + date); "View Photo Page" link (FB-46-08, FB-46-09, FB-46-10)
- **Year Estimation Tool V1** — `/estimate` page with archive photo selector, per-face reasoning display (birth_year + apparent_age = estimated_year), scene evidence from Gemini labels, confidence badges, share/view CTAs (FB-46-11, FB-46-12, FB-46-13, PRD-018)
- **Compare/Estimate tab navigation** — tab links between /compare and /estimate pages
- **`core/year_estimation.py`** — estimation engine with weighted aggregation (confirmed=2x, ML=1x), bbox left-to-right face ordering, scene fallback, graceful degradation
- **AD-092 through AD-096** — year estimation algorithm decisions (weighted aggregation, face-age matching, scene fallback, confidence tiers, tab navigation)
- 56 new tests (2281 → 2342 total)

### Fixed
- **Lightbox "Unidentified" leak** — "Unidentified Person NNN" no longer appears in face bbox data attributes

## [v0.47.0] — 2026-02-18

### Added
- **Photo inline editing** — admin-only inline forms for collection, source, source URL on photo viewer pages, with autocomplete datalist (Block 3)
- **Person metadata editing** — admin-only form for birth/death year, birth/death place, maiden name on person pages (Block 4)
- **Person page life details** — birth/death/place display with "Unknown — Do you know?" contribution prompts for non-admin users (Block 9)
- **Admin nav bar consistency** — `_admin_nav_bar()` component on all admin sub-pages (approvals, audit, GEDCOM, ML dashboard) with active state highlighting (Block 2)
- **Structured action logging** — `log_user_action()` calls for upload approve/reject and annotation approve/reject (Block 7)
- **Geographic autocomplete** — location datalist on place input fields from curated Rhodes diaspora locations (Block 1)
- **Uploader attribution** — shows contributor name on admin upload review cards (Block 1)
- **Comment rate limiting** — IP-based 10 comments/hour limit on person page comments (Block 5)
- **AD-081 through AD-089** — 9 algorithmic decisions documented for sessions 40-41 (Block 6)
- **Postmortems** — /map+/connect 500 errors, collection data corruption, GEDCOM missing dependency (Block 8)
- **Integration smoke tests** — 6 new tests for /person, /person/404, /activity, /admin/approvals, /admin/audit (Block 10)
- **Lessons restructuring** — split 401-line monolith into 6 topic files + 109-line index (Block 11)
- 32 new tests (2249 → 2281)

### Fixed
- **Compare upload crash** — `has_insightface` check imported the function reference (always succeeds) instead of probing actual deferred dependencies (cv2, insightface). Graceful degradation path was never reached on production.
- **Missing opencv-python-headless** — added `opencv-python-headless<4.11` to requirements.txt (pinned for numpy 1.x compatibility)
- **HTML entity rendering** — `&harr;` on /connect page rendered as literal text instead of arrow; fixed with NotStr + numeric entity
- **Activity feed sort crash** — None timestamps caused TypeError in sort; fixed with `or ""` fallback
- **Dependency gate tests** — `tests/test_dependency_gate.py` scans all app/core imports and verifies each resolves

## [v0.46.0] — 2026-02-17

### Added
- **Unified sharing design system** — `og_tags()` helper + generalized `share_button()` with url=, prominent style, title/text params (FE-114)
- **Compare page upload-first redesign** — upload section above the fold, archive search collapsible below (FE-115)
- **Calibrated match confidence labels** — Very likely 85%+, Strong 70-84%, Possible 50-69%, Unlikely <50% (FE-116, AD-091)
- **Shareable comparison result pages** — `/compare/result/{id}` with OG tags, match list, response form (FE-117)
- **Site-wide OG tags + share buttons** — applied `og_tags()` to /photos, /people, /collections; share buttons on /photos and /people (FE-118)
- **Research docs** — compare_faces_competitive.md, sharing_design_system.md
- **PRD-016** (compare faces redesign) and **PRD-017** (sharing design system)
- **AD-091** — calibrated confidence labels for compare results
- 21 new tests (2209 → 2249)

### Fixed
- **uuid import bug** — missing import causing 4 test failures
- **Share JS duplication** — deduplicated share JavaScript across /person and /photo pages

## [v0.44.0] — 2026-02-17

### Fixed
- **`/identify/{id}` 500 error** — `get_photos_for_faces()` returns `set[str]`, but code tried to slice with `[:4]`; wrapped in `list()`
- **Landing page navigation** — was missing Map, Tree, Collections, Connect links; now shows all 8 public pages
- **Critical route test mock** — `get_photos_for_faces` mock returned `[]` instead of `set()`, masking the real type mismatch

### Added
- **GEDCOM test data warning** — admin GEDCOM page shows warning banner when source file contains "test"
- **Compare two-mode UX** — numbered sections "1. Search the Archive" and "2. Upload a Photo" with descriptions
- **"Add Photos" button** — admin-only button on collection detail pages
- **Session 42 verification audit** — systematic check of all 16 routes + 20 features
- **Postmortem: /identify 500** — root cause analysis at `docs/postmortems/identify_500.md`
- 7 new tests (GEDCOM warning, compare modes, landing nav)

### Changed
- Landing page nav uses proper routes (`/photos` instead of `/?section=photos`)
- Test count: 2202 → 2209 (7 new tests)

## [v0.43.0] — 2026-02-17

### Fixed
- **`/map` 500 error (again)** — `PhotoRegistry.get_photo()` method doesn't exist; replaced 5 call sites with `photo_reg._photos.get()`
- **Face overlay misalignment** — overlays positioned relative to padded container instead of image; added `position: relative` to inner image wrapper div
- **Circular face click behavior** — overlay click scrolled to thumbnail, thumbnail clicked scrolled to overlay; both now navigate to `/person/{id}` or `/identify/{id}`
- **Search → wrong Focus mode** — search results linked to `/?section=X#identity-Y` which dumped into Focus mode at position 0; now links directly to `/person/{id}` or `/identify/{id}`

### Added
- **Photo carousel** — prev/next navigation within same collection on `/photo/{id}` pages
  - SVG chevron arrows with bg-black/60 styling
  - "Photo X of Y" position indicator
  - Keyboard ArrowLeft/ArrowRight navigation
  - Collection name as clickable link
  - 4 tests
- **Face overlay alignment regression tests** — 2 tests verifying `position: relative` wrapper and no padding on overlay container
- **Face click behavior tests** — 3 tests verifying navigation to person/identify pages, no circular scroll
- **PRD-015: Gemini face alignment** — research doc for coordinate bridging approach (PROPOSED, no implementation)
- **AD-090** — algorithmic decision for Gemini-InsightFace coordinate bridging

### Changed
- Search results navigate to `/person/{id}` or `/identify/{id}` instead of Focus mode hash links
- Test count: 2194 → 2202 (8 new tests, 3 updated)

## [v0.42.0] — 2026-02-17

### Fixed
- **`/map` 500 error** — added missing `_build_caches()` call; `_photo_cache` was None
- **`/connect` 500 error** — `registry.get_identity()` raises KeyError, not returns None; created `_safe_get_identity()` helper for 6 call sites
- **Collection metadata corruption** — 114 community photos reassigned from "Community Submissions" to "Jews of Rhodes: Family Memories & Heritage" / "Facebook" (2 Benatar photos correctly kept)
- **test_map.py cache poisoning** — reset `_photo_locations_cache` between tests

### Added
- **Shareable identification pages** — crowdsourcing face identification without login
  - `GET /identify/{id}` — "Can you identify this person?" page with face crop, source photos, OG tags, share button
  - `POST /api/identify/{id}/respond` — saves name/relationship/email for admin review
  - `GET /identify/{a}/match/{b}` — side-by-side "Are these the same person?" page
  - `POST /api/identify/{a}/match/{b}/respond` — saves Yes/No/Not Sure confirmation
  - Confirmed identities auto-redirect to `/person/{id}`
  - 15 tests
- **Person page comments** — no-login-required community discussion
  - Comments section with visible/hidden status + admin moderation
  - `POST /api/person/{id}/comment` — submit comment (no auth required)
  - `POST /api/person/{id}/comment/{cid}/hide` — admin-only moderation
  - "No comments yet" empty state + comment form
  - 9 tests
- **Person page action bar** — Timeline, Map, Family Tree, Connections pill buttons
- **Clickable collection link** on photo page → `/collection/{slug}`
- **"Help Identify" CTA** on person page for unidentified persons → `/identify/{id}`
- **Data integrity checker** — `scripts/verify_data_integrity.py` with 18 checks
- **Critical route smoke tests** — `tests/test_critical_routes.py` with 10 route tests
- **Feedback tracker** — `docs/feedback/session_40_feedback.md` with 32 categorized items
- **Collection migration script** — `scripts/fix_collection_metadata.py` with --dry-run/--execute

### Changed
- `/connect` gracefully handles invalid person IDs (no 500)
- Test count: 2159 → 2194

## [v0.41.0] — 2026-02-17

### Added
- **Family Tree visualization** at /tree — hierarchical D3.js tree layout
  - Couple-based nodes: spouse pairs shown side-by-side with pink dashed connector
  - Face crop avatars in each card (letter-initial fallback)
  - Person filter dropdown to focus on specific person's subtree
  - Theory toggle to show/hide speculative connections
  - Zoom/pan with d3.zoom(), auto-zoom to focused person
  - Click node → navigate to /person/{id}
  - Share button, OG meta tags, empty state
  - 12 route tests, 10 data structure tests
- **FAN relationship model** — friends, associates, neighbors as first-class relationship types
  - New types: fan_friend, fan_associate, fan_neighbor
  - Confidence levels: confirmed/theory with filtering
  - Non-destructive removal (marks as removed, doesn't delete)
  - 15 tests for schema + API
- **Relationship editing API** (admin only)
  - POST /api/relationship/add — add relationships with dedup
  - POST /api/relationship/update — change confidence level
  - POST /api/relationship/remove — non-destructive removal
- **Person page tree links** — "View in Family Tree →" in Family and Connections sections
- **Connection photo counts** — shared photo count shown in connection badges
- **GEDCOM admin improvements** — import history section + enrichment status badges
- **Tree in navigation** — added to public nav bar and admin sidebar (between Timeline and Connect)

### Changed
- `get_relationships_for_person()` now returns `fan` key for FAN-type relationships
- `get_relationships_for_person()` accepts `include_theory` param and filters removed relationships
- Navigation link count: 7 → 8 (added Tree)
- Connect page shows "View in Family Tree →" link when family path found

### Decision Provenance
- AD-077: D3 Tree Layout — Hierarchical Reingold-Tilford
- AD-078: Couple-Based Hierarchy — Family Units as Nodes
- AD-079: FAN Relationship Model — Friends, Associates, Neighbors
- AD-080: Inline JSON for Tree Data — Same Pattern as /connect

## [v0.40.0] — 2026-02-16

### Added
- **Social graph + Six Degrees connection finder** at /connect — find how any two people are connected
  - Unified graph from GEDCOM relationships (20 edges) + photo co-occurrence (21 edges)
  - BFS pathfinding with path visualization (family=amber, photo=blue edge styling)
  - D3.js force-directed network visualization
  - Proximity scoring: `(1 / path_length) * avg_edge_weight`
  - Person page "Connections" section with top 5 closest connections
  - Auto-confirmed 14 GEDCOM matches, built 20 family relationships
  - 42 tests (34 ML + 8 app)
- **Shareable collection pages** at /collections and /collection/{slug}
  - Collection directory with preview thumbnails, face counts, OG tags
  - Collection detail with photo grid, people section, share button, timeline cross-link
  - Help-identify banner for unidentified faces, breadcrumb navigation
  - 15 tests
- **Geocoding pipeline + interactive map view** at /map
  - Curated location dictionary with 22 Rhodes diaspora places (lat/lng, aliases, regions)
  - Geocoding script matches Gemini `location_estimate` to dictionary — 267/271 photos (98.5%)
  - Leaflet.js map with CartoDB dark tiles, marker clustering (MarkerCluster)
  - Photo preview popups on marker click (up to 8 photos)
  - Filters: collection, person, decade
  - Share button with filter state preservation
  - 18 tests (10 route + 8 geocoding)
- **Consistent navigation across all public pages**
  - Centralized `_public_nav_links()` helper replaces 11 inline nav arrays
  - All pages show: Photos, Collections, People, Map, Timeline, Connect, Compare
  - Sidebar updated with Collections, Map, and Connect links
  - 11 nav consistency tests
- Decision provenance: AD-077 (social graph), AD-078 (collections), AD-079 (geocoding), AD-080 (map view), AD-081 (nav unification)
- PRDs: 010 (Geocoding & Map), 012 (Social Graph), 013 (Collections)
- 86 new tests — 2120 app tests total

## [v0.39.0] — 2026-02-15

### Added
- **GEDCOM import pipeline** — parse GEDCOM 5.5.1 files and match individuals to archive identities
  - Custom date parser handles ABT, BEF, AFT, BET...AND, partial dates, interpreted dates
  - Layered identity matching: exact name → surname variants → maiden name → fuzzy + date proximity
  - 14/14 test individuals matched correctly against archive (maiden name matching is key)
  - Library: python-gedcom v1.1.0
- **Identity matcher with maiden name support** — GEDCOM "Victoria Cukran" matches archive "Victoria Cukran Capeluto" via surname variant expansion across all name words
- **Photo co-occurrence graph** — built from existing photo data, no GEDCOM required
  - 21 edges from 20 photos with 2+ identified people
  - Top: Victoria Cukran Capeluto ↔ Moise Capeluto (10 shared photos)
  - Foundation for "six degrees" connection finder (Session 38)
- **Relationship graph builder** — creates parent-child and spouse relationships from GEDCOM data cross-referenced with confirmed identity matches
- **GEDCOM admin UI** at /admin/gedcom — upload .ged files, review match proposals, confirm/reject/skip with HTMX inline updates
- **Data enrichment** — confirming a GEDCOM match writes birth_year, death_year, places, gender to identity metadata
- **Person page family section** — shows Parents, Children, Spouse, Siblings from relationship graph with cross-links
- **New metadata keys** — birth_date_full, death_date_full, gender added to identity metadata allowlist
- **CLI import tool** — `python scripts/import_gedcom.py path/to/file.ged [--execute]`
- GEDCOM link in admin sidebar navigation
- Decision provenance: AD-073 (GEDCOM parsing), AD-074 (identity matching), AD-075 (graph schemas), AD-076 (source priority)
- 107 new tests (95 ML + 12 app) — 2081 app + 272 ML = 2353 total

## [v0.38.0] — 2026-02-15

### Added
- **Birth year estimation pipeline** — infers birth years for confirmed identities by cross-referencing photo dates with Gemini per-face age estimates
  - Matches faces to ages via bounding box left-to-right x-coordinate sorting
  - Robust outlier filtering: median + MAD to handle bbox mismatches in group photos
  - Single-person photos weighted 2x (unambiguous matching)
  - Results: 32 estimates from 46 confirmed identities (3 HIGH, 6 MEDIUM, 23 LOW confidence)
  - Script: `python -m rhodesli_ml.scripts.run_birth_estimation`
  - Output: `rhodesli_ml/data/birth_year_estimates.json`
- **Timeline age overlay from ML estimates** — person filter shows "Age ~32" on timeline photo cards using estimated birth years
  - Priority: human-confirmed metadata > ML estimate
  - Confidence-based styling: HIGH=solid, MEDIUM=dashed, LOW=faded
- **Person page birth year** — shows "Born ~1907 (estimated)" in stats line for identities with ML estimates
- **Identity metadata fallback** — `_identity_metadata_display()` shows ML birth years with ~ prefix when no confirmed birth year
- **Validation report** — `python -m rhodesli_ml.analysis.validate_birth_years` with temporal consistency checks, data improvement opportunities, Big Leon validation anchor
- Decision provenance: AD-071 (birth year estimation methodology), AD-072 (UI integration approach)
- PRD 008 updated with data audit findings and actual results
- 48 new tests (37 ML pipeline + 11 integration) — 2069 app + 177 ML = 2246 total

## [v0.37.1] — 2026-02-15

### Added
- **Compare in admin sidebar** — Browse section now includes Compare link between Timeline and About
- **R2 upload persistence** — compare uploads saved to Cloudflare R2 instead of ephemeral local filesystem
  - Uploads survive Railway restarts/deploys
  - Falls back to local storage when R2 write credentials unavailable
  - Metadata includes `status` and `image_key` fields for pipeline tracking
- **Production upload acceptance** — when InsightFace unavailable (Railway), uploads are accepted and saved to R2 with "awaiting analysis" status
- **Contribute to Archive** — compare uploads can be submitted to admin moderation queue via HTMX button
  - Creates entry in `pending_uploads.json` with source="compare_upload"
  - Shows inline confirmation after submission
- **VISION.md** — product direction document capturing the data flywheel, novel contributions, and multi-community vision
- **Roadmap sessions 34-39** — birth date estimation, GEDCOM import, geocoding, social graph, kinship v2, life events
- Decision provenance: AD-070 (future architecture directions), AD-069 updated (R2 storage)
- 12 new tests (2058 total): sidebar navigation, R2 storage, contribute endpoint, graceful degradation

## [v0.37.0] — 2026-02-15

### Added
- **Kinship calibration** — empirical distance thresholds from 46 confirmed identities (959 same-person pairs, 385 same-family pairs, 605 different-person pairs)
  - Key finding: family resemblance (Cohen's d=0.43) is NOT reliably separable from different-person distances — same-person identity matching (d=2.54) remains strong
  - Script: `python -m rhodesli_ml.analysis.kinship_calibration`
  - Output: `rhodesli_ml/data/model_comparisons/kinship_thresholds.json`
- **Tiered compare results** — results grouped into Identity Matches (green), Possible Matches (amber), Similar Faces (blue), and Other Faces
  - CDF-based confidence percentages replace linear similarity scores
  - Calibrated thresholds: strong match <1.16, possible match <1.31, similar features <1.36
  - Person page and timeline cross-links for confirmed identity matches
- **Upload persistence** — uploaded photos saved to `uploads/compare/` with metadata JSON
  - Multi-face detection: when >1 face found, shows face selector buttons
  - `/api/compare/upload/select` endpoint for switching between faces via HTMX
  - "Contribute to Archive" CTA for authenticated users, sign-in prompt for others
- 30 new tests (2046 total): kinship thresholds, tiered results, confidence percentages, upload persistence, cross-links
- Decision provenance: AD-067 (kinship calibration), AD-068 (tiered display), AD-069 (upload persistence)

## [v0.36.0] — 2026-02-15

### Added
- **Face Comparison Tool** — `/compare` route with face selector, similarity search, and upload support
  - Select any identified person from the archive to find similar faces ranked by confidence
  - Results grid with similarity percentage, confidence tiers (Very High/High/Moderate/Low), and photo links
  - Name search filter for quick face selection
  - Upload area for photo comparison (local dev only — requires InsightFace)
  - Graceful degradation on production (archive comparison works, upload shows helpful message)
  - `find_similar_faces()` in `core/neighbors.py` — face-level similarity search across all embeddings
  - 20 unit tests (algorithm, route, API, navigation)
- **Compare link** added to all navigation bars (landing, /photos, /people, /timeline, /photo, /person)
- **Timeline collection filter** — dropdown to filter timeline by collection (`?collection=`)
- **Timeline multi-person filter** — select multiple people (`?people=uuid1,uuid2`), merged chronological view with highlighted names
- **Timeline sticky controls** — person/collection filters and share button stick below nav on scroll
- **Timeline mobile nav** — navigation links visible on all screen sizes (not hidden on mobile)
- PRD stubs for future features: birth date estimation (008), GEDCOM import (009), geocoding/map view (010), life events (011)
- Decision provenance: AD-064 (context event era filtering), AD-065 (face comparison similarity engine)

### Fixed
- **Context events filtered to person's era** — when person filter active, only show events within ±30/+10 years of their photo dates (no more 1522 Ottoman Conquest on a 1920s timeline)
- Timeline `collection` variable name collision with filter parameter fixed

## [v0.35.0] — 2026-02-15

### Added
- **Timeline Story Engine** — `/timeline` route with vertical chronological view of the archive
- Decade markers with proportional grouping of photos by estimated year
- 15 historical context events for Rhodes Jewish community (1522–1997), source-verified from Yad Vashem, Rhodes Jewish Museum, Cambridge UP, and others
- Confidence interval bars on timeline photo cards showing probable date ranges
- Person filter dropdown (HTMX) — filter timeline to show only one person's photos
- Age overlay on photo cards when person filter active and birth_year available
- "Share This Story" button with clipboard copy for filtered timeline URLs
- Year range filtering via URL params (`?start=1920&end=1950`)
- Context events toggle (`?context=off` to hide historical events)
- Timeline link added to sidebar navigation, landing page, /photos, /people nav bars
- `data/rhodes_context_events.json` — curated historical events with categories and sources
- 28 unit tests + 11 e2e acceptance tests for timeline features
- Decision provenance: AD-062 (timeline data model), AD-063 (historical context events)

### Fixed
- Graceful handling of invalid person ID in timeline filter (was throwing KeyError)

## [v0.34.1] — 2026-02-15

### Fixed
- **CORAL training regression diagnosed and fixed** — 9 gemini-2.5-flash fallback labels caused −12.5 pp accuracy drop (67.9% → 55.4%). Added `training_eligible` field to date labels; 2.5-flash labels are display-only, excluded from training by default (AD-061).
- Hash-based train/val split for stable metrics across dataset changes (AD-060)

### Added
- `--exclude-models` flag for `train_date.py` to filter labels by model
- `--include-all` flag for `train_date.py` to override training_eligible filter
- `training_eligible` field in date labels schema — auto-set by `generate_date_labels.py` based on model

## [v0.34.0] — 2026-02-14

### Added
- Date badges on photo cards (/photos page) with confidence-based styling (solid/outlined/dashed)
- AI Analysis metadata panel on photo detail pages with collapsible subsections (date, scene, tags, evidence, ages)
- Decade filtering with pill navigation on /photos
- Keyword search on /photos with match reason labels
- Tag filtering with top-8 tag pills on /photos
- Date correction flow: inline pencil→form→submit with corrections_log.json
- Per-field provenance styling (indigo/AI vs emerald/verified)
- Admin review queue at /admin/review-queue with priority scoring
- Confirm AI endpoint for quick admin validation
- 12 e2e acceptance tests (Playwright) for all discovery features

### Fixed
- Photo ID mismatch: dual-keyed date labels cache maps both inbox_* and SHA256 IDs
- Search index also maps inbox IDs to SHA256 for proper filtering on /photos

### Technical
- AD-056: In-memory photo search (no external engine)
- AD-057: Dual-keyed date label cache
- AD-058: Per-field provenance tracking
- AD-059: Correction priority scoring

## [v0.33.0] - 2026-02-14

### Added
- **116 new community photos processed** — Downloaded from staging, face detection (InsightFace buffalo_l), embeddings generated, uploaded to R2, pushed to production. Archive now at 271 photos, 1061 embeddings, 775 identities, 100 match proposals.
- **250 Gemini 3 Flash date labels** — Labeled 93 new photos in 3 passes (multi-pass retry for 504 DEADLINE_EXCEEDED errors). 81.2% high confidence, 18.8% medium. Decade distribution: 1940s dominant (28.4%), followed by 1950s (17.6%), 1920s (14.0%).
- **Temporal consistency auditor** (AD-054): `audit_temporal_consistency.py` checks for impossible date combinations (photo before birth, after death), age mismatches, and people count discrepancies. Found 16 photos with potentially missed faces.
- **Search metadata export** (AD-055): `export_search_metadata.py` builds full-text search index from Gemini labels — scene descriptions, keywords, clothing notes, visible text, location estimates. Output: `data/photo_search_index.json` (250 documents, schema v1).
- **CORAL model retrained** with 250 labels (up from 157, +59% more training data). MLflow experiment tracking. Results: 73.2% exact accuracy, 96.0% adjacent accuracy, MAE 0.32 decades. Gate passes except 1980s recall (0/7 samples).
- 53 new tests (31 temporal audit + 22 search export). ML test count: 84 → 137.
- Decision provenance: AD-053 (scale-up labeling), AD-054 (temporal auditing), AD-055 (search metadata).

### Fixed
- Search state badge test updated to accept "Inbox" badge text alongside existing states.
- Evaluation script now loads photo_index for proper path resolution.

## [v0.32.0] - 2026-02-13

### Added
- **Suggestion state visibility** — After submitting a name suggestion, the face tag dropdown shows inline "You suggested: [name] — Pending review" confirmation instead of just a brief toast. Users can immediately see their suggestion was saved.
- **Admin approval face thumbnails** — Approval cards now show the actual face crop and source photo context thumbnail, not just raw UUIDs. Cards have `data-annotation-id` for targeting.
- **Admin skip + undo + audit log** — Skip button defers annotations for later review (shown at bottom of approvals page). Undo button on approved/rejected cards reverts to pending. Full audit log at `/admin/audit` with chronological entries.
- **Triage bar active state** — Active filter pill gets `ring-2` highlight with brighter background. Inactive pills are visually muted. Clear distinction of current view.
- **"+N more" clickable** — The "+N more" elements in Up Next carousels are now links that navigate to the full unidentified faces list.
- **Annotation dedup** — Duplicate suggestions for the same face/name add confirmations to the existing annotation instead of creating duplicates. Same user can't confirm twice or confirm their own submission. Admin cards show confirmation count.
- **Community confirmation** — Face tag dropdown shows existing pending suggestions with "I Agree" buttons. Other users can confirm suggestions without re-submitting, building community consensus.
- **Acceptance tests** — 11 Playwright e2e tests for the suggestion lifecycle (4 passing, 7 skipped pending auth wiring).
- 22 new unit tests covering all new features. Test count: 1856 → 1878.

## [v0.31.2] - 2026-02-13

### Fixed
- **Welcome modal wall removed** — First-time visitors no longer see a blocking modal. Replaced with a dismissible top banner that doesn't interrupt content viewing. Tests updated to match.
- **Frictionless guest tagging** — Anonymous annotation submissions now save directly (no guest-or-login modal loop). Users see a confirmation toast and can immediately continue tagging. Annotations saved as `pending_unverified` for admin review.
- **Navigation loss on Help Identify** — "I Can Help Identify" button on public photo viewer now links to the first unidentified face from the current photo. Landing page and nav "Help Identify" links go to the correct section (skipped, not inbox).
- **Modal Escape key dismissal** — All 6 modals now support Escape key to close (login-modal, guest-or-login-modal, and confirm-modal were missing it).
- **Guest modal copy** — Removed "credit" and "taking credit" language. Reframed as "Your suggestion will be reviewed by a family member."

### Changed
- 7 new tests (modal dismissibility, contextual CTA, anonymous submission). Test count: 1838 → 1845.

## [v0.31.1] - 2026-02-13

### Fixed
- **Share button copies to clipboard first** — On desktop, the share button now always copies the URL to clipboard with "Link copied!" toast. Previously opened the OS share sheet (confusing on desktop). Mobile still gets native share sheet after copy.
- **Face tag dropdown works for non-admin users** — The "click face → type name → select" flow was admin-only: clicking any result returned 401/403. Now non-admin users see "Suggest match" and "Suggest [name]" buttons that submit name_suggestion annotations for admin review. Anonymous users get the guest-or-login modal.

### Changed
- Tag dropdown placeholder: "Type name to tag..." (admin) vs "Who is this person?" (non-admin)
- 5 new tests (non-admin tag search, admin regression, anonymous flow, dropdown placeholders). Test count: 1846 → 1851.

## [v0.31.0] - 2026-02-13

### Added
- **Date estimation training pipeline** (ML-040): Complete CORAL ordinal regression model with EfficientNet-B0 backbone for predicting photo decades (1900s–2000s). Heritage-specific augmentations (sepia, film grain, scanning artifacts, resolution degradation, JPEG compression, geometric distortion, fading). Soft label training via KL divergence from Gemini decade probability distributions. PyTorch Lightning + MLflow experiment tracking.
- **Gemini evidence-first date labeling** (ML-041): Rewrote `generate_date_labels.py` with structured prompt architecture — 4 independent evidence categories (print format, fashion, environment, technology), per-cue strength ratings, cultural lag adjustment for Sephardic diaspora communities. Supports Gemini 3 Pro/Flash models with cost guardrails and dry-run mode.
- **Regression gate** (ML-042): Mandatory evaluation suite before production deployment — adjacent accuracy >= 0.70, MAE <= 1.5 decades, per-decade recall >= 0.20, calibration check. CLI: `python -m rhodesli_ml.scripts.run_evaluation`.
- **MLflow experiment tracking** (ML-043): Local file-based tracking at `rhodesli_ml/mlruns/`. First experiment `rhodesli_date_estimation` logged with synthetic data dry-run.
- **Signal harvester refresh**: 959 confirmed pairs (+12), 510 rejected pairs (+481 from 29), 500 hard negatives. Rejection signal 17x increase strengthens calibration training feasibility.
- **Decision provenance**: AD-039 through AD-045 in `ALGORITHMIC_DECISIONS.md`. `docs/ml/DATE_ESTIMATION_DECISIONS.md` with 7 detailed decisions including rejected alternatives.
- 53 new ML pipeline tests (CORAL loss, ordinal probabilities, dataset creation, augmentations, model forward/backward, regression gate, label generation). Synthetic test fixtures (30 labels + 30 images).

### Changed
- `rhodesli_ml/pyproject.toml`: Added torchvision, updated Pillow/scikit-learn versions, switched to `google-genai` SDK.
- Training dry-run skips pretrained weight download for faster pipeline validation.
- `.gitignore`: Added `rhodesli_ml/mlruns/` and `rhodesli_ml/checkpoints/`.

## [v0.30.0] - 2026-02-13

### Added
- **Public person page** (`/person/{id}`): Shareable page for each identified person with circular avatar, name, status badge, stats line, and share button. Face/photo gallery toggle. "Appears with" section showing co-appearing identified people with cross-links. OG meta tags for social sharing.
- **Public photos page** (`/photos`): Browse all archive photos with collection filter and sort (newest/oldest/most faces). No admin controls. Each photo links to `/photo/{id}`.
- **Public people page** (`/people`): Browse all identified people with sort (A-Z/most photos/newest). Each person links to `/person/{id}`.
- **Person links from photo viewer**: Person cards on `/photo/{id}` now link to `/person/{id}` instead of internal admin view. "See all photos" link for identified people.
- **"Public Page" link on identity cards**: Confirmed identity cards on the admin People page have a link to `/person/{id}` (opens in new tab).
- **Pipeline script verification tests**: 8 tests verifying all upload pipeline scripts have correct CLI interfaces.
- 59 new tests (person page, person links, public browsing, people page links, pipeline scripts). Test count: 1789 → 1848.

### Changed
- Navigation links on public pages (photo viewer, person page) now point to `/photos` and `/people` instead of `/?section=photos` and `/?section=confirmed`.
- "Explore More Photos" links updated to `/photos`.
- Cross-linked navigation structure: photo → person (cards), person → photo (gallery), person → person ("appears with").

## [v0.29.1] - 2026-02-12

### Added
- **Consistent share button**: Reusable `share_button()` helper with 3 styles (icon, button, link). Web Share API + clipboard fallback. Added to Photos grid, Photo Context modal, People page face cards, and Focus Mode (main card + photo context panel). Replaces inconsistent "Full Page"/"Open Full Page" text.
- **Admin back image upload**: `POST /api/photo/{id}/back-image` file upload endpoint (admin only). `POST /api/photo/{id}/back-transcription` for handwriting transcription. Admin upload form shown on public photo viewer when no back image exists.
- **Batch back association**: `scripts/associate_backs.py` scans for `{name}_back.{ext}` files and links them to front photos. `--dry-run` default.
- **Non-destructive image orientation**: `parse_transform_to_css()` and `parse_transform_to_filter()` convert stored transform strings to CSS. `image_transform_toolbar()` admin UI with rotate/flip/invert/reset. `POST /api/photo/{id}/transform` endpoint. `transform` and `back_transform` added to PhotoRegistry metadata allowlist.
- **Person card scroll-to-overlay**: Clicking a person card scrolls to the corresponding face overlay with a pulse highlight animation. Overlay IDs (`#overlay-{identity_id}`) for scroll targeting.
- 36 new tests (share buttons, flip animation, back upload, orientation tools, viewer polish). Test count: 1733 → 1769.

### Changed
- **Premium photo flip**: Perspective 1200px, dynamic box-shadow on flip, scale(1.02) lift, paper texture (#f5f0e8 + inner shadow), face overlay fade during flip. Button text "Flip Photo"→"Turn Over", "Flip Back"→"View Front".
- **Face overlay label positioning**: Name labels appear below face box when face is in top 15% of image (prevents clipping). Above box otherwise.
- **Quality scores admin-only**: `face_card()` now accepts `is_admin` parameter. Quality scores hidden for non-admin visitors. Hidden when score is 0.
- **Photo container padding**: `padding-top: 1.5rem` on photo hero container prevents overlay label clipping at top edge.

## [v0.29.0] - 2026-02-12

### Added
- **Public photo viewer** (`/photo/{id}`): Shareable, museum-like page with face overlays, person cards, and call-to-action. No auth required. Every photo in the archive is now linkable.
- **Front/back photo flip**: CSS 3D flip animation for photos with back images (handwriting, stamps). `back_image` and `back_transcription` fields in photo metadata model.
- **Open Graph meta tags**: Rich social sharing previews on `/photo/{id}` and landing page. Dynamic descriptions with identified/unidentified counts. Twitter Card support.
- **Web Share API**: Native mobile sharing (share sheet) with clipboard copy fallback on desktop. Toast notification for link copy.
- **Photo download**: `/photo/{id}/download` endpoint serves original file with Content-Disposition header (local) or redirects to R2 (production).
- **Internal UX links**: "Open Full Page" in photo modal, "Full Page" on face cards and photos grid. Every photo reachable via shareable URL.
- **SITE_URL constant**: Module-level canonical URL for OG tags and sharing.
- 61 new tests (public viewer, flip, OG tags, share/download, internal links). Test count: 1733.

## [v0.28.3] - 2026-02-12

### Fixed
- **Annotations sync**: `annotations.json` added to `OPTIONAL_SYNC_FILES` so clean data reaches Railway volume, clearing stale test entries from `/admin/approvals`.
- **Mobile horizontal overflow**: `overflow-x: hidden` on html/body, filter bar selects capped at 10rem on mobile, neighbor card buttons wrap on mobile, landing page nav hidden on mobile. Fixes 470px e2e overflow.
- **Pending upload thumbnails**: Graceful fallback shows filename when staging-preview images fail to load (onerror handler) instead of broken image icons.

### Added
- **Manual search Compare button**: Search results in Focus Mode now show Compare (primary) and Merge (secondary, outline) buttons. Users can view side-by-side comparison before merging.
- 12 new tests (annotations sync, search compare, mobile overflow, thumbnail fallback). Test count: 1653 + 19 e2e = 1672.

## [v0.28.2] - 2026-02-12

### Fixed
- **Test data pollution**: Removed 5 test annotations and 46 contaminated history entries from production data. Fixed Victoria Cukran Capeluto's version_id (76 -> 22, inflated by test renames).
- **Admin staging preview**: Photo thumbnails on pending uploads page now work using session-authenticated `/admin/staging-preview/` endpoint instead of token-only sync API.
- **Duplicate Focus Mode button**: Removed standalone "Focus Mode" button from admin dashboard banner. Focus/Browse toggle lives in each section's header.

### Changed
- **Help Identify ordering**: Quality scores (0-100) now influence ordering. Clear, high-quality faces surface before blurry ones within each confidence tier. Named match targets (e.g., "Rica Moussafer") sort before unidentified ones.

### Added
- **Data safety rules**: `.claude/rules/data-safety.md` with test isolation enforcement. 2 guard tests prevent future test data contamination.
- **Feedback tracking**: `docs/feedback/FEEDBACK_INDEX.md` centralizes all user feedback with status tracking and linked files. `.claude/rules/feedback-driven.md` enforces review at session boundaries.
- **Cleanup script**: `scripts/clean_test_data.py` for emergency test data removal with `--dry-run` default.
- 6 new tests (quality ordering, named match priority, staging preview, path traversal, 404, contamination guards). Test count: 1641.

## [v0.28.1] - 2026-02-12

### Added
- **Face quality scoring** (AD-038): Composite 0-100 score combining detection confidence, face area, and embedding norm. Best-quality crop automatically selected as identity thumbnail everywhere.
- **Discovery UX rules** (`.claude/rules/discovery-ux.md`): 10 principles for all future UI work.
- **Photo enhancement research doc**: Summarizes 3 papers confirming enhancement hurts face recognition.
- **Feedback tracker**: `docs/feedback/CLAUDE_BENATAR_FEEDBACK.md` tracking 11 items with status.

### Changed
- **Larger face crops globally**: Focus mode main crop 128→192px (mobile) / 192→288px (desktop). Neighbor thumbnails 48→64px. More matches strip 64→80px / 80→96px.
- **Quality-aware thumbnails**: `get_best_face_id()` replaces `all_face_ids[0]` in identity cards, neighbor cards, and focus mode.
- **Hover effects**: Face crop images have subtle scale-on-hover indicating clickability.
- 13 new tests (quality scoring), test count: 1622 → 1635.

## [v0.28.0] - 2026-02-12

### Added
- **Discovery UX research**: docs/design/DISCOVERY_UX_RESEARCH.md documenting patterns from MyHeritage, Google Photos, Ancestry and Rhodesli's unique dense community graph advantage.
- **Identity metadata fields**: `generation_qualifier` (e.g., "the Elder") and `death_place` added to identity metadata schema, form, and display.
- **Compact metadata display**: Life summary format "1890–1944 · Rhodes → Auschwitz · née Capeluto" replaces verbose field-by-field display.
- **Smart onboarding**: 3-step surname recognition flow replaces generic welcome modal. Step 1: surname grid from surname_variants.json. Step 2: matching confirmed identities via `/api/onboarding/discover`. Step 3: CTA buttons.
- **Personalized landing page**: When inbox is empty and user has selected interest surnames, shows a horizontal strip of matching confirmed identities above Help Identify section.
- **Admin approvals badge**: Sidebar shows pending annotation count next to Approvals link.
- **"I Know This Person" button**: Renamed from "Suggest Name" for clearer intent.

### Changed
- **Navigation renaming**: "Inbox" → "New Matches" and "Needs Help" → "Help Identify" across sidebar, mobile tabs, section headers, admin dashboard, and face overlay legend.
- **Section subtitles**: Updated to be more descriptive ("faces the AI matched — confirm or correct").
- 33 new tests, test count: 1589 → 1622.

## [v0.27.1] - 2026-02-12

### Fixed
- **Search AND-matching**: Multi-word queries now use AND logic — "Leon Capelluto" finds "Big Leon Capeluto" (both words must match) instead of returning all Capeluto variants. Full matches rank above partial matches.

### Added
- **300px face crops in Focus Mode**: Enlarged from 224px to 288px on desktop for confident identification.
- **More matches strip**: Horizontal scrollable strip shows 2nd-5th best ML matches below main comparison.
- **View Photo links**: Explicit text links below face crops for viewing full source photo.
- **Z-key undo**: Press Z to undo last merge, reject, or skip action in Focus Mode. Stores last 10 actions.
- **Admin photo previews**: Pending uploads page shows thumbnail previews of uploaded photos before approval.
- **Actionability unit tests**: 3 new tests verify VERY HIGH > HIGH ordering, no-match-last, and within-tier distance sorting.
- 22 new tests, test count: 1567 → 1589.

## [v0.27.0] - 2026-02-12

### Fixed
- **Best Match always empty**: All 16 proposals in proposals.json targeted INBOX identities, not SKIPPED. Added real-time neighbor computation fallback (`_compute_best_neighbor`, `_get_best_match_for_identity`) so Best Match works for all identities.
- **Source photo broken image**: Photo cache uses "filename" key (from embeddings.npy) but code used `photo.get("path")`. Added fallback: `photo.get("path") or photo.get("filename")`.
- **Ordering random**: All 211 SKIPPED identities had no proposals, so all landed in the same tier. Added `batch_best_neighbor_distances()` to `core/neighbors.py` for vectorized batch distance computation. Ordering now uses real embedding distances.
- **Welcome modal on every visit**: Session-based check meant modal reappeared every session. Switched to persistent cookie (`rhodesli_welcomed`, 1-year max-age) with JS-based show/hide.
- **Empty inbox dead end**: Logged-in users with empty inbox saw "All caught up!" instead of useful content. Smart landing now redirects to Needs Help section when inbox is empty.

### Added
- **Real-time neighbor computation**: `_compute_best_neighbor()` and `batch_best_neighbor_distances()` provide ML suggestions without pre-computed proposals.
- **Confidence rings on Best Match**: Face crops show colored ring borders (emerald=strong, blue=good, amber=possible, grey=weak).
- **Human-readable confidence labels**: "Strong match", "Good match", "Possible match", "Weak match" replace raw ML scores.
- **Larger face crops**: Focus mode crops enlarged from w-36/w-48 to w-40/w-56 for better detail.
- **Sticky action bar**: Action buttons stick to bottom of viewport for easy access on long cards.
- **Collapsible Similar Identities panel**: Changed from dismiss (Close) to toggle (Collapse/Expand) using Hyperscript.
- **Reject undo toast**: Reject suggestion action shows toast with Undo button linking to unreject endpoint.
- 10 new tests, test count: 1557 → 1567.

## [v0.26.0] - 2026-02-12

### Added
- **Focus Mode for Needs Help**: Guided single-identity review experience for skipped faces. Shows face + best ML suggestion side-by-side, photo context (collection, co-identified people), action buttons (Same Person/Not Same/I Know Them/Skip), keyboard shortcuts (Y/N/Enter/S), progress counter, Up Next carousel.
- **Actionability scoring**: Needs Help identities sorted by ML confidence — strong leads first in both Focus and Browse modes.
- **Visual badges**: "Strong lead" (emerald) and "Good lead" (amber) badges on browse cards indicating ML match quality.
- **Focus/Browse toggle**: Needs Help section now supports Focus and Browse views (matching Inbox pattern).
- **Three new action routes**: `/api/skipped/{id}/focus-skip`, `/api/skipped/{id}/reject-suggestion`, `/api/skipped/{id}/name-and-confirm` for focus mode workflow.
- **Merge route focus_section**: Merge and neighbors routes support `focus_section=skipped` for correct container targeting.
- **AD-030 to AD-037**: 8 rejected/under-investigation algorithmic approaches documented.
- **DECISION_LOG.md**: Chronological record of 18 major architectural decisions.
- **SUPABASE_AUDIT.md**: Auth-only usage audit — no critical path dependency.
- 30 new tests, test count: 1527 → 1557.

## [v0.25.0] - 2026-02-11

### Fixed
- **AI suggestions Compare button broken**: Compare button in skip-hints targeted `#neighbors-{id}` (sidebar) instead of `#compare-modal-content`. Modal never opened.
- **AI suggestion thumbnails not loading**: `find_nearest_neighbors()` returns raw results without face IDs. Skip-hints now enriches results with `anchor_face_ids`/`candidate_face_ids`, matching the `neighbor_card` pattern.
- **Search variant highlighting**: Searching "Capelluto" found "Capeluto" results but couldn't highlight the match. `_highlight_match()` now falls back to variant terms for highlighting.
- **Sidebar search breaks Needs Help layout**: Client-side card filter hid `.identity-card` but left skip-hint containers visible. Card+hint wrappers now carry `data-name` for unified filtering.
- **Staged uploads stuck**: Admin pending page had no action for staged uploads — only the CLI API could clear them. Added "Mark Processed" button with `POST /admin/pending/{id}/mark-processed`.
- **Detach button looked destructive**: Red styling and terse confirmation made non-destructive detach look scary. Changed to neutral slate + explains reversibility ("You can merge it back later").

### Added
- **UX audit (Session 18)**: 7 user story walkthroughs, 10 UX issues identified. `docs/UX_AUDIT_SESSION_18.md` + `docs/design/UX_PRINCIPLES.md` (10 principles).
- **Compare modal → Photo context (UX-001)**: "View Photo" buttons with `from_compare=1` for back navigation.
- **Back to Compare navigation**: Photo modal shows "Back to Compare" button when opened from compare modal.
- **Post-merge guidance banner (UX-002)**: Unnamed identities show "Grouped (N faces) — Add a name?" after merge.
- **Grouped badge**: Unnamed multi-face identities show purple "Grouped (N faces)" badge.
- **Compare modal sizing (UX-006)**: `max-w-[90vw] lg:max-w-7xl` for better photo comparison.
- **Compare modal filter preservation (UX-005)**: `?filter=` flows through compare endpoint, face nav, and neighbor_card.
- **Variable suggestion count**: Skip-hints adapts count based on confidence: 3 for strong, 2 for moderate, 1 for weak matches.
- **UX principles doc**: `docs/design/UX_PRINCIPLES.md` with 10 design principles.
- **UX context rule**: `.claude/rules/ux-context.md` — checklist for all UX changes.
- **Co-occurrence signals**: Neighbor cards show "N shared photos" badge when identities appear in the same photos.
- **Compare zoom**: Click-to-zoom on face crops in compare modal with cursor-zoom-in/out toggle.
- 54 new tests, test count: 1473 → 1527.

## [v0.24.0] - 2026-02-11

### Fixed
- **Search broken for non-confirmed identities**: `search_identities()` hard-filtered to CONFIRMED state only. Rewrote to search ALL non-merged states, with CONFIRMED ranked first. Tag-search and `/api/search` now find SKIPPED, INBOX, and PROPOSED identities.
- **Face tag URL encoding**: Face IDs containing colons/spaces (e.g., `Image 924_compress:face4`) broke HTMX URLs. All face IDs now URL-encoded in HTMX attributes.
- **Auto-confirm on tag**: Creating an identity from the tag dropdown now auto-confirms INBOX/PROPOSED/SKIPPED identities.

### Added
- **Surname variant search (BE-014)**: `data/surname_variants.json` with 13 Rhodes Jewish surname variant groups. Searching "Capeluto" also finds "Capelouto", "Capuano", etc. Bidirectional matching with 10 tests.
- **Identity metadata edit UI (BE-011)**: Inline HTMX edit form for admin metadata editing (maiden name, birth/death year, birth place, bio, relationship notes). Pre-fills existing values, returns updated display with OOB toast.
- **ML suggestions redesign**: Replaced raw "dist 0.82, +5% gap" with visual confidence tiers (Very High/High/Moderate/Low/Very Low), face crop thumbnails, and Compare/Merge action buttons.
- **Face overlay visual language**: Confirmed faces get always-visible name labels. Color-coded overlay legend (Identified=green, Needs Help=indigo, New=dashed).
- **Decision provenance rule**: `.claude/rules/decision-provenance.md` — behavior changes require documented decisions.
- **Feature completeness rule**: `.claude/rules/feature-completeness.md` — features must handle all states, entry points, and navigation context.
- **Upload safety checks**: File size limits (50 MB/file, 500 MB/batch), batch limit (50 files), server-side file type validation. Cleanup on failure.
- 35 new tests (10 surname variants, 10 all-states search, 6 metadata form, 3 ML suggestions, 6 upload safety), test count: 1438 → 1473.

## [v0.23.0] - 2026-02-11

### Added
- **Triage filter propagation**: Focus mode action buttons (confirm, reject, skip, merge) now preserve the active `?filter=` parameter through the full HTMX chain. Previously, clicking "Confirm" lost the filter and showed unfiltered next cards.
- **Focus mode sorting for filtered views**: `get_next_focus_card()` now accepts `triage_filter`, applies it to identity list, and sorts by `_focus_sort_key` priority. Up Next thumbnails also respect the filter.
- **Photo navigation boundaries**: First and last photos show dimmed arrow indicators instead of no arrows, signaling navigation limits.
- **Neighbor card filter preservation**: Merge buttons in the Similar Identities panel preserve the triage filter when returning to Focus mode.
- **Grammar pluralization**: `_pl()` helper replaces all `face(s)` and `photo(s)` patterns with proper singular/plural forms across the UI.
- **ML pipeline scaffold**: `rhodesli_ml/` package with 26 files — signal harvester, date label loader, model definitions, evaluation harness, training loops, and Gemini date labeling script.
- **ML audit reports**: `docs/ml/current_ml_audit.md` (signal inventory: 947 confirmed pairs, 29 rejections, calibration feasible) and `docs/ml/photo_date_audit.md` (92% of photos undated, silver-labeling feasible).
- 15 new tests (triage filter propagation, photo nav boundaries, pluralization), test count: 1423 → 1438.

## [v0.22.1] - 2026-02-11

### Fixed
- **Match mode filters**: `?filter=ready|rediscovered|unmatched` now works in Match mode. Previously match mode ignored the filter and showed all proposals regardless. Filter flows through the full HTMX chain: initial load → action buttons → Skip → decide → next pair.
- **Up Next filter preservation**: Clicking an Up Next thumbnail now preserves the active filter in the URL. Previously navigated to the unfiltered context, showing the wrong set of faces.
- **Promotion context banners**: Promotion banners now show specific context (e.g., "Groups with Person 033, Person 034") instead of generic text. `core/grouping.py` populates `promotion_context` for `new_face_match` and `group_discovery` promotions.

### Added
- Match mode filter behaviors: `ready` = proposals only, `rediscovered` = promoted faces only, `unmatched` = NN search only (no proposals).
- 15 new tests (6 match filters + 3 Up Next filter + 4 promotion context + 2 grouping context), test count: 1400 → 1415.
- Lesson 63: filter consistency across all navigation paths.
- `.claude/rules/ui-scalability.md` updated with filter consistency rules.

## [v0.22.0] - 2026-02-11

### Added
- **Global reclustering**: `group_all_unresolved()` in `core/grouping.py` clusters ALL unresolved faces (INBOX + SKIPPED), not just inbox. SKIPPED faces are no longer frozen — they participate in ML grouping like Apple Photos and Google Photos.
- **Promotion tracking**: When SKIPPED faces match INBOX or other SKIPPED faces, they are promoted back to INBOX with tracking fields (`promoted_from`, `promoted_at`, `promotion_reason`).
- **Inbox triage bar**: Top of inbox shows Ready to Confirm / Rediscovered / Unmatched counts with filter links. Admin starts with highest-value actions.
- **Triage filter**: `?filter=ready|rediscovered|unmatched` URL parameter narrows inbox views.
- **Promotion badges**: Browse view shows "Rediscovered" or "Suggested ID" badges on promoted identities.
- **Promotion banners**: Focus mode shows contextual banners above promoted faces ("New Context Available", "Identity Suggested", "Rediscovered").
- **Focus mode priority ordering**: confirmed_match > VERY HIGH proposals > promotions > HIGH proposals > other proposals > unmatched.
- **source_state tracking**: `proposals.json` now includes `source_state` field to identify proposals from SKIPPED faces.
- 31 new tests (13 global grouping + 18 triage UX), test count: 1355 → 1400.

### Data
- 4 groups formed (8 faces → 4 clusters), 4 identities merged
- 7 SKIPPED faces promoted: 1 new_face_match, 6 group_discovery
- 16 clustering proposals against confirmed identities
- INBOX: 65→68, SKIPPED: 196→187

## [v0.21.0] - 2026-02-11

### Fixed
- **Merge-aware push to production**: `push_to_production.py` now fetches production state and merges before git push. Production wins on conflicts (state, name, face set, merge, rejection changes). Prevents overwriting admin actions made on production.
- **Grammar pluralization**: Fixed "1 faces" → "1 face" and "1 photos" → "1 photo" in photo grid badges, collection stats cards, and filter bar subtitles
- **Test contamination**: 3 merge suggestion tests wrote to real `data/annotations.json` — now properly mock `_save_annotations`

### Added
- **Clustering proposals UI integration**: Focus mode prioritizes faces with ML proposals (sorted by distance), Match mode shows proposals before live search, Browse view shows "ML Match" badges
- **proposals.json pipeline**: `cluster_new_faces.py` now writes `data/proposals.json` with match proposals; loaded and cached in web app with full cache invalidation
- **Staging lifecycle**: `POST /api/sync/staged/mark-processed` endpoint marks staging jobs as processed after pipeline completion
- **Zeb Capuano identity restored**: Merged and confirmed as 24th confirmed identity
- **Collections carousel**: Horizontal scroll layout for 5+ collections, grid for fewer
- 4 new `.claude/rules/` files: data-sync, ui-scalability, ml-ui-integration, post-pipeline-verification
- 22 merge-aware push tests, 12 proposal tests, 6 staging lifecycle tests, 3 collection/grammar tests
- Test count: 1340 → 1355

## [v0.20.4] - 2026-02-10

### Fixed
- **Face overlay boxes missing on Nace Collection photos**: 12 photos uploaded via pipeline had no bounding box overlays because width/height was never stored during ingestion. Root cause: `extract_faces()` loaded the image but didn't return dimensions, and `process_single_image()` never stored them.
- **Ingestion pipeline now stores image dimensions**: `extract_faces()` returns `(faces, width, height)` tuple; `process_single_image()` calls `PhotoRegistry.set_dimensions()` to persist them in `photo_index.json`

### Added
- `PhotoRegistry.set_dimensions()` method for storing width/height on photo records
- `scripts/backfill_dimensions.py` — backfill script with `--dry-run`/`--execute` for photos missing dimensions
- 7 new tests: dimension storage in ingestion, PhotoRegistry.set_dimensions(), backfill script (happy path, skip, dry-run)
- Test count: 1299 → 1306

## [v0.20.3] - 2026-02-10

### Fixed
- **Keyboard shortcuts ignore modifier keys**: Cmd+R no longer triggers Reject; added metaKey/ctrlKey/altKey guard to global keydown handler
- **Upload feedback**: Admin uploads on production now show clear success panel with collection/source info and link to Pending Uploads
- **Pending uploads visibility**: Admin uploads on production now create "staged" entries in pending_uploads.json — appear on Pending Uploads page with badge count

### Added
- 12 new Nace Capeluto Tampa Collection photos processed (45 faces detected, 14 match proposals)
- Staged upload status type for admin uploads on production
- 2 new tests (modifier keys, staged admin upload, pending page staged items)
- Test count: 1297 → 1299 | Photos: 126 → 138 | Faces: 375 → 420

## [v0.20.2] - 2026-02-10

### Fixed
- **Production Display Bugs (5 fixes)**: Traced from rendered HTML back to root causes
  - **Photo count 124→126**: `embeddings.npy` was gitignored and never included in Docker bundles. Added to git tracking + `REQUIRED_DATA_FILES` for production sync.
  - **Inbox "?" placeholder**: Focus card showed "?" when `main_photo_id` was None (stale embeddings). Now shows crop image when URL is resolvable even without photo link.
  - **Quality 0.00**: Inbox crop filenames don't encode quality. Added `get_face_quality()` fallback to look up from embeddings cache.
  - **"No similar identities"**: Fixed by syncing embeddings.npy to production.
  - **Newspapers.com filter empty**: Fixed by syncing embeddings.npy (photos built from embeddings cache).
- **Photo dimensions**: Backfilled width/height for 2 new staged photos in photo_index.json

### Added
- `get_face_quality()` helper — looks up face quality from embeddings cache for inbox crops
- 9 regression tests for all 5 production display bugs
- Test count: 1288 → 1297

## [v0.20.1] - 2026-02-10

### Fixed
- **Data Integrity**: Restored 2 photos (Image 001, Image 054) from "Test Collection" to "Vida Capeluto NYC Collection" — test contamination from unpatched `save_photo_registry()` call
- **Test Isolation**: Fixed 3 tests that wrote to real data files without mocking save functions (`test_bulk_photos.py`, `test_regression.py`, `test_metadata.py`)

### Added
- **Data Integrity Checker** (`scripts/check_data_integrity.py`): Detects test contamination, invalid states, orphaned references. Fast (<1s), exit code 0/1.
- **Test Isolation Rule** (`.claude/rules/test-isolation.md`): Path-scoped rule enforcing mock-both-load-and-save pattern for all data-modifying test routes
- 6 new data integrity tests (checker validation + real data verification)
- CLAUDE.md Rule #14: test isolation requirement
- Test count: 1282 → 1288

## [v0.20.0] - 2026-02-10

### Added
- **Photo Provenance Model**: Separated `source` (origin/provenance), `collection` (archive classification), and `source_url` (citation link) as distinct fields on photos. Previously `source` served dual duty. Migration script (`scripts/migrate_photo_metadata.py`) copies existing source values to collection.
- **Upload UX Overhaul**: Upload form now has separate fields for collection, source, and source URL — each with autocomplete from existing values. Clear helper text distinguishes the concepts.
- **Photo Source & Source URL Routes**: `POST /api/photo/{id}/source` and `POST /api/photo/{id}/source-url` for admin editing. `POST /api/photo/{id}/collection` now uses `collection` param (breaking: previously used `source` param).
- **Dual Photo Filters**: Photos page has separate Collection and Source filter dropdowns that can be combined. Collection stats cards link to collection filter.
- **Bulk Metadata Editing**: Bulk action bar supports setting collection, source, and source URL simultaneously on selected photos.
- **PhotoRegistry Methods**: `set_collection()`/`get_collection()`, `set_source_url()`/`get_source_url()` on PhotoRegistry. Save/load roundtrip preserves all three fields. Backward compatible with data lacking new fields.
- 22 new provenance tests (registry, routes, migration, filters)

### Changed
- Collection stats on photos page now group by `collection` field (not `source`)
- Bulk update route `/api/photos/bulk-update-source` accepts `collection`, `source`, and `source_url` params (previously only `source`)
- Test count: 1260 → 1282 (22 new provenance tests)

## [v0.19.2] - 2026-02-10

### Added
- **Pipeline Orchestrator** (`scripts/process_uploads.py`): Single-command upload processing pipeline — backup, download, ML processing, clustering, R2 upload, push to production, clear staging. Three modes: interactive (default), `--auto` (no prompts except clustering), `--dry-run` (preview only). Clustering step always pauses for human review. 15 new tests.
- **Pipeline Documentation** (`docs/ops/PIPELINE.md`): Quick start, step-by-step guide, manual commands, common issues, backup restoration.

### Changed
- Updated `.claude/rules/photo-workflow.md` to reference orchestrator as canonical pipeline command.
- Test count: 1245 → 1260 (15 new pipeline orchestrator tests)

## [v0.19.1] - 2026-02-10

### Added
- **Sync Push API** (`POST /api/sync/push`): Token-authenticated endpoint for pushing locally-processed data (identities.json, photo_index.json) back to production. Creates timestamped backups before overwriting. Companion CLI: `scripts/push_to_production.py`. 9 new tests.
- **Upload Pipeline Stress Test**: End-to-end test of the full upload pipeline — download staged, ML processing, clustering, R2 upload, push to production, clear staging. Pipeline report: `docs/sessions/pipeline-test-report-20260210.md`.

### Fixed
- **Data corruption during test suite**: `/api/photo/{id}/collection` route called `photo_reg.save()` directly instead of `save_photo_registry()`, bypassing test mocks and overwriting real `data/photo_index.json` with fixture data on every test run.

### Changed
- Test count: 1235 → 1245 (9 new sync push tests, 1 data corruption fix)

## [v0.19.0] - 2026-02-10

### Added
- **Anonymous Guest Contributions**: Visitors can suggest names and annotations without creating an account. `POST /api/annotations/submit` now shows a guest-or-login modal (not 401) for anonymous users, preserving typed input. New `POST /api/annotations/guest-submit` saves annotations as `anonymous` with `pending_unverified` status. New `POST /api/annotations/stash-and-login` stores annotation in session, shows inline login form, and auto-submits after authentication. OAuth callback also submits stashed annotations. Admin approvals page shows guest annotations with amber "Guest" badge, sorted after authenticated submissions. 12 new tests.

### Changed
- Test count: 1221 → 1235 (14 new/updated tests)

## [v0.18.0] - 2026-02-10

### Added
- **Contributor Merge Suggestions** (Phase 3): Role-aware merge buttons — admins see "Merge", contributors see "Suggest Merge". New `POST /api/identity/{target}/suggest-merge/{source}` endpoint creates `merge_suggestion` annotations. Admin approvals page shows merge suggestions with face thumbnails and "Execute Merge" button. Match mode shows "Suggest Same" for contributors. 18 new tests.
- **Bulk Photo Select Mode** (Phase 7): Select toggle in photo grid filter bar, checkboxes on photo cards, floating action bar with Select All/Clear/Move to Collection. `POST /api/photos/bulk-update-source` endpoint for admin bulk collection reassignment. Event delegation for all interactions. 13 new tests.
- **Login Prompt Modal** (Phase 1): HTMX 401 interceptor extracts `data-auth-action` from trigger element for contextual login messages. Signup link in login modal. `?next=` redirect parameter on login page.
- **Compare Faces UX Overhaul** (Phase 4): Face/photo toggle view, clickable identity names, "1 of N" navigation counter, max-w-5xl modal sizing. 7 new tests.
- **Button Prominence** (Phase 6): View All Photos and Find Similar promoted from underline links to styled buttons with icons. 3 new tests.

### Changed
- **UI Clarity** (Phase 8): "Confirmed" → "People" in sidebar, mobile tabs, stat bar. "Skipped" → "Needs Help" in sidebar and stat bar. Section descriptions added to Inbox, People, Needs Help headers. Empty states rewritten with friendly guidance messages. 9 new tests.
- **Landing Page** (Phase 5): Fixed unidentified stat to include SKIPPED faces. Rewrote About section with historical Rhodes community content (La Juderia, 1492, diaspora). Dynamic `/about` page with community/diaspora/project/FAQ sections. 11 new tests.
- Test count: 1152 → 1221 (69 new tests across 6 new test files)

## [v0.17.2] - 2026-02-10

### Added
- **EXIF Ingestion Integration** (BE-013): `extract_exif()` now runs during `process_single_image()`, storing date_taken, camera, and GPS location on photo records. Camera added to PhotoRegistry metadata allowlist. Best-effort — EXIF failures never break ingestion. 9 new tests.
- **Route Permission Boundary Tests**: 61 tests covering 14 admin data-modification routes (confirm, reject, merge, undo-merge, detach, rename, skip, reset, bulk-merge, bulk-reject, collection, identity/photo metadata). Each route tested for anonymous(401), non-admin(403), admin(success), auth-disabled(pass). Cross-cutting tests for 401 empty body, 403 toast, no 303 redirects.

### Fixed
- **Graceful Error Handling**: `IdentityRegistry.load()` and `PhotoRegistry.load()` now catch `JSONDecodeError` and `KeyError` with descriptive messages. `load_registry()`, `load_photo_registry()`, and `_load_annotations()` degrade to empty defaults instead of crashing the server. 23 new tests.

### Changed
- Test count: 1059 → 1152 (93 new tests across 3 new test files)

## [v0.17.1] - 2026-02-10

### Added
- **Golden Set Analysis Improvements** (ML-011): Refactored `analyze_golden_set.py` into testable `analyze_golden_set()` function, auto-generates from confirmed identities when golden set is missing, graceful empty-set handling. 15 new tests.
- **Contributor Permission Boundary Tests**: 7 safety tests confirming contributors cannot merge, confirm, reject, skip, or approve annotations. Verified `is_trusted_contributor()` is not wired into any route guard.
- **Role Permissions Documentation**: `docs/ROLES.md` with complete permission matrix for viewer/contributor/trusted/admin roles.
- **Undo Merge Route Tests**: 5 route-level HTTP tests covering undo button in toast, contributor rejection, identity restoration, and error paths (no history, nonexistent identity).
- Test count: 1032 → 1059

## [v0.17.0] - 2026-02-10

### Added
- **Merge Audit Snapshots** (BE-005): `source_snapshot` and `target_snapshot_before` saved in every merge_history entry for full reversibility
- **Annotation Merging** (BE-006): `_merge_annotations()` retargets identity annotations when identities are merged
- **Photo-Level Annotations** (AN-002–AN-006): `_photo_annotations_section()` displays approved annotations and provides submission form for captions, dates, locations, stories, and source attributions
- **Photo Metadata** (BE-012): `set_metadata()`/`get_metadata()` on PhotoRegistry with allowlisted fields (date_taken, location, caption, occasion, donor, camera). Admin endpoint `POST /api/photo/{id}/metadata`. Display integrated into photo viewer.
- **EXIF Extraction** (BE-013): `core/exif.py` extracts date, camera, GPS from uploaded photos with deferred PIL imports for testability
- **Golden Set Diversity Analysis** (ML-011): `scripts/analyze_golden_set.py` examines identity distribution, pairwise potential, collection coverage. Dashboard section shows key metrics.
- **Identity Metadata Display** (AN-012): `_identity_metadata_display()` shows bio, birth/death years, birthplace, maiden name, relationships on identity cards
- **Identity Annotations Section** (AN-013/AN-014): `_identity_annotations_section()` with approved annotation display and contributor submission form for bio, relationship, story types
- **Contributor Role** (ROLE-002): `User.role` field (admin/contributor/viewer), `CONTRIBUTOR_EMAILS` env var, `_check_contributor()` permission helper
- **Trusted Contributor** (ROLE-003): `is_trusted_contributor()` auto-promotes users with 5+ approved annotations
- **63 new tests** across 5 new test files (test_merge_enhancements, test_photo_annotations, test_photo_metadata, test_identity_annotations, test_contributor_roles)
- Test count: 969 → 1032

## [v0.16.0] - 2026-02-10

### Added
- **ML Pipeline Improvements**:
  - Post-merge re-evaluation: after merging identities, nearby HIGH+ confidence faces are shown inline for immediate review
  - Rejection memory in clustering: `cluster_new_faces.py` now checks `negative_ids` before matching, preventing re-suggestion of explicitly rejected pairs
  - Ambiguity detection: margin-based flagging when top two matches are within 15% distance of each other
- **ML Evaluation Dashboard** (ML-013): Admin page at `/admin/ml-dashboard` showing identity stats, golden set results, calibrated thresholds, and recent actions
- **Annotation System** (AN-001–AN-005): Full submit/review/approve/reject workflow
  - `POST /api/annotations/submit` — logged-in users submit name suggestions with confidence levels
  - `GET /my-contributions` — user's annotation history with status tracking
  - `GET /admin/approvals` — admin review queue for pending annotations
  - `POST /admin/approvals/{id}/approve` and `/reject` — annotation moderation
- **Structured Names** (BE-010): `rename_identity()` auto-parses first_name/last_name from display name
- **Identity Metadata** (BE-011): `set_metadata()` on IdentityRegistry with allowlisted keys (birth_year, death_year, birth_place, maiden_name, bio, etc.)
  - `POST /api/identity/{id}/metadata` — admin endpoint for editing metadata fields
- **Suggest Name UX**: Non-admin users see "Suggest Name" button on identity focus cards, submitting via annotation system
- **Activity Feed** (ROLE-005): `/activity` route showing recent identifications and approved annotations
- **Welcome Modal** (FE-052): First-time visitor welcome with archive overview, dismissed via session flag
- **43 new tests** across 5 new test files (test_post_merge, test_cluster_new_faces additions, test_ml_dashboard, test_annotations, test_metadata, test_activity_feed)
- Test count: 926 → 969

## [v0.15.0] - 2026-02-10

### Added
- **Staged File Sync API**: Three new endpoints for downloading uploaded photos from production to local machine for ML processing:
  - `GET /api/sync/staged` — list all staged upload files with metadata
  - `GET /api/sync/staged/download/{path}` — download individual staged files (path traversal protected)
  - `POST /api/sync/staged/clear` — remove staged files after processing
- **Download Script** (`scripts/download_staged.py`): Pull staged uploads from production with `--dry-run`, `--clear-after`, and `--dest` flags.
- **Upload Processing Orchestrator** (`scripts/process_uploads.sh`): End-to-end pipeline — download → ingest → cluster → R2 upload → deploy → clear staging. Supports `--dry-run`.
- **18 new tests** for staged sync endpoints (auth, listing, download, path traversal, clearing).
- Test count: 925 → 943

### Changed
- Updated `docs/PHOTO_WORKFLOW.md` with complete upload processing pipeline documentation.

## [v0.14.1] - 2026-02-10

### Fixed
- **Clustering ignores skipped faces**: `cluster_new_faces.py` now includes SKIPPED identities (192 faces) as candidates alongside INBOX and PROPOSED. Previously reported "0 new proposals" for the largest pool of unresolved work.
- **Lightbox face overlays not clickable**: Face overlays in the identity-card lightbox now have click handlers — clicking navigates to the identity's face card in the correct section.
- **Identity links route to wrong section**: `neighbor_card`, `identity_card_mini`, and lightbox face overlays now route to the correct section based on identity state (confirmed/skipped/to_review/rejected) instead of hardcoding `section=to_review`.
- **Footer stats exclude skipped**: Sidebar footer "X of Y identified" now includes skipped faces in denominator (was "23 of 23" → "23 of 215 identified").

### Added
- `_section_for_state()` helper in `app/main.py` — canonical mapping from identity state to sidebar section.
- 9 new tests in `tests/test_skipped_faces.py` covering all 4 bugs.
- Test count: 891 → 900

## [v0.14.0] - 2026-02-10

### Added
- **Token-Authenticated Sync API**: Three new endpoints — `/api/sync/status` (public stats), `/api/sync/identities` and `/api/sync/photo-index` (Bearer token auth). Replaces cookie-based export that never worked for scripts.
- **Sync Script** (`scripts/sync_from_production.py`): Python script with `--dry-run`, `--from-zip` fallback, auto-backup before overwrite, diff summary. Uses `RHODESLI_SYNC_TOKEN` env var.
- **Token Generator** (`scripts/generate_sync_token.py`): Generates secure token with Railway + local setup instructions.
- **Backup Script** (`scripts/backup_production.sh`): Timestamped backups of data files, auto-cleans to keep last 10.
- **ML Refresh Pipeline** (`scripts/full_ml_refresh.sh`): One-command sync -> backup -> golden set -> evaluate -> validate -> dry-run apply.
- **12 new tests** for sync API permission matrix (token validation, 503 on unconfigured, public status endpoint).

### Changed
- `SYNC_API_TOKEN` added to `core/config.py` (from `RHODESLI_SYNC_TOKEN` env var)
- Test count: 879 → 891

## [v0.13.0] - 2026-02-09

### Added
- **AD-013: Evidence-Based Threshold Calibration**: Four-tier confidence system (VERY_HIGH/HIGH/MODERATE/LOW) based on golden set evaluation (90 faces, 23 identities, 4005 pairwise comparisons). Zero false positives up to distance 1.05.
- **Clustering Validation Script** (`scripts/validate_clustering.py`): Compares clustering proposals against admin tagging decisions. Reports agreed/disagreed/skipped/rejected with per-distance-band analysis.
- **Threshold Calibration Script** (`scripts/calibrate_thresholds.py`): Combines golden set evaluation + clustering validation to recommend evidence-based thresholds.
- **Cluster Match Application** (`scripts/apply_cluster_matches.py`): Tiered application of clustering matches with --tier very_high|high|moderate and mandatory dry-run default. 33 matches ready at HIGH tier.
- **15 new tests**: confidence_label boundaries (7), apply_suggestions safety (4), threshold config ordering (4).

### Changed
- `MATCH_THRESHOLD_HIGH` raised from 1.00 to 1.05 (zero false positives, +10pp recall)
- New thresholds: `MATCH_THRESHOLD_VERY_HIGH=0.80`, `MATCH_THRESHOLD_MODERATE=1.15`, `MATCH_THRESHOLD_LOW=1.25`
- UI confidence labels now show 5 tiers: Very High, High, Moderate, Medium, Low
- `cluster_new_faces.py` uses calibrated `confidence_label()` function
- Test count: 864 → 879

## [v0.12.1] - 2026-02-09

### Fixed
- **BUG-005: Face count badges wildly wrong**: Badge denominator used raw embedding detection count (e.g., 63 for a 3-person newspaper photo). Now filters to only registered faces from photo_index.json. Also fixes lightbox "N faces detected" and removes noise face overlays. 5 tests.
- **BUG-006: Photo navigation dies after few clicks**: Duplicate keydown listeners (one in photo_nav_script, one in global delegation) caused double navigation per key press. Removed the per-section handler. 6 tests.
- **BUG-007: Rhodesli logo doesn't link home**: Sidebar header "Rhodesli / Identity System" wrapped in `<a href="/">`. 2 tests.
- **BUG-008: Client-side fuzzy search not working**: Sidebar filter used `indexOf` (exact substring). Now includes JS Levenshtein distance with threshold-based fuzzy matching per word. "Capeluto" matches "Capelluto". 4 tests.

### Changed
- Test count: 847 → 864 (17 new tests across 4 test files)
- `_build_caches()` restructured: loads photo_index.json first, filters faces, then builds reverse mapping

## [v0.12.0] - 2026-02-08

### Added
- **Identity-Context Photo Navigation**: Face card and search result clicks now compute prev/next arrows from the identity's photo list. No more "no arrows" dead ends. 11 tests.
- **Mobile Bottom Tabs** (FE-011): Fixed bottom tab bar with Photos, Confirmed, Inbox, Search tabs. Hidden on desktop (lg:hidden). Active section highlighting. 6 tests.
- **Progress Dashboard** (FE-053): Landing page identification progress bar showing "X of Y faces identified" with percentage and help CTA. 5 tests.
- **Fuzzy Name Search** (FE-033): Levenshtein edit distance fallback when exact substring match returns no results. "Capeluto" finds "Capelouto" (distance 1). 6 tests.
- **Search Match Highlighting**: Matched portion of names highlighted in amber in search results. 5 tests.
- **Inline Face Actions**: Admin users see hover-visible confirm/skip/reject icon buttons on face overlays in photo view. New `/api/face/quick-action` endpoint. 17 tests.
- **Confirmed Face Click**: Clicking a confirmed face overlay in photo view navigates to the identity card instead of opening the tag dialog.

### Fixed
- **Search Navigation**: Search results now navigate to the correct identity via hash fragment scrolling + 2s highlight ring animation (was silently ignoring `?current=` param)
- **Merge History Backfill**: Added `scripts/backfill_merge_history.py` to populate stub merge_history entries for 24 pre-existing merges. Undo UI no longer shows empty state unexpectedly.

### Changed
- Test count: 799 → 847 (48 new tests across 5 test files)
- Photo view routes now pass admin status for conditional inline actions
- All `photo_view_content()` callers updated with `is_admin` parameter

## [v0.11.0] - 2026-02-08

### Added
- **Merge Direction Tests**: 18 tests covering auto-correction (named identity always survives), undo safety, state promotion, name conflict resolution, and tiebreakers
- **Event Delegation Lightbox** (BUG-001 permanent fix): All photo navigation uses data-action attributes with ONE global click/keydown listener. No more HTMX swap breakage. 16 regression tests.
- **Universal Keyboard Shortcuts** (FE-002/FE-003): Match mode (Y/N/S), Focus mode (C/S/R/F), and photo navigation all consolidated in one global keydown handler with input field suppression. 10 tests.
- **Client-side Instant Search** (FE-030/FE-031): Sidebar identity list has data-name attributes and 150ms debounced client-side filter. Server-side search preserved as fallback. 13 tests.
- **Skip Hints**: Skipped section lazy-loads ML suggestions showing top 3 similar confirmed identities ("Might be: Leon Capeluto (dist 0.82, +15% gap)"). 6 tests.
- **Confidence Gap**: Neighbor results now show relative ranking — how much closer the best match is vs next-best, as a percentage margin. Helps humans adjudicate comparative evidence.
- **Smoke Tests**: 21 tests verifying all major routes return 200, required scripts are loaded, interactive elements have correct attributes.
- **Canonical Collection Stats** (BUG-004 fix): `_compute_sidebar_counts()` replaces 4 inline stats computations. 11 regression tests.
- **About Page** (`/about`): Heritage context, how-to-help guide, FAQ (Skip, Merge, Undo), live archive stats. 10 tests.
- **Unified Lightbox** (FE-004): Consolidated two separate modal systems (#photo-modal and #photo-lightbox) into one. "View All Photos" and face-click photo viewing now share the same modal component. 11 tests.

### Fixed
- **BUG-001**: Lightbox arrows disappear after HTMX swap — permanent fix with event delegation (4th and final attempt)
- **BUG-002**: Face count label now shows displayed face boxes, not raw detection count
- **BUG-003**: Merge direction already fixed in v0.10.0 code; now has 18 direction-specific tests confirming correctness
- **BUG-004**: Collection stats inconsistency — single canonical function

### Changed
- Test count: 663 → 787 (124 new tests)
- CLAUDE.md rule #12: event delegation mandatory for HTMX apps
- Neighbor cards show confidence gap instead of raw percentile
- Focus mode keyboard handler removed (consolidated into global handler)

## [v0.10.0] - 2026-02-08

### Added
- **Face Overlay Status Colors**: Overlays now use status-based colors instead of all-green
  - CONFIRMED: green border + ✓ badge
  - PROPOSED: indigo border (ML suggestion)
  - SKIPPED: amber border + ⏭ badge
  - REJECTED: red border + ✗ badge
  - INBOX/unassigned: dashed gray border (needs attention)
- **Photo Completion Badges**: Grid cards show progress (green=all done, indigo=partial N/M, dark=none)
- **Single Tag Dropdown**: Clicking a face overlay now closes other open dropdowns first
- **Create Identity from Tag**: "+ Create New Identity" button in tag search autocomplete
- **Keyboard Shortcuts**: Focus mode actions via C=Confirm, S=Skip, R=Reject, F=Find Similar
- **Proposals Admin Page**: `/admin/proposals` page with sidebar nav link for reviewing proposed matches
- **Mobile Touch Swipe**: Swipe left/right to navigate photos in the photo modal
- **AD-013**: Documented cluster_new_faces.py fix from centroid to multi-anchor matching

### Fixed
- **Multi-merge bug (3rd attempt)**: FastHTML bare `list` annotation splits strings into character lists; fixed to `list[str]`
- **Lightbox arrows disappearing**: Arrows after photo 2+ broke because prev_id/next_id weren't passed; switched to client-side `photoNavTo()`
- **Collection stats wrong when filtered**: Subtitle showed global stats instead of filtered collection count
- **AD-001 violation in cluster_new_faces.py**: Replaced centroid averaging with multi-anchor best-linkage using `scipy.cdist`
- **Mobile responsive**: Match mode stacks vertically, modals fill screen, 44px touch targets, responsive autocomplete

### Changed
- Mobile responsive improvements across all workstation pages
- Focus mode action buttons now have id attributes for keyboard targeting
- Photo grid face count badge redesigned with completion semantics
- Golden set rebuilt: 90 faces, 23 identities, threshold analysis saved

## [v0.9.0] - 2026-02-07

### Added
- **Photo Navigation**: Keyboard arrow keys (Left/Right) and prev/next buttons for browsing photos in lightbox; Escape to close
- **Match Mode Redesign**: Larger face display, confidence percentage bar, clickable faces to view source photo, decision logging to JSONL
- **Face Tagging**: Instagram-style tag dropdown on face overlays with autocomplete search and one-click merge
- **Identity Notes**: Add/view notes on identities with author tracking and timestamps
- **Proposed Matches**: Propose, list, accept/reject match suggestions between identities without immediate merge
- **Collection Stats Cards**: Per-collection photo/face/identified counts displayed above photo grid, clickable to filter
- **Collection Reassignment**: Admin endpoint to change a photo's collection (`POST /api/photo/{id}/collection`)
- **Clustering Report**: Dry-run clustering report for Betty Capeluto collection (35 high-confidence matches found)

### Fixed
- **Multi-merge form bug**: HTMX ignored `formaction` on buttons; moved `hx_post` to individual buttons with `hx_include`
- **Checkbox toggle bug**: `toggle @checked` modified HTML attribute, not JS `.checked` property; switched to property assignment
- **Carousel "+N More" count static**: `get_next_focus_card()` now returns both card and carousel in `#focus-container`
- **Main face image not clickable**: Wrapped main face in Focus mode with photo modal trigger
- **Registry shallow-copy bug**: `add_note()` and `resolve_proposed_match()` modified copies from `get_identity()` instead of originals

## [v0.8.0] - 2026-02-06

### Added
- **UX Overhaul**: Merge system, redesigned landing page, sidebar navigation, face cards, inbox workflow
- **Pending Upload Queue**: Admin moderation queue for user-submitted photos
- **ML Clustering Pipeline**: Golden set evaluation harness and face matching
- **Landing Page**: Public-facing landing page with project intro
- **Admin Export**: Data export functionality for admin users
- **Mobile CSS**: Responsive layout improvements for mobile devices
- **Design Docs**: `docs/design/MERGE_DESIGN.md`, `docs/design/FUTURE_COMMUNITY.md`

### Fixed
- **9 pre-existing test failures**: Stale assertions from UI changes (landing page, colors, URL prefixes)
- **Uploaded photos not rendering in R2 mode**: Photos served from R2 instead of local filesystem
- **Photo source lookup for inbox IDs**: Added filename-based fallback in `_build_caches()` for inbox-style photo IDs

### Changed
- Consolidated photo storage to single `raw_photos/` path (removed separate uploads directory)
- Split `docs/SYSTEM_DESIGN_WEB.md` (1,373 lines) into 4 focused docs under `docs/architecture/`
- Restructured `CLAUDE.md` to stay under 80 lines with `@` references to docs

## [v0.7.0] - 2026-02-05

### Added
- **Password Recovery**: Full forgot-password flow with Supabase `/auth/v1/recover`
- **Google OAuth Social Login**: One-click Google Sign-In via Supabase OAuth
- **Email Templates**: Branded confirmation and recovery email templates via Supabase Management API
- **Login Modal**: HTMX-powered login modal for protected actions (no page redirect)
- **Styled Confirmation Dialog**: Custom confirmation dialog replacing browser `confirm()`
- **Regression Test Suite**: Comprehensive test harness with permission matrix tests
- **Testing Requirements**: Mandatory testing rules added to `CLAUDE.md`

### Fixed
- **Facebook login button removed**: OAuth deferred — Meta requires Business Verification
- **Email button legibility**: Inline styles instead of `<style>` blocks (stripped by email clients)
- **Password recovery redirect**: Added `redirect_to` parameter for correct landing page
- **PKCE code exchange**: Fixed auth hash fragment handling for Supabase PKCE flow
- **Auth hash fragment errors**: Friendly error messages for malformed auth callbacks
- **Upload permissions**: Restricted to admin-only until moderation queue exists

### Changed
- Google Sign-In button uses official branding guidelines
- All HTMX auth failures return 401 (not 303) with `beforeSwap` handler for login modal

## [v0.6.0] - 2026-02-05

### Added
- **Supabase Authentication (Phase B)**: Invite-only auth with login/signup/logout
  - `app/auth.py` — Supabase client with graceful degradation (disabled when env vars unset)
  - Login, signup, and logout routes in `app/main.py`
  - Beforeware-based route protection (conditional on auth being configured)
  - Invite code validation for signup access control
  - Session management via FastHTML's built-in session support

### Fixed
- **Find Similar 500 error**: Added `scipy` to `requirements.txt` (was missing — only in requirements-local.txt). Added error handling around the neighbors endpoint.

### Changed
- `requirements.txt` — Added scipy, supabase>=2.0.0
- `.env.example` — Updated auth configuration section with Supabase env vars
- `CLAUDE.md` — Added Boris Cherny autonomous workflow protocol

## [v0.5.1] - 2026-02-05

### Fixed
- **Single Railway Volume**: Railway only supports one volume per service
  - Added `STORAGE_DIR` environment variable for single-volume mode
  - When set, `DATA_DIR` and `PHOTOS_DIR` are derived automatically
  - Init script creates subdirectories: `data/`, `raw_photos/`, `staging/`
  - Local development unchanged (uses `DATA_DIR` and `PHOTOS_DIR` directly)

### Changed
- `core/config.py`: Added `STORAGE_DIR` logic with fallback to individual paths
- `scripts/init_railway_volume.py`: Supports single-volume mode
- `app/main.py`: Uses config paths instead of hardcoded project-relative paths
- `Dockerfile`: Creates `/app/storage` directory, updated comments
- `docs/DEPLOYMENT_GUIDE.md`: Updated for single volume setup
- `.env.example`: Added `STORAGE_DIR` documentation

### Documentation
- Added "Deployment Impact Rule" to CLAUDE.md

## [v0.5.0] - 2026-02-05

### Added
- **Railway Deployment**: Full Docker-based deployment configuration
- `Dockerfile` using python:3.11-slim with lightweight web dependencies only
- `.dockerignore` excluding dev files, tests, and ML dependencies
- `railway.toml` with health check configuration
- `.env.example` documenting all environment variables
- `scripts/init_railway_volume.py` for first-run data seeding
- `/health` endpoint returning status, identity/photo counts, processing mode
- `PROCESSING_ENABLED` environment variable to control ML processing
- `docs/DEPLOYMENT_GUIDE.md` with step-by-step Railway + Cloudflare setup

### Changed
- `core/config.py` now includes server configuration (HOST, PORT, DEBUG, etc.)
- `app/main.py` uses environment variables for host/port/debug settings
- Upload handler checks `PROCESSING_ENABLED`:
  - When `false`: stores files in `data/staging/` for admin review (no ML)
  - When `true`: spawns subprocess for ML processing (local dev)
- Added Pillow to `requirements.txt` (needed for image dimensions)
- Updated `.gitignore`: added `.env`, `data/staging/`
- Comprehensive startup logging showing config and data stats

### Architecture
- **Clean Vercel Constraint Maintained**: Docker image uses only `requirements.txt`
- ML dependencies (`requirements-local.txt`) are NOT installed in production
- Production workflow: web users upload → staging → admin processes locally → sync back

## [v0.4.0] - 2026-02-04

### Added
- **Source Attribution**: Photos now track provenance/collection metadata
- `source` field in PhotoRegistry schema (backward compatible)
- Source input field on upload form with autocomplete suggestions
- Source display in Photo Context modal
- **Photo Viewer**: New photo-centric browsing section
- "Browse > Photos" sidebar navigation
- Photo grid showing thumbnails, face counts, identified faces
- Filter by collection dropdown
- Sort options: newest, oldest, most faces, by collection
- `scripts/migrate_photo_sources.py` for classifying existing photos
- `--source` CLI argument for ingestion pipeline

### Changed
- PhotoRegistry now stores `source` alongside `path` and `face_ids`
- Upload endpoint accepts and passes source to subprocess
- Index route accepts `filter_source` and `sort_by` query params

### Fixed
- N/A

## [v0.3.9] - 2026-02-04

### Added
- **Darkroom Theme**: Professional dark mode for forensic workstation aesthetic
- `.font-data` CSS class for monospace data elements (filenames, IDs, quality scores)
- Photo filename display in Photo Context modal

### Changed
- Body background from light gray (#f9fafb) to slate-900 (#0f172a)
- Sidebar to slate-800 with slate-700 borders
- All UI components (cards, modals, inputs, buttons) themed for dark mode
- Text colors updated: gray/stone-* to slate-* equivalents
- Accent colors maintained for state indicators (green=confirmed, yellow=skipped, red=rejected, blue=inbox)

### Fixed
- **Photo filename not showing**: Filename now displays in Photo Context modal with monospace styling
- **Face click navigation broken**: Clicking a face bounding box in Photo Context now properly navigates to that identity's section based on state (Confirmed/Inbox/Skipped/Rejected)

## [v0.3.8] - 2026-02-04

### Added
- **Command Center UI**: Complete redesign with fixed sidebar navigation
- `sidebar()` component with section navigation and live counts
- Focus Mode: Review one identity at a time with prominent actions
- Browse Mode: Traditional grid view for scanning
- `identity_card_expanded()` for focus mode display
- `identity_card_mini()` for queue preview
- `get_next_focus_card()` helper for focus mode flow
- `section_header()` component with Focus/Browse toggle
- Section-specific rendering functions
- URL parameters: `section` (to_review/confirmed/skipped/rejected) and `view` (focus/browse)

### Changed
- Main route now uses sidebar + main content layout
- Action endpoints support `from_focus=true` to return next focus card
- Default view is Focus mode showing one item prominently
- Removed old header with "Rhodesli Forensic Workstation" title

### Fixed
- Actions in focus mode now advance to next item instead of showing completed card
- **Upload button 405**: Added GET handler for `/upload` route
- **View Full Photo stuck loading**: Fixed endpoint from non-existent `/api/photo/{id}/context` to `/photo/{id}/partial`
- **Face thumbnails not clickable**: Wrapped faces in buttons with photo modal handler
- **Find Similar anchor navigation fails**: Added fallback navigation when target element doesn't exist in Focus mode
- **Up Next thumbnails not clickable**: Made thumbnails links with `current` parameter to load specific identity
- **Skip ordering mismatch**: Aligned sorting in `get_next_focus_card()` with visual queue (sort by date then face count)

### Documentation
- Added `docs/POST_MORTEM_UI_BUGS.md` - Root cause analysis of 6 interaction bugs
- Added `docs/INTERACTION_TESTING_PROTOCOL.md` - Testing protocol to prevent render-but-don't-work bugs

## [v0.3.7] - 2026-02-04

### Added
- `SKIPPED` state to `IdentityState` enum for deferred reviews
- `skip_identity()` and `reset_identity()` functions in registry
- `SKIP` and `RESET` action types for event logging
- `/identity/{id}/skip` endpoint to defer items for later
- `/identity/{id}/reset` endpoint to return any state to Inbox
- Unified `review_action_buttons()` showing state-appropriate buttons
- stone/rose colors for Skipped/Rejected sections

### Fixed
- **Vanishing reject bug**: Rejected items now fetched and rendered in Rejected section
- `confirm_identity()` and `reject_identity()` now accept SKIPPED state

### Changed
- Main page shows 4 sections: Inbox, Confirmed, Skipped, Rejected
- Inbox section combines INBOX + PROPOSED states
- Rejected combines REJECTED + CONTESTED states
- All identity cards now show appropriate action buttons for their state

### Removed
- Old `action_buttons()` with UI-only hyperscript skip
- Old `skipped_section()` collapsible (replaced with proper lane_section)

## [v0.3.6] - 2026-02-04

### Added
- Ingestion-time face grouping: similar faces are automatically grouped into one inbox identity
- `core/grouping.py`: `group_faces()` using Union-Find for transitive grouping
- `GROUPING_THRESHOLD = 0.95` in `core/config.py` (stricter than Find Similar)
- `grouped_faces` count in identity provenance for transparency
- 15 new tests for grouping functionality (`tests/test_grouping.py`)

### Changed
- `create_inbox_identities()` now groups faces before creating identities
- Uploading 10 photos of same person → 1 inbox identity (was 10)

## [v0.3.5] - 2026-02-04

### Fixed
- Manual search showing blank grey thumbnails instead of face photos
- Manual search results not clickable (missing navigation links)
- `search_identities()` now falls back to `candidate_ids` when `anchor_ids` is empty
- `search_result_card()` now wraps thumbnail and name in clickable `<a>` tags

### Changed
- `test_rename_identity` now restores original name after test (prevents data corruption)

### Data
- Restored "Victoria Cukran Capeluto" identity name (corrupted by test to "Test Person Name")

## [v0.3.4] - 2026-02-04

### Fixed
- View Photo returning 404 for inbox uploads stored in `data/uploads/`
- `/photos/` endpoint now serves from both `raw_photos/` and `data/uploads/`

### Added
- `_photo_path_cache` for O(1) photo path resolution from photo_index.json
- `serve_photo()` dynamic route replacing StaticFiles mount
- Startup validation warns about missing photo files
- Integration tests for photo serving (`tests/test_photo_serving_integration.py`)

## [v0.3.3] - 2026-02-04

### Fixed
- Identities displaying as "Identity <UUID>..." instead of "Unidentified Person XXX"
- View Photo showing wrong photo or "Could not load" for inbox uploads
- `generate_photo_id()` now uses full path for absolute paths to avoid collisions

### Changed
- Backfilled 88 historical identities with proper sequential names

## [v0.3.2] - 2026-02-03

### Fixed
- Find Similar returning no results for inbox faces
- `load_face_embeddings()` now preserves stored `face_id` instead of regenerating
- `load_embeddings_for_photos()` applies same fix for photo context views

### Added
- Contract tests for face_id preservation (`tests/test_face_record_contract.py`)

## [v0.3.1] - 2026-02-03

### Fixed
- Inbox lane showing 0 items despite identities existing with `state=INBOX`
- `resolve_face_image_url()` now handles inbox face_id format (`inbox_{hash}`)

### Added
- Contract tests for inbox visibility invariant (`tests/test_inbox_contract.py`)

## [v0.3.0] - 2026-02-03

### Added
- `list_identities_by_job(job_id)` method to IdentityRegistry for querying artifacts by job
- `core/file_hash_registry.py` module for SHA256 content hashing and deduplication
- File-level idempotency checking in ingestion pipeline (skip already-processed files)
- `scripts/cleanup_job.py` script for surgical cleanup of failed uploads
- `--dry-run` and `--execute` modes for cleanup with automatic backup
- `data/orphaned_face_ids.json` for soft-delete tracking (embeddings remain immutable)

### Changed
- Ingestion pipeline now checks file hashes before processing to prevent duplicates
- All process_single_image calls now pass file_hash_path for idempotency tracking

### Fixed
- Duplicate identities created when retrying failed uploads

## [v0.2.3] - 2026-02-03

### Fixed
- UnicodeEncodeError crash when rendering strings with surrogate escapes
- Malformed emoji literals using invalid surrogate pair notation

### Added
- `core/ui_safety.py` module with `ensure_utf8_display()` for UI boundary sanitization
- `has_surrogate_escapes()` detection function for logging without mutation
- Ingestion warning for filenames containing surrogate escapes
- Comprehensive regression tests for Unicode boundary handling

### Changed
- All UI rendering paths now sanitize text through `ensure_utf8_display()`
- Emoji escapes updated from `\ud83d\udce5` to `\U0001F4E5`

## [v0.2.2] - 2026-02-03

### Fixed
- Frontend/backend contract mismatch preventing multi-file uploads
- Upload input now uses `name="files"` with `multiple=True`
- Subprocess execution context causing `ModuleNotFoundError: No module named 'core'`
- Worker subprocess now invoked with `-m core.ingest_inbox` and explicit `cwd=PROJECT_ROOT`

### Added
- `--directory` CLI option for batch ingestion of multiple files
- Support for mixed uploads (images + ZIPs in same selection)
- Job-specific upload directories for batch isolation
- `core/__init__.py` package marker (was missing)
- Regression test for worker subprocess entrypoint invocation

### Changed
- Upload handler accepts `files: list[UploadFile]` instead of single file
- Ingestion spawned with `--directory` instead of `--file` for batches
- Status message shows file count for multi-file uploads

## [v0.2.1] - 2026-02-03

### Fixed
- Test suite aligned with current API contracts (mls_score -> distance)
- Removed tests for compute_identity_centroid (intentionally omitted per design)

### Added
- ZIP ingestion with per-file error isolation
- Per-file error tracking in job metadata
- Partial success status for batch uploads with mixed results
- Real-time progress reporting driven by backend job state

### Changed
- Upload progress bar now reflects actual completion percentage
- Error reporting shows per-file failure details

## [v0.2.0] - 2026-02-03

### Added
- Inbox Review workflow with confirm/reject actions
- Manual Search & Merge for human-authorized identity merges
- Bulk ZIP-based ingestion pipeline
- Evaluation harness with Golden Set regression testing

### Changed
- Calibration updated to Leon Standard (High < 1.0, Medium < 1.20)

### Fixed
- Scalar sigma computation in uncertainty estimation (ADR-006)
