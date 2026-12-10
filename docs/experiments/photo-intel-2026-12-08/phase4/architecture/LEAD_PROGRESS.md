# PROGRESS — archive authorization contract + date provenance (lead: Fable 5.2)

Working tree: the review worktree @ 6970d0f7 (no commits by lead; coordinator commits).

## Log
- 13:39 Session start. Tree clean except untracked app/static/crops. Codex contract_out.txt empty (in progress). Reading evidence.
- 13:45 Evidence read (PHASE3_STATUS §4, AUDIT_PHASE2 §4-7, main.py scope helpers, event_routes, existing collision tests). Live route table dumped to arch/live_routes.tsv (280 routes, 134 GET). Python env: venv/bin/python (system python3 has no fasthtml; the brief's `python3 -m pytest` does not work here).
- 13:45 Finding beyond the listed items: person pages (/person/{id}, /api/person/{id}/gallery, /person/{id}/photos) show no archive check at all in person_routes.py (to be confirmed by old-bad test run).
- 13:46 Docker daemon NOT running (`docker info` fails: no socket). Decision: do not start Docker Desktop on the shared memory-constrained Mac; date round trip uses the in-repo fixture Supabase client (tests/test_fixture_supabase.py) instead. A real-Postgres round trip stays NOT CHECKED.
- 13:50 DESIGN DECISION: CONTRACT.md written. One module app/archive_scope.py; ArchiveScope per request; central `app.before` gate on path params (photo_id/face_id/identity_id/person_id/event_id) for GET; identity membership derived from authorized photos; events via complete reads + one rule; generation check in `after` hook for the race; route policy table + structural test.
- Race decision: FIX (generation check, fail closed) rather than argue residual.
- 13:48 Dispatched 3 acceptance-test writers (first attempt blocked by the role gate: the ROLE line must be exactly one of the four role names; re-sent with "ROLE: bounded specialist"). W1 sonnet: tests/test_archive_contract_photo_api.py + tests/test_archive_contract_routes_structural.py. W2 opus: tests/test_archive_contract_identity.py. W3 opus: tests/test_archive_contract_events.py + tests/test_archive_contract_generation.py. No implementation edits until their files are hashed.
